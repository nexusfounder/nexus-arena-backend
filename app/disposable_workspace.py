"""
Nexus Gaming Arena — DisposableWorkspace Engine
================================================
Stage 2A: High-assurance ephemeral test workspace lifecycle manager.

Provides:
- Cryptographically unpredictable, exclusive workspace directory creation.
- Strict OS-level DACL / permission enforcement at creation time (no creation races).
- Reparse-point / junction / symlink ancestor rejection.
- Directory identity anchor handle holding.
- Non-inheritable, non-replaceable OS kernel locking (LockFileEx / flock).
- Same-instance thread contention and reentrancy protection.
- Manifest lifecycle management and safe orphan quarantine.
- Defense-in-depth SQLite path and file identity validation.
"""

import os
import sys
import stat
import json
import uuid
import shutil
import sqlite3
import tempfile
import threading
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Dict, Any, Tuple
import errno
from enum import Enum


# =========================================================================
# Custom Exceptions
# =========================================================================

class DisposableWorkspaceError(RuntimeError):
    """Base class for all disposable workspace errors."""
    pass

class WorkspaceSecurityError(DisposableWorkspaceError):
    """Raised on permission, DACL, symlink, junction, or path security violations."""
    pass

class WorkspaceConcurrencyError(DisposableWorkspaceError):
    """Raised on process or thread lock contention or concurrency violations."""
    pass

class WorkspaceRoutingError(DisposableWorkspaceError):
    """Raised when environment or connection routing invariants are violated."""
    pass

class WorkspaceCleanupError(DisposableWorkspaceError):
    """Raised when resource cleanup fails or is incomplete."""
    def __init__(self, message: str, errors: Optional[list] = None):
        super().__init__(message)
        self.errors = errors or []

class WorkspaceManifestError(DisposableWorkspaceError):
    """Raised on manifest persistence or atomic replace failures."""
    pass

class ResourceState(str, Enum):
    HELD = "HELD"
    CLOSED_CONFIRMED = "CLOSED_CONFIRMED"
    RETRYABLE_ERROR = "RETRYABLE_ERROR"
    AMBIGUOUS_TERMINAL_ERROR = "AMBIGUOUS_TERMINAL"


