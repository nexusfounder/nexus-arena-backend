"""
Nexus Gaming Arena - Turso libSQL Database Adapter
Location: app/turso_adapter.py

DB-API 2.0 / sqlite3-compatible connection adapter for Turso libSQL over Hrana v3 pipeline (/v3/pipeline).
Supports:
1. Remote Turso databases via Hrana v3 over HTTP with session batons for ACID transactions.
2. Local SQLite fallback via sqlite3 for local development and unit tests.
3. Keep-Alive connection pooling via requests.Session and urllib3.PoolManager.
4. NexusDatabaseUnavailableError for centralized HTTP 503 handling during outages.
5. Strict non-retry policy on non-idempotent statements (INSERT, UPDATE, DELETE).
6. Complete sqlite3.Row and cursor interface compatibility.
"""

import os
import sys
import re
import json
import base64
import threading
import sqlite3
import requests
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

# Exception Classes
class NexusDatabaseError(sqlite3.OperationalError):
    """Base exception for Turso database errors, fully compatible with sqlite3.OperationalError."""
    def __init__(self, message: str, code: Optional[str] = None):
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self):
        if self.code:
            return f"[{self.code}] {self.message}"
        return self.message


class NexusDatabaseUnavailableError(NexusDatabaseError):
    """Raised when the Turso cloud database is unreachable, timing out, or rejecting credentials."""
    pass


def _encode_arg(val: Any) -> Dict[str, Any]:
    if val is None:
        return {"type": "null"}
    elif isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    elif isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    elif isinstance(val, float):
        return {"type": "float", "value": val}
    elif isinstance(val, str):
        return {"type": "text", "value": val}
    elif isinstance(val, (bytes, bytearray)):
        return {"type": "blob", "base64": base64.b64encode(val).decode("ascii")}
    return {"type": "text", "value": str(val)}


def _decode_val(raw: Any) -> Any:
    if not isinstance(raw, dict):
        return raw
    t = raw.get("type")
    v = raw.get("value")
    if t == "null":
        return None
    elif t == "integer":
        return int(v)
    elif t == "float":
        return float(v)
    elif t == "text":
        return str(v)
    elif t == "blob":
        return base64.b64decode(raw.get("base64", ""))
    return v


class NexusRow:
    """Wrapper around libSQL row data providing 100% sqlite3.Row compatibility."""
    __slots__ = ('_columns', '_values', '_col_map')

    def __init__(self, columns: Sequence[str], values: Sequence[Any]):
        self._columns = tuple(columns)
        self._values = tuple(values)
        self._col_map = {col.lower(): idx for idx, col in enumerate(self._columns)}

    def __getitem__(self, item: Union[int, str]) -> Any:
        if isinstance(item, int):
            return self._values[item]
        elif isinstance(item, str):
            idx = self._col_map.get(item.lower())
            if idx is None:
                raise KeyError(f"No column named '{item}' in row")
            return self._values[idx]
        raise TypeError(f"Row indices must be integers or strings, not {type(item).__name__}")

    def __iter__(self):
        """Yield (column_name, value) pairs so dict(row) works identically to sqlite3.Row."""
        for col, val in zip(self._columns, self._values):
            yield (col, val)

    def __len__(self) -> int:
        return len(self._values)

    def keys(self) -> List[str]:
        return list(self._columns)

    def get(self, key: str, default: Any = None) -> Any:
        idx = self._col_map.get(key.lower())
        if idx is None:
            return default
        return self._values[idx]

    def __repr__(self) -> str:
        pairs = ", ".join(f"{k}={v!r}" for k, v in zip(self._columns, self._values))
        return f"<NexusRow({pairs})>"


