@echo off
title Nexus Gaming Arena - Google Firebase 1-Click Uploader
cd /d "%~dp0"

echo ======================================================================
echo       🎮 NEXUS GAMING ARENA - GOOGLE FIREBASE HOSTING DEPLOYER
echo ======================================================================
echo.
echo  Host your website on Google Cloud's Global Content Delivery Network.
echo  100%% Free Spark Plan - Trusted by Google - Instant Worldwide Access.
echo.
echo ======================================================================
echo.

:: Refresh PATH from Registry to detect Node & Firebase
set "PATH=%SystemRoot%\system32;%SystemRoot%;%SystemRoot%\System32\Wbem;%SystemRoot%\System32\WindowsPowerShell\v1.0\;C:\Program Files\nodejs\;%APPDATA%\npm;%PATH%"

:: Step 0: Reproducible Build & Pre-Deployment Hygiene Gatekeeper
:: Note: firebase.json registers scripts/predeploy_gate.js as an official
:: predeploy hook under "hosting". This ensures direct CLI deployments ("firebase deploy --only hosting")
:: strictly enforce the reproducible build and hygiene check in a cross-platform manner. Step 0 provides an early local fail-fast
:: check prior to Firebase authentication. build_hosting_dist.py is idempotent, non-recursive, and never calls deploy.
echo [*] Building pristine hosting distribution and verifying artifact hygiene...
node scripts/predeploy_gate.js
if %errorlevel% neq 0 (
    echo.
    echo ======================================================================
    echo [!] DEPLOYMENT ABORTED: Distribution build or artifact hygiene check failed.
    echo     Please fix the reported security findings before deploying.
    echo ======================================================================
    pause
    exit /b %errorlevel%
)
echo [OK] Production dist folder built, verified, and ready!

:: Step 1: Firebase Login Check
echo [*] Checking Google Firebase Authentication...
call firebase.cmd login --interactive
if %errorlevel% neq 0 (
    echo.
    echo [!] Login failed or cancelled. Please re-run to log in with your Google Account.
    pause
    exit /b %errorlevel%
)

:: Step 2: Ensure Firebase Project
if not exist ".firebaserc" (
    echo.
    echo ----------------------------------------------------------------------
    echo  Please enter your Google Firebase Project ID:
    echo  (You can find or create this at https://console.firebase.google.com)
    echo ----------------------------------------------------------------------
    set /p FIREBASE_PID="Project ID (e.g. nexus-gaming-arena-12345): "
    if not "%FIREBASE_PID%"=="" (
        echo {"projects": {"default": "%FIREBASE_PID%"}} > .firebaserc
    )
)

:: Step 3: Deploy to Google Firebase Hosting
echo.
echo [*] Uploading website assets to Google Firebase CDN...
call firebase.cmd deploy --only hosting

if %errorlevel% equ 0 (
    echo.
    echo ======================================================================
    echo   🎉 SUCCESS! YOUR WEBSITE IS LIVE ON GOOGLE FIREBASE!
    echo ======================================================================
    echo.
    echo Opening your live website in browser...
    call firebase.cmd open hosting:site
) else (
    echo.
    echo [!] Deployment encountered an issue. Check the message above.
)

pause