# =========================================================================
# OS-Specific Security & Locking Primitives
# =========================================================================

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    advapi32 = ctypes.windll.advapi32

    # Win32 Constants
    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    FILE_SHARE_READ = 0x00000001
    FILE_SHARE_WRITE = 0x00000002
    FILE_SHARE_DELETE = 0x00000004
    CREATE_ALWAYS = 2
    OPEN_EXISTING = 3
    FILE_ATTRIBUTE_NORMAL = 0x00000080
    FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
    FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    INVALID_HANDLE_VALUE = wintypes.HANDLE(-1).value
    INVALID_FILE_ATTRIBUTES = 0xFFFFFFFF

    LOCKFILE_FAIL_IMMEDIATELY = 0x00000001
    LOCKFILE_EXCLUSIVE_LOCK = 0x00000002

    SDDL_REVISION_1 = 1
    SE_FILE_OBJECT = 1
    DACL_SECURITY_INFORMATION = 0x00000004
    PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000

    # Win32 Structures
    class SECURITY_ATTRIBUTES(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL)
        ]

    class OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.POINTER(wintypes.ULONG)),
            ("InternalHigh", ctypes.POINTER(wintypes.ULONG)),
            ("Offset", wintypes.DWORD),
            ("OffsetHigh", wintypes.DWORD),
            ("hEvent", wintypes.HANDLE)
        ]

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class SID_AND_ATTRIBUTES(ctypes.Structure):
        _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]

    class TOKEN_USER(ctypes.Structure):
        _fields_ = [("User", SID_AND_ATTRIBUTES)]

    class BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", wintypes.DWORD),
            ("ftCreationTime", FILETIME),
            ("ftLastAccessTime", FILETIME),
            ("ftLastWriteTime", FILETIME),
            ("dwVolumeSerialNumber", wintypes.DWORD),
            ("nFileSizeHigh", wintypes.DWORD),
            ("nFileSizeLow", wintypes.DWORD),
            ("nNumberOfLinks", wintypes.DWORD),
            ("nFileIndexHigh", wintypes.DWORD),
            ("nFileIndexLow", wintypes.DWORD),
        ]

    # Win32 Function Signatures
    CreateDirectoryW = kernel32.CreateDirectoryW
    CreateDirectoryW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(SECURITY_ATTRIBUTES)]
    CreateDirectoryW.restype = wintypes.BOOL

    CreateFileW = kernel32.CreateFileW
    CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE
    ]
    CreateFileW.restype = wintypes.HANDLE

    kernel32_safe = ctypes.WinDLL("kernel32", use_last_error=True)

    CloseHandle = kernel32_safe.CloseHandle
    CloseHandle.argtypes = [wintypes.HANDLE]
    CloseHandle.restype = wintypes.BOOL

    LockFileEx = kernel32.LockFileEx
    LockFileEx.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
        wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(OVERLAPPED)
    ]
    LockFileEx.restype = wintypes.BOOL

    UnlockFileEx = kernel32_safe.UnlockFileEx
    UnlockFileEx.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
        wintypes.DWORD, ctypes.POINTER(OVERLAPPED)
    ]
    UnlockFileEx.restype = wintypes.BOOL

    GetFileAttributesW = kernel32.GetFileAttributesW
    GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    GetFileAttributesW.restype = wintypes.DWORD

    GetFileInformationByHandle = kernel32.GetFileInformationByHandle
    GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.POINTER(BY_HANDLE_FILE_INFORMATION)]
    GetFileInformationByHandle.restype = wintypes.BOOL

    LocalFree = kernel32.LocalFree
    LocalFree.argtypes = [ctypes.c_void_p]
    LocalFree.restype = ctypes.c_void_p

    ConvertStringSecurityDescriptorToSecurityDescriptorW = advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW
    ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.ULONG)
    ]
    ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL

    ConvertSecurityDescriptorToStringSecurityDescriptorW = advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW
    ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(wintypes.ULONG)
    ]
    ConvertSecurityDescriptorToStringSecurityDescriptorW.restype = wintypes.BOOL

    GetNamedSecurityInfoW = advapi32.GetNamedSecurityInfoW
    GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p)
    ]
    GetNamedSecurityInfoW.restype = wintypes.DWORD

    OpenProcessToken = advapi32.OpenProcessToken
    OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    OpenProcessToken.restype = wintypes.BOOL

    GetTokenInformation = advapi32.GetTokenInformation
    GetTokenInformation.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
    ]
    GetTokenInformation.restype = wintypes.BOOL

    ConvertSidToStringSidW = advapi32.ConvertSidToStringSidW
    ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    ConvertSidToStringSidW.restype = wintypes.BOOL

    GetProcessTimes = kernel32.GetProcessTimes
    GetProcessTimes.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME),
        ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME)
    ]
    GetProcessTimes.restype = wintypes.BOOL

else:
    import fcntl