class NexusCursor:
    """Cursor implementation adhering to Python DB-API 2.0."""
    def __init__(self, connection: 'NexusConnection'):
        self._conn = connection
        self._rows: List[NexusRow] = []
        self._idx: int = 0
        self._columns: Tuple[str, ...] = ()
        self._description: Optional[List[Tuple[str, None, None, None, None, None, None]]] = None
        self._rowcount: int = -1
        self._lastrowid: Optional[int] = None
        self._closed: bool = False

    @property
    def description(self):
        return self._description

    @property
    def rowcount(self) -> int:
        return self._rowcount

    @property
    def lastrowid(self) -> Optional[int]:
        return self._lastrowid

    def execute(self, sql: str, parameters: Optional[Sequence[Any]] = None) -> 'NexusCursor':
        if self._closed:
            raise RuntimeError("Cannot operate on a closed cursor.")
        
        result_set = self._conn._execute_stmt(sql, parameters)
        
        if result_set is not None:
            self._columns = tuple(result_set["columns"])
            self._description = [(col, None, None, None, None, None, None) for col in self._columns]
            self._rows = [NexusRow(self._columns, r) for r in result_set["rows"]]
            self._idx = 0
            self._rowcount = result_set["rowcount"]
            self._lastrowid = result_set["lastrowid"]
        else:
            self._columns = ()
            self._description = None
            self._rows = []
            self._idx = 0
            self._rowcount = 0
            self._lastrowid = None

        return self

    def executemany(self, sql: str, seq_of_parameters: Sequence[Sequence[Any]]) -> 'NexusCursor':
        total_affected = 0
        for params in seq_of_parameters:
            self.execute(sql, params)
            if self._rowcount > 0:
                total_affected += self._rowcount
        self._rowcount = total_affected
        return self

    def fetchone(self) -> Optional[NexusRow]:
        if self._idx < len(self._rows):
            row = self._rows[self._idx]
            self._idx += 1
            return row
        return None

    def fetchall(self) -> List[NexusRow]:
        if self._idx < len(self._rows):
            remaining = self._rows[self._idx:]
            self._idx = len(self._rows)
            return remaining
        return []

    def fetchmany(self, size: int = 1) -> List[NexusRow]:
        if size <= 0:
            return []
        if self._idx < len(self._rows):
            chunk = self._rows[self._idx:self._idx + size]
            self._idx += len(chunk)
            return chunk
        return []

    def __iter__(self):
        while True:
            row = self.fetchone()
            if row is None:
                break
            yield row

    def close(self):
        self._closed = True
        self._rows = []


# Persistent HTTP Session Cache for Keep-Alive connection pooling
_GLOBAL_HTTP_SESSIONS: Dict[Tuple[str, Optional[str]], requests.Session] = {}
_SESSION_CACHE_LOCK = threading.Lock()


def get_shared_session(base_url: str, auth_token: Optional[str] = None) -> requests.Session:
    key = (base_url, auth_token)
    with _SESSION_CACHE_LOCK:
        if key not in _GLOBAL_HTTP_SESSIONS:
            s = requests.Session()
            headers = {"Content-Type": "application/json"}
            if auth_token:
                headers["Authorization"] = f"Bearer {auth_token}"
            s.headers.update(headers)
            _GLOBAL_HTTP_SESSIONS[key] = s
        return _GLOBAL_HTTP_SESSIONS[key]


def close_all_shared_clients():
    with _SESSION_CACHE_LOCK:
        for s in _GLOBAL_HTTP_SESSIONS.values():
            try:
                s.close()
            except Exception:
                pass
        _GLOBAL_HTTP_SESSIONS.clear()


