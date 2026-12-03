#!/usr/bin/env node
/**
 * Nexus Gaming Arena - Pre-Deployment Gatekeeper Launcher
 * Cross-platform runner for build_hosting_dist.py that ensures deterministic
 * execution across Windows, macOS, and Linux CI/CD environments.
 * Fails closed if no compatible Python runtime is detected.
 */

const { spawnSync } = require('child_process');
const path = require('path');
const fs = require('fs');

const projectRoot = path.resolve(__dirname, '..');
const buildScript = path.join(projectRoot, 'scripts', 'build_hosting_dist.py');

if (!fs.existsSync(buildScript)) {
    console.error("[!] FATAL: build_hosting_dist.py not found at " + buildScript);
    process.exit(1);
}

// Locate python interpreter in a cross-platform manner
const candidates = process.platform === 'win32'
    ? ['python', 'py', 'python3']
    : ['python3', 'python'];

let chosenPython = null;
for (const cmd of candidates) {
    try {
        const res = spawnSync(cmd, ['--version'], { stdio: 'ignore' });
        if (res.status === 0) {
            chosenPython = cmd;
            break;
        }
    } catch (e) {
        // Command not found or not executable, continue search
    }
}

if (!chosenPython) {
    console.error("[!] FATAL: No compatible Python runtime (python / python3 / py) detected on PATH.");
    console.error("    Pre-deployment hygiene verification cannot run. Deployment aborted.");
    process.exit(1);
}

// Execute reproducible hosting build and hygiene verification
const result = spawnSync(chosenPython, [buildScript], {
    cwd: projectRoot,
    stdio: 'inherit'
});

const exitCode = result.status !== null ? result.status : (result.error ? 1 : 0);
if (exitCode !== 0) {
    console.error(`\n[!] DEPLOYMENT GATE BLOCKED: build_hosting_dist.py exited with code ${exitCode}.`);
}
process.exit(exitCode);