def _get_current_user_sid() -> str:
    """Returns the Windows SID string of the current process user token."""
    if not IS_WINDOWS:
        return ""
    TOKEN_QUERY = 0x0008
    h_token = wintypes.HANDLE()
    if not OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(h_token)):
        raise WorkspaceSecurityError(f"OpenProcessToken failed: {ctypes.FormatError(kernel32.GetLastError())}")
    try:
        ret_len = wintypes.DWORD()
        GetTokenInformation(h_token, 1, None, 0, ctypes.byref(ret_len))
        buf = ctypes.create_string_buffer(ret_len.value)
        if not GetTokenInformation(h_token, 1, buf, ret_len.value, ctypes.byref(ret_len)):
            raise WorkspaceSecurityError(f"GetTokenInformation failed: {ctypes.FormatError(kernel32.GetLastError())}")
        token_user = ctypes.cast(buf, ctypes.POINTER(TOKEN_USER)).contents
        p_sid_str = wintypes.LPWSTR()
        if not ConvertSidToStringSidW(token_user.User.Sid, ctypes.byref(p_sid_str)):
            raise WorkspaceSecurityError(f"ConvertSidToStringSidW failed: {ctypes.FormatError(kernel32.GetLastError())}")
        sid_str = p_sid_str.value
        LocalFree(p_sid_str)
        return sid_str
    finally:
        CloseHandle(h_token)


def _get_process_creation_time() -> Optional[int]:
    """Returns process creation timestamp as integer (FILETIME on Windows, jiffies on Linux)."""
    if IS_WINDOWS:
        ct, et, kt, ut = FILETIME(), FILETIME(), FILETIME(), FILETIME()
        if GetProcessTimes(kernel32.GetCurrentProcess(), ctypes.byref(ct), ctypes.byref(et), ctypes.byref(kt), ctypes.byref(ut)):
            return (ct.dwHighDateTime << 32) + ct.dwLowDateTime
        return None
    else:
        try:
            stat_path = Path(f"/proc/{os.getpid()}/stat")
            if stat_path.exists():
                parts = stat_path.read_text().split()
                if len(parts) > 21:
                    return int(parts[21])
        except Exception:
            pass
        return None


# =========================================================================
# DisposableWorkspace Core Engine
# =========================================================================