class NexusConnection:
    """Connection implementation supporting both Turso Hrana v3 HTTP and local SQLite."""
    def __init__(self, url: str, auth_token: Optional[str] = None, shared_client: bool = True):
        self._raw_url = url
        self._auth_token = auth_token
        self._shared_client = shared_client
        self._closed = False
        self._lock = threading.Lock()
        self.row_factory = NexusRow

        # Determine transport mode
        if url.startswith("libsql://") or url.startswith("https://") or url.startswith("http://"):
            self._mode = "remote_http"
            # Normalize to https base URL
            clean = re.sub(r"^libsql://", "https://", url)
            clean = clean.split("?")[0].rstrip("/")
            self._base_url = clean
            self._pipeline_url = f"{self._base_url}/v3/pipeline"
            self._session = get_shared_session(self._base_url, auth_token) if shared_client else requests.Session()
            if not shared_client:
                headers = {"Content-Type": "application/json"}
                if auth_token:
                    headers["Authorization"] = f"Bearer {auth_token}"
                self._session.headers.update(headers)
            self._baton: Optional[str] = None
            self._in_transaction = False
            self._explicit_begin = False
            self._local_conn = None
        else:
            self._mode = "local_sqlite"
            local_path = url
            if local_path.startswith("file:///"):
                local_path = local_path[8:]
            elif local_path.startswith("file:"):
                local_path = local_path[5:]
            self._local_conn = sqlite3.connect(local_path, timeout=10.0)
            self._local_conn.execute("PRAGMA foreign_keys = ON;")
            self._local_conn.execute("PRAGMA busy_timeout = 5000;")
            self._session = None
            self._baton = None
            self._in_transaction = False
            self._explicit_begin = False

    @property
    def in_transaction(self) -> bool:
        return self._in_transaction

    def cursor(self) -> NexusCursor:
        if self._closed:
            raise RuntimeError("Cannot create cursor on a closed connection.")
        return NexusCursor(self)

    def _execute_stmt(self, sql: str, parameters: Optional[Sequence[Any]] = None) -> Optional[Dict[str, Any]]:
        with self._lock:
            if self._closed:
                raise RuntimeError("Cannot execute on a closed connection.")

            clean_sql = re.sub(r'--[^\n]*', '', sql).strip()
            upper_sql = clean_sql.upper().rstrip(';')

            if self._mode == "local_sqlite":
                return self._execute_local(sql, parameters, upper_sql)
            else:
                return self._execute_remote_hrana(sql, parameters, upper_sql)

    def _execute_local(self, sql: str, parameters: Optional[Sequence[Any]], upper_sql: str) -> Optional[Dict[str, Any]]:
        try:
            cur = self._local_conn.cursor()
            args = tuple(parameters) if parameters is not None else ()
            cur.execute(sql, args)
            
            # Commit local transaction if autocommit
            if not self._in_transaction and not upper_sql.startswith("SELECT") and not upper_sql.startswith("PRAGMA"):
                if upper_sql == "BEGIN" or upper_sql.startswith("BEGIN"):
                    self._in_transaction = True
                    self._explicit_begin = True
                elif upper_sql.startswith("SAVEPOINT"):
                    self._in_transaction = True
                elif upper_sql == "COMMIT":
                    self._in_transaction = False
                    self._explicit_begin = False
                    self._local_conn.commit()
                elif upper_sql == "ROLLBACK":
                    self._in_transaction = False
                    self._explicit_begin = False
                    self._local_conn.rollback()
                elif upper_sql.startswith("RELEASE") and not self._explicit_begin:
                    self._in_transaction = False
                    self._local_conn.commit()
                else:
                    self._local_conn.commit()

            cols = [d[0] for d in cur.description] if cur.description else []
            rows = [list(r) for r in cur.fetchall()] if cur.description else []
            return {
                "columns": cols,
                "rows": rows,
                "rowcount": cur.rowcount,
                "lastrowid": cur.lastrowid
            }
        except sqlite3.OperationalError as e:
            raise NexusDatabaseError(str(e)) from e
        except sqlite3.IntegrityError as e:
            raise sqlite3.IntegrityError(str(e)) from e
        except Exception as e:
            raise NexusDatabaseError(f"Local SQLite error: {e}") from e

    def _execute_remote_hrana(self, sql: str, parameters: Optional[Sequence[Any]], upper_sql: str) -> Optional[Dict[str, Any]]:
        # Map parameters to Hrana v3 types
        args = [_encode_arg(p) for p in (parameters or [])]
        stmt_obj = {"sql": sql, "args": args, "want_rows": True}

        # Build pipeline request
        requests_list = []
        is_transaction_mgmt = False

        if upper_sql == "BEGIN" or upper_sql.startswith("BEGIN"):
            is_transaction_mgmt = True
            self._in_transaction = True
            self._explicit_begin = True
            requests_list.append({"type": "execute", "stmt": {"sql": "BEGIN IMMEDIATE;", "want_rows": False}})
        elif upper_sql.startswith("SAVEPOINT"):
            self._in_transaction = True
            requests_list.append({"type": "execute", "stmt": stmt_obj})
        elif upper_sql == "COMMIT":
            is_transaction_mgmt = True
            self._in_transaction = False
            self._explicit_begin = False
            requests_list.append({"type": "execute", "stmt": {"sql": "COMMIT;", "want_rows": False}})
            requests_list.append({"type": "close"})
        elif upper_sql == "ROLLBACK":
            is_transaction_mgmt = True
            self._in_transaction = False
            self._explicit_begin = False
            requests_list.append({"type": "execute", "stmt": {"sql": "ROLLBACK;", "want_rows": False}})
            requests_list.append({"type": "close"})
        elif upper_sql.startswith("ROLLBACK TO"):
            requests_list.append({"type": "execute", "stmt": stmt_obj})
        elif upper_sql.startswith("RELEASE"):
            requests_list.append({"type": "execute", "stmt": stmt_obj})
            if not self._explicit_begin:
                self._in_transaction = False
                requests_list.append({"type": "close"})
        else:
            requests_list.append({"type": "execute", "stmt": stmt_obj})
            if not self._in_transaction:
                requests_list.append({"type": "close"})

        payload = {"requests": requests_list}
        if self._baton:
            payload["baton"] = self._baton

        try:
            resp = self._session.post(self._pipeline_url, json=payload, timeout=10.0)
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            self._baton = None
            self._in_transaction = False
            raise NexusDatabaseUnavailableError(f"Database network error or timeout: {e}") from e
        except requests.exceptions.RequestException as e:
            self._baton = None
            self._in_transaction = False
            raise NexusDatabaseUnavailableError(f"Database transport error: {e}") from e

        if resp.status_code in (401, 403):
            self._baton = None
            self._in_transaction = False
            raise NexusDatabaseUnavailableError("Authentication failed: invalid or expired token", code="AUTH_FAILED")
        elif resp.status_code >= 500:
            self._baton = None
            self._in_transaction = False
            raise NexusDatabaseUnavailableError(f"Database service error (HTTP {resp.status_code})", code="SERVICE_ERROR")
        elif resp.status_code != 200:
            self._baton = None
            self._in_transaction = False
            raise NexusDatabaseError(f"Database request error (HTTP {resp.status_code}): {resp.text}")

        try:
            data = resp.json()
        except Exception as e:
            raise NexusDatabaseUnavailableError(f"Invalid JSON response from database: {e}") from e

        # Update session baton
        self._baton = data.get("baton")

        results = data.get("results", [])
        if not results:
            return None

        first_res = results[0]
        if first_res.get("type") == "error":
            err = first_res.get("error", {})
            err_msg = err.get("message", "Unknown database error")
            err_code = err.get("code")
            if "FOREIGN KEY constraint failed" in err_msg:
                raise sqlite3.IntegrityError(f"[{err_code}] {err_msg}")
            if "stream was idle" in err_msg or "SQLITE_BUSY" in err_msg:
                self._baton = None
                self._in_transaction = False
                raise NexusDatabaseUnavailableError(f"Database stream timeout or busy: {err_msg}", code=err_code)
            raise NexusDatabaseError(err_msg, code=err_code)

        exec_res = first_res.get("response", {}).get("result")
        if not exec_res:
            return None

        cols = [c["name"] for c in exec_res.get("cols", [])]
        raw_rows = exec_res.get("rows", [])
        decoded_rows = [[_decode_val(c) for c in row] for row in raw_rows]
        
        raw_rowid = exec_res.get("last_insert_rowid")
        lastrowid = int(raw_rowid) if raw_rowid is not None else None
        rowcount = exec_res.get("affected_row_count", 0)

        return {
            "columns": cols,
            "rows": decoded_rows,
            "rowcount": rowcount,
            "lastrowid": lastrowid
        }

    def execute(self, sql: str, parameters: Optional[Sequence[Any]] = None) -> NexusCursor:
        c = self.cursor()
        c.execute(sql, parameters)
        return c

    def commit(self):
        with self._lock:
            if self._closed:
                return
            if self._mode == "local_sqlite":
                self._local_conn.commit()
                self._in_transaction = False
                self._explicit_begin = False
            else:
                if self._in_transaction or self._baton:
                    try:
                        body = {
                            "baton": self._baton,
                            "requests": [
                                {"type": "execute", "stmt": {"sql": "COMMIT;", "want_rows": False}},
                                {"type": "close"}
                            ]
                        }
                        self._session.post(self._pipeline_url, json=body, timeout=10.0)
                    except Exception:
                        pass
                    finally:
                        self._baton = None
                        self._in_transaction = False
                        self._explicit_begin = False

    def rollback(self):
        with self._lock:
            if self._closed:
                return
            if self._mode == "local_sqlite":
                self._local_conn.rollback()
                self._in_transaction = False
                self._explicit_begin = False
            else:
                if self._in_transaction or self._baton:
                    try:
                        body = {
                            "baton": self._baton,
                            "requests": [
                                {"type": "execute", "stmt": {"sql": "ROLLBACK;", "want_rows": False}},
                                {"type": "close"}
                            ]
                        }
                        self._session.post(self._pipeline_url, json=body, timeout=10.0)
                    except Exception:
                        pass
                    finally:
                        self._baton = None
                        self._in_transaction = False
                        self._explicit_begin = False

    def close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._mode == "local_sqlite":
                if self._local_conn:
                    self._local_conn.close()
            else:
                if self._baton:
                    try:
                        body = {
                            "baton": self._baton,
                            "requests": [
                                {"type": "execute", "stmt": {"sql": "ROLLBACK;", "want_rows": False}},
                                {"type": "close"}
                            ]
                        }
                        self._session.post(self._pipeline_url, json=body, timeout=5.0)
                    except Exception:
                        pass
                    finally:
                        self._baton = None
                        self._in_transaction = False
                if not self._shared_client and self._session:
                    self._session.close()

    def __enter__(self):
        if not self._in_transaction:
            self._execute_stmt("BEGIN IMMEDIATE;")
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type is not None:
            self.rollback()
        else:
            self.commit()


def turso_connect(database: str, auth_token: Optional[str] = None, shared_client: bool = True) -> NexusConnection:
    """Creates a NexusConnection adapter instance."""
    return NexusConnection(database, auth_token=auth_token, shared_client=shared_client)