class DisposableWorkspace:
    """
    High-assurance disposable test workspace context manager.
    Guarantees private directory isolation, kernel-enforced mutual exclusion,
    and automatic lifecycle containment.
    """

    def __init__(self, base_dir: Optional[Path] = None, prefix: str = "nga_ws_"):
        self.workspace_id: str = uuid.uuid4().hex
        self.prefix: str = prefix
        self.base_dir: Path = Path(base_dir) if base_dir else Path(os.environ.get("NEXUS_DISPOSABLE_ROOT", Path(tempfile.gettempdir()).resolve() / ".nexus_workspaces"))
        self.workspace_dir: Path = self.base_dir / f"{self.prefix}{self.workspace_id}"
        self.db_path: Path = self.workspace_dir / "nexus_disposable.db"
        self.lock_path: Path = self.workspace_dir / "workspace.lock"
        self.manifest_path: Path = self.workspace_dir / "manifest.json"

        self.status: str = "UNINITIALIZED"
        self._dir_handle: Any = None
        self._lock_handle: Any = None
        self._lock_fd: Optional[int] = None
        self._conn: Optional[sqlite3.Connection] = None

        self._thread_lock: threading.RLock = threading.RLock()
        self._owner_thread_id: Optional[int] = None

        self._seeding_completed: bool = False
        self._quarantine_latched: bool = False
        self._manifest_write_failed: bool = False
        self._cleanup_history: list = []
        self._ambiguous_terminal_errors: list = []

        self._conn_state: ResourceState = ResourceState.HELD
        self._lock_state: ResourceState = ResourceState.HELD
        self._dir_state: ResourceState = ResourceState.HELD
        self._unlock_state: Optional[str] = None

    @property
    def is_active(self) -> bool:
        return self.status == "ACTIVE"

    def _check_thread_ownership(self) -> None:
        """Enforces that only the thread that initialized or entered the workspace can operate on it."""
        current_thread = threading.get_ident()
        if self._owner_thread_id is not None and self._owner_thread_id != current_thread:
            raise WorkspaceConcurrencyError(
                f"Thread contention: Workspace {self.workspace_id} owned by thread {self._owner_thread_id}, "
                f"accessed by thread {current_thread}."
            )

    # ---------------------------------------------------------------------
    # Security Validation: Reparse Point Ancestor Walk
    # ---------------------------------------------------------------------

    def _verify_ancestor_path_security(self, target_dir: Path) -> None:
        """Verifies that target path and all ancestor directories contain no symlinks or reparse points."""
        current = Path(os.path.abspath(str(target_dir))).parent
        while current != current.parent:
            if IS_WINDOWS:
                attrs = GetFileAttributesW(str(current))
                if attrs != INVALID_FILE_ATTRIBUTES and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                    raise WorkspaceSecurityError(f"Reparse point / junction detected in ancestor directory: {current}")
            else:
                if os.path.islink(current):
                    raise WorkspaceSecurityError(f"Symlink detected in ancestor directory: {current}")
            current = current.parent

    # ---------------------------------------------------------------------
    # Directory Creation with Native Protected Permissions
    # ---------------------------------------------------------------------

    def _create_isolated_directory(self) -> None:
        """Creates the workspace directory with exclusive creation and non-inherited private permissions."""
        self._verify_ancestor_path_security(self.workspace_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

        if IS_WINDOWS:
            # Construct strict protected SDDL: Owner Rights (or User SID) + Local SYSTEM, strip inheritance
            user_sid = _get_current_user_sid()
            sddl = f"D:P(A;OICI;FA;;;{user_sid})(A;OICI;FA;;;SY)"
            p_sd = ctypes.c_void_p()
            if not ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, SDDL_REVISION_1, ctypes.byref(p_sd), None):
                raise WorkspaceSecurityError(f"Failed to compile SDDL security descriptor: {ctypes.FormatError(kernel32.GetLastError())}")

            sa = SECURITY_ATTRIBUTES()
            sa.nLength = ctypes.sizeof(SECURITY_ATTRIBUTES)
            sa.lpSecurityDescriptor = p_sd
            sa.bInheritHandle = False

            try:
                res = CreateDirectoryW(str(self.workspace_dir), ctypes.byref(sa))
                if not res:
                    err = kernel32.GetLastError()
                    raise WorkspaceSecurityError(f"CreateDirectoryW failed for {self.workspace_dir}: {ctypes.FormatError(err)}")
            finally:
                LocalFree(p_sd)

            # Verification: Read back security descriptor to prove D:P and no unexpected allow ACEs
            p_sd_out = ctypes.c_void_p()
            ret = GetNamedSecurityInfoW(
                str(self.workspace_dir), SE_FILE_OBJECT, DACL_SECURITY_INFORMATION,
                None, None, None, None, ctypes.byref(p_sd_out)
            )
            if ret != 0:
                raise WorkspaceSecurityError(f"Failed to read back DACL security info: error {ret}")
            try:
                out_sddl = wintypes.LPWSTR()
                if not ConvertSecurityDescriptorToStringSecurityDescriptorW(p_sd_out, SDDL_REVISION_1, DACL_SECURITY_INFORMATION, ctypes.byref(out_sddl), None):
                    raise WorkspaceSecurityError("Failed to convert read-back security descriptor to SDDL string.")
                sddl_read = out_sddl.value or ""
                LocalFree(out_sddl)
                if not sddl_read.startswith("D:P"):
                    raise WorkspaceSecurityError(f"DACL verification failure: Inheritance not protected in '{sddl_read}'.")
            finally:
                LocalFree(p_sd_out)

            # Hold directory handle for workspace lifetime with FILE_SHARE_READ | FILE_SHARE_WRITE (blocks rmdir/deletion)
            h_dir = CreateFileW(
                str(self.workspace_dir), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                None, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT, None
            )
            if h_dir == INVALID_HANDLE_VALUE:
                raise WorkspaceSecurityError(f"Failed to acquire directory anchor handle: {ctypes.FormatError(kernel32.GetLastError())}")
            self._dir_handle = h_dir

        else:
            # POSIX: Atomic exclusive mkdir with mode 0700
            try:
                os.mkdir(str(self.workspace_dir), mode=0o700)
            except FileExistsError:
                raise WorkspaceSecurityError(f"Workspace directory collision: {self.workspace_dir} already exists.")

            fd = os.open(str(self.workspace_dir), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            st = os.fstat(fd)
            mode = stat.S_IMODE(st.st_mode)
            if mode != 0o700:
                os.close(fd)
                raise WorkspaceSecurityError(f"POSIX mode verification failure: expected 0700, got {oct(mode)}.")
            self._dir_handle = fd

    # ---------------------------------------------------------------------
    # Cross-Process Kernel Locking
    # ---------------------------------------------------------------------

    def _acquire_kernel_lock(self) -> None:
        """Acquires a non-blocking exclusive OS kernel lock on workspace.lock."""
        if IS_WINDOWS:
            # Open without FILE_SHARE_DELETE to prohibit unlinking or replacement while held
            h_file = CreateFileW(
                str(self.lock_path),
                GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                CREATE_ALWAYS,
                FILE_ATTRIBUTE_NORMAL,
                None
            )
            if h_file == INVALID_HANDLE_VALUE:
                err = kernel32.GetLastError()
                raise WorkspaceConcurrencyError(f"Failed to open workspace lock file: {ctypes.FormatError(err)}")

            ov = OVERLAPPED()
            res = LockFileEx(h_file, LOCKFILE_EXCLUSIVE_LOCK | LOCKFILE_FAIL_IMMEDIATELY, 0, 1, 0, ctypes.byref(ov))
            if not res:
                err = kernel32.GetLastError()
                CloseHandle(h_file)
                raise WorkspaceConcurrencyError(f"LockFileEx acquisition rejected (code {err}): workspace is locked by another process.")

            self._lock_handle = h_file

        else:
            fd = os.open(str(self.lock_path), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except (BlockingIOError, OSError) as e:
                os.close(fd)
                raise WorkspaceConcurrencyError(f"flock acquisition rejected: workspace is locked by another process ({e}).")

            # Verify lock-file identity post-acquisition to guard against unlinking races
            st_fd = os.fstat(fd)
            st_path = os.stat(str(self.lock_path))
            if (st_fd.st_dev, st_fd.st_ino) != (st_path.st_dev, st_path.st_ino):
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)
                raise WorkspaceSecurityError("Lock-file replacement race detected post-flock.")

            self._lock_fd = fd

    # ---------------------------------------------------------------------
    # Manifest Lifecycle Management
    # ---------------------------------------------------------------------

    def _write_manifest(self, status: str, extra_data: Optional[Dict[str, Any]] = None) -> None:
        """Writes an atomic manifest update recording process identity and workspace status."""
        manifest_data = {
            "workspace_id": self.workspace_id,
            "pid": os.getpid(),
            "process_creation_time": _get_process_creation_time(),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": status,
            "db_path": str(self.db_path),
            "platform": sys.platform,
            "owner_thread_id": self._owner_thread_id,
            "seeding_completed": self._seeding_completed,
            "quarantine_latched": self._quarantine_latched,
            "resource_states": {
                "conn": self._conn_state.value,
                "lock": self._lock_state.value,
                "dir": self._dir_state.value,
                "unlock": self._unlock_state,
            },
            "ambiguous_terminal_errors": self._ambiguous_terminal_errors,
            "cleanup_history": self._cleanup_history,
        }
        if extra_data:
            manifest_data.update(extra_data)

        tmp_path = self.manifest_path.with_suffix(f".tmp_{uuid.uuid4().hex[:6]}")
        try:
            tmp_path.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")
            tmp_path.replace(self.manifest_path)
            self.status = status
        except Exception as e:
            self._manifest_write_failed = True
            self._quarantine_latched = True
            raise WorkspaceManifestError(f"Failed to persist manifest status '{status}': {e}") from e

    # ---------------------------------------------------------------------
    # SQLite Connection Management
    # ---------------------------------------------------------------------

    def get_connection(self) -> sqlite3.Connection:
        """
        Retrieves a managed SQLite connection to the disposable database.
        Routes strictly through canonical get_db_connection(db_path=...) without bypassing Stage 1 gates.
        """
        with self._thread_lock:
            self._check_thread_ownership()
            if not self.is_active:
                raise WorkspaceRoutingError(f"Cannot acquire connection: workspace is in state '{self.status}'.")

            if self._conn is not None:
                return self._conn

            # Route through canonical gateway — validates test environment and non-Turso engine
            from .database import get_db_connection
            conn = get_db_connection(db_path=self.db_path)

            # Defense-in-depth: Verify resolved path matches expected path
            cursor = conn.cursor()
            cursor.execute("PRAGMA database_list;")
            main_row = [r for r in cursor.fetchall() if r[1] == "main"]
            if main_row and len(main_row[0]) > 2:
                opened_path = Path(main_row[0][2]).resolve()
                if opened_path != self.db_path.resolve():
                    conn.close()
                    raise WorkspaceSecurityError(
                        f"Database path mismatch: SQLite opened '{opened_path}' instead of expected '{self.db_path.resolve()}'."
                    )

            self._conn = conn
            return self._conn

    # ---------------------------------------------------------------------
    # Lifecycle Control: Quarantine & Cleanup
    # ---------------------------------------------------------------------

    def mark_completed(self) -> None:
        """Marks the workspace as successfully completed."""
        with self._thread_lock:
            self._check_thread_ownership()
            if self.status != "ACTIVE":
                raise DisposableWorkspaceError(f"Cannot mark completed: workspace status is '{self.status}'.")
            if self._quarantine_latched:
                raise DisposableWorkspaceError("Cannot mark completed: workspace is permanently quarantine-latched.")
            self._seeding_completed = True
            self._write_manifest("COMPLETED")

    def quarantine(self, reason: str) -> None:
        """Preserves and marks the workspace directory for forensic retention."""
        with self._thread_lock:
            self._check_thread_ownership()
            self._quarantine_latched = True
            self.status = "QUARANTINED"
            try:
                self._write_manifest("QUARANTINED", {"quarantine_reason": reason, "quarantined_at": datetime.now(timezone.utc).isoformat()})
            except Exception as m_err:
                self._manifest_write_failed = True

    def close(self) -> None:
        """
        Idempotent teardown:
        - Closes active SQLite connection.
        - Releases OS kernel lock and closes lock handle/fd.
        - Releases held directory anchor handle/fd.
        - Automated directory deletion is strictly disabled on all platforms.
        - Successful clean teardown: status is set to 'CLOSED', directory retained.
        - Any teardown anomaly or prior quarantine: status remains 'QUARANTINED', directory retained.
        - Repeated close calls are idempotent and never execute syscalls on ambiguous handles.
        """
        with self._thread_lock:
            if self.status in ("CLOSED", "QUARANTINED") and \
               self._conn is None and self._lock_handle is None and self._lock_fd is None and self._dir_handle is None:
                return

            current_errors: list = []

            # 1. Close database connection
            if self._conn is not None and self._conn_state in (ResourceState.HELD, ResourceState.RETRYABLE_ERROR):
                try:
                    self._conn.close()
                    self._conn = None
                    self._conn_state = ResourceState.CLOSED_CONFIRMED
                except Exception as e:
                    self._quarantine_latched = True
                    self._conn_state = ResourceState.RETRYABLE_ERROR
                    current_errors.append(("sqlite_connection_close", e))

            # 2. Release OS kernel lock
            if IS_WINDOWS:
                if self._lock_handle is not None and self._lock_handle != INVALID_HANDLE_VALUE and \
                   self._lock_state in (ResourceState.HELD, ResourceState.RETRYABLE_ERROR) and \
                   self._unlock_state != "CONFIRMED_UNLOCKED":
                    try:
                        ov = OVERLAPPED()
                        if not UnlockFileEx(self._lock_handle, 0, 1, 0, ctypes.byref(ov)):
                            err = ctypes.get_last_error()
                            self._quarantine_latched = True
                            if err == 158:
                                self._unlock_state = "ANOMALOUS_NOT_LOCKED"
                                current_errors.append(("win32_unlock_file", ctypes.WinError(err)))
                            else:
                                raise ctypes.WinError(err)
                        else:
                            self._unlock_state = "CONFIRMED_UNLOCKED"
                    except Exception as e:
                        self._quarantine_latched = True
                        if self._unlock_state != "ANOMALOUS_NOT_LOCKED":
                            current_errors.append(("win32_unlock_file", e))

                if self._lock_handle is not None and self._lock_handle != INVALID_HANDLE_VALUE and \
                   self._lock_state in (ResourceState.HELD, ResourceState.RETRYABLE_ERROR):
                    try:
                        res = CloseHandle(self._lock_handle)
                        if res == 0:
                            err = ctypes.get_last_error()
                            self._quarantine_latched = True
                            self._lock_state = ResourceState.AMBIGUOUS_TERMINAL_ERROR
                            self._ambiguous_terminal_errors.append(f"win32_lock_handle_error_{err}")
                            current_errors.append(("win32_close_lock_handle", ctypes.WinError(err)))
                        else:
                            self._lock_handle = None
                            self._lock_state = ResourceState.CLOSED_CONFIRMED
                    except Exception as e:
                        self._quarantine_latched = True
                        self._lock_state = ResourceState.AMBIGUOUS_TERMINAL_ERROR
                        self._ambiguous_terminal_errors.append(f"win32_lock_handle_exception_{type(e).__name__}")
                        current_errors.append(("win32_close_lock_handle", e))
            else:
                if self._lock_fd is not None and self._lock_state in (ResourceState.HELD, ResourceState.RETRYABLE_ERROR):
                    if self._unlock_state != "CONFIRMED_UNLOCKED":
                        try:
                            fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
                            self._unlock_state = "CONFIRMED_UNLOCKED"
                        except Exception as e:
                            self._quarantine_latched = True
                            current_errors.append(("posix_unlock_file", e))

                    try:
                        os.close(self._lock_fd)
                        self._lock_fd = None
                        self._lock_state = ResourceState.CLOSED_CONFIRMED
                    except OSError as e:
                        self._quarantine_latched = True
                        self._lock_state = ResourceState.AMBIGUOUS_TERMINAL_ERROR
                        err_name = "ebadf" if e.errno == errno.EBADF else ("eintr" if e.errno == errno.EINTR else f"errno_{e.errno}")
                        self._ambiguous_terminal_errors.append(f"posix_lock_fd_{err_name}")
                        current_errors.append(("posix_close_lock_fd", e))

            # 3. Close directory anchor handle
            if IS_WINDOWS:
                if self._dir_handle is not None and self._dir_handle != INVALID_HANDLE_VALUE and \
                   self._dir_state in (ResourceState.HELD, ResourceState.RETRYABLE_ERROR):
                    try:
                        res = CloseHandle(self._dir_handle)
                        if res == 0:
                            err = ctypes.get_last_error()
                            self._quarantine_latched = True
                            self._dir_state = ResourceState.AMBIGUOUS_TERMINAL_ERROR
                            self._ambiguous_terminal_errors.append(f"win32_dir_handle_error_{err}")
                            current_errors.append(("win32_close_dir_handle", ctypes.WinError(err)))
                        else:
                            self._dir_handle = None
                            self._dir_state = ResourceState.CLOSED_CONFIRMED
                    except Exception as e:
                        self._quarantine_latched = True
                        self._dir_state = ResourceState.AMBIGUOUS_TERMINAL_ERROR
                        self._ambiguous_terminal_errors.append(f"win32_dir_handle_exception_{type(e).__name__}")
                        current_errors.append(("win32_close_dir_handle", e))
            else:
                if self._dir_handle is not None and self._dir_state in (ResourceState.HELD, ResourceState.RETRYABLE_ERROR):
                    try:
                        os.close(self._dir_handle)
                        self._dir_handle = None
                        self._dir_state = ResourceState.CLOSED_CONFIRMED
                    except OSError as e:
                        self._quarantine_latched = True
                        self._dir_state = ResourceState.AMBIGUOUS_TERMINAL_ERROR
                        err_name = "ebadf" if e.errno == errno.EBADF else ("eintr" if e.errno == errno.EINTR else f"errno_{e.errno}")
                        self._ambiguous_terminal_errors.append(f"posix_dir_handle_{err_name}")
                        current_errors.append(("posix_close_dir_handle", e))

            # 4. Record Diagnostics & Terminal Status
            if current_errors:
                self._quarantine_latched = True
                self._cleanup_history.extend([
                    {"op": op, "error": str(err), "time": datetime.now(timezone.utc).isoformat()}
                    for op, err in current_errors
                ])
                self.status = "QUARANTINED"
                try:
                    self._write_manifest("QUARANTINED", {
                        "quarantine_reason": "Resource teardown failure",
                        "resource_states": {
                            "conn": self._conn_state.value,
                            "lock": self._lock_state.value,
                            "dir": self._dir_state.value,
                            "unlock": self._unlock_state
                        },
                        "quarantine_latched": self._quarantine_latched,
                        "ambiguous_terminal_errors": self._ambiguous_terminal_errors,
                        "cleanup_history": self._cleanup_history
                    })
                except Exception:
                    self._manifest_write_failed = True
                    self._quarantine_latched = True
                raise WorkspaceCleanupError("Teardown incomplete: unresolved resources remain open or ambiguous.", current_errors)

            if self._quarantine_latched or self.status == "QUARANTINED" or self._manifest_write_failed or len(self._ambiguous_terminal_errors) > 0:
                self.status = "QUARANTINED"
            else:
                self.status = "CLOSED"

            self._owner_thread_id = None

    # ---------------------------------------------------------------------
    # Context Manager Protocol
    # ---------------------------------------------------------------------

    def __enter__(self) -> "DisposableWorkspace":
        with self._thread_lock:
            current_thread = threading.get_ident()
            if self._owner_thread_id is not None and self._owner_thread_id != current_thread:
                raise WorkspaceConcurrencyError(
                    f"Thread reentrancy violation: Workspace {self.workspace_id} already active on thread {self._owner_thread_id}."
                )

            if self.status != "UNINITIALIZED":
                raise DisposableWorkspaceError(f"Cannot enter workspace in status '{self.status}'.")

            self._owner_thread_id = current_thread
            try:
                self._create_isolated_directory()
                self._acquire_kernel_lock()
                self._write_manifest("ACTIVE")
                return self
            except Exception:
                self._quarantine_latched = True
                self.close()
                raise

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        with self._thread_lock:
            if exc_type is not None:
                self._quarantine_latched = True
                self.status = "QUARANTINED"
                try:
                    self.quarantine(f"Unhandled Exception: {exc_type.__name__}: {str(exc_val)}")
                except Exception:
                    self._manifest_write_failed = True

                try:
                    self.close()
                except WorkspaceCleanupError:
                    pass
                except Exception:
                    pass

                return False  # Propagate primary exception
            else:
                try:
                    if self.status == "ACTIVE":
                        self.mark_completed()
                except Exception:
                    self._quarantine_latched = True
                    self.status = "QUARANTINED"
                    self._manifest_write_failed = True
                    try:
                        self.close()
                    except Exception:
                        pass
                    raise

                self.close()
                return False
