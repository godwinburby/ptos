# PTOS Launcher for Windows
# Handles both first-time setup and daily launch.
# Usage:  run_ptos.bat (recommended) or  .\run_ptos.ps1

$ErrorActionPreference = "Stop"

function Write-Step($text) {
    Write-Host ""
    Write-Host "--- $text ---"
}

function Write-Banner($text) {
    Write-Host ""
    Write-Host ("=" * 42)
    Write-Host "  $text"
    Write-Host ("=" * 42)
}

# Run a command that is EXPECTED to be able to fail (a probe, a dependency
# check, winget, pip, pip bootstrap) without letting the failure kill the
# launcher. Windows PowerShell 5.1 turns a native command's stderr into a
# terminating NativeCommandError under $ErrorActionPreference = "Stop" as soon
# as that stderr is redirected (2>$null, 2>&1 | Out-Null), even when the
# caller intends to inspect $LASTEXITCODE. A missing flask/tomli_w (the normal
# first-run state) is exactly that shape, so the dependency probe used to
# abort before the pip install block ever ran. Relax the preference for the
# call only, then restore it -- output and $LASTEXITCODE pass through.
function Invoke-Quiet([scriptblock]$Run) {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { & $Run } finally { $ErrorActionPreference = $prevEap }
}

# -- 0. Move to script directory --
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

# -- 1. Python detection + auto-install --
# Ordered probes: py -3.13, py -3.12, py -3, py, python. The first that
# reports >= 3.11 wins, and its own sys.executable is used for every later
# step so one interpreter does the version check, pip, ptos.py and ptos_web.py.
function Test-PythonLauncher([string[]]$Launcher) {
    if (-not (Get-Command $Launcher[0] -ErrorAction SilentlyContinue)) { return $null }
    $extra = @()
    if ($Launcher.Count -gt 1) { $extra = $Launcher[1..($Launcher.Count - 1)] }

    $probe = $extra + @("-c", "import sys; print(sys.version_info>=(3,11))")
    $ver = Invoke-Quiet { & $Launcher[0] @probe 2>$null }
    if ($LASTEXITCODE -ne 0 -or "$ver".Trim() -ne "True") { return $null }

    $exeProbe = $extra + @("-c", "import sys; print(sys.executable)")
    $exe = Invoke-Quiet { & $Launcher[0] @exeProbe 2>$null }
    if ($LASTEXITCODE -ne 0 -or -not $exe) { return $null }
    return "$exe".Trim()
}

function Get-PythonExe {
    $launchers = @(
        @("py", "-3.13"),
        @("py", "-3.12"),
        @("py", "-3"),
        @("py"),
        @("python")
    )
    foreach ($launcher in $launchers) {
        $exe = Test-PythonLauncher $launcher
        if ($exe) { return $exe }
    }
    return $null
}

function Get-PythonFromKnownLocations {
    $roots = @(
        (Join-Path $env:LocalAppData "Programs\Python"),
        $env:ProgramFiles
    )
    foreach ($root in $roots) {
        if (-not $root) { continue }
        foreach ($ver in @("Python313", "Python312", "Python311")) {
            $candidate = Join-Path $root "$ver\python.exe"
            if (-not (Test-Path $candidate)) { continue }
            $exe = Test-PythonLauncher @($candidate)
            if ($exe) { return $exe }
        }
    }
    return $null
}

$pythonExe = Get-PythonExe
if (-not $pythonExe) { $pythonExe = Get-PythonFromKnownLocations }
if (-not $pythonExe) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Python not found. Installing via winget..."
        Invoke-Quiet {
            winget install -e --id Python.Python.3.13 --silent `
                --accept-package-agreements --accept-source-agreements --scope user
        }
        if ($LASTEXITCODE -ne 0) {
            Write-Host "winget could not install Python (exit $LASTEXITCODE)."
        }

        $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" +
                    [System.Environment]::GetEnvironmentVariable("Path","User")
        $pythonExe = Get-PythonExe
        if (-not $pythonExe) { $pythonExe = Get-PythonFromKnownLocations }
    }
    if (-not $pythonExe) {
        Write-Host ""
        Write-Host "ERROR: Python 3.11+ was not found after installation."
        Write-Host "1. Close this window completely."
        Write-Host "2. Run run_ptos.bat again."
        Write-Host "Or install manually: winget install -e --id Python.Python.3.13"
        Read-Host "Press Enter to exit"
        exit 1
    }
}
Write-Host "Using Python: $pythonExe"

# -- 2. Git detection + auto-install --
# winget installs Git either machine-wide (C:\Program Files\Git) or user-scope
# (%LocalAppData%\Programs\Git), and a refreshed PATH is not reliably visible
# to Get-Command later in the same PowerShell 5.1 session, so probe both known
# roots before giving up.
function Add-GitFromKnownLocations {
    $roots = @()
    if ($env:ProgramFiles) { $roots += (Join-Path $env:ProgramFiles "Git\cmd") }
    if ($env:LocalAppData) { $roots += (Join-Path $env:LocalAppData "Programs\Git\cmd") }
    foreach ($root in $roots) {
        $candidate = Join-Path $root "git.exe"
        if (Test-Path $candidate) {
            $env:Path = $root + ";" + $env:Path
            return $true
        }
    }
    return $false
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "Git not found. Installing via winget..."
        Invoke-Quiet {
            winget install -e --id Git.Git --silent `
                --accept-package-agreements --accept-source-agreements
        }
        if ($LASTEXITCODE -ne 0) {
            Write-Host "winget could not install Git (exit $LASTEXITCODE)."
        }
        $env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" +
                    [System.Environment]::GetEnvironmentVariable("Path","User")
        if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
            $null = Add-GitFromKnownLocations
        }
    }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Write-Host ""
        Write-Host "ERROR: Git is required for PTOS."
        Write-Host "Install from: https://git-scm.com/download/win"
        Write-Host "Or run: winget install Git.Git"
        Read-Host "Press Enter to exit"
        exit 1
    }
}

# -- 2b. Syncthing (Windows runs its own daemon; PTOS never starts one) --
# PTOS syncs via Syncthing, which is assumed to already be installed
# and running on startup. The script detects it below (--sync-check) and
# prints install guidance when the daemon is missing. To pair this device
# with another: open http://127.0.0.1:8384 on both devices, add each other's
# device ID (Actions -> Show ID), and share the ptos-data folder as
# 'Send & Receive' (the folder ID must match on both devices).
# Verify with: ptos --sync-status

# -- 3. Locate or clone PTOS --
if (Test-Path "$scriptDir\ptos.py") {
    $ptosDir = $scriptDir
} elseif (Test-Path "$scriptDir\ptos\ptos.py") {
    $ptosDir = "$scriptDir\ptos"
} else {
    $ptosDir = "$scriptDir\ptos"
    Write-Step "Cloning PTOS from GitHub"
    $env:GIT_SSL_NO_VERIFY = "1"
    git clone https://github.com/godwinburby/ptos.git $ptosDir
    $env:GIT_SSL_NO_VERIFY = $null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: git clone failed."
        Read-Host "Press Enter to exit"
        exit 1
    }
}
Set-Location $ptosDir
Write-Host "PTOS found at: $ptosDir"

# -- 3b. Git pull (if repo) -- checked on every launch, BEFORE dependencies and
# first-time init, so a launcher fix (like this one) can reach an install whose
# launcher would otherwise crash before it ever got here.
if (Test-Path ".git") {
    Write-Host "Checking for updates..."
    $env:GIT_SSL_NO_VERIFY = "1"
    # Native git writes normal progress ("From github.com:...") to stderr, and
    # PowerShell 5.1 turns any native stderr into a terminating
    # NativeCommandError under $ErrorActionPreference = "Stop" -- even when the
    # command succeeded and even when stderr is redirected to $null. That killed
    # the launcher mid-update. Relax the preference for the git calls only, so a
    # failed fetch/pull falls through to the "continuing with local version"
    # branches below instead of aborting the script.
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        # Bounded the same way as the shell launchers: low-speed limits stand in
        # for GNU timeout (not available on Windows) so a dead link cannot hang
        # the launcher. Only pull when the fetch shows we are actually behind.
        git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=5 fetch --quiet origin main 2>$null | Out-Null
        $fetchOk = $LASTEXITCODE -eq 0
        $local = git rev-parse HEAD 2>$null
        $remote = git rev-parse origin/main 2>$null
        if ($fetchOk -and $local -and $remote -and "$local" -eq "$remote") {
            Write-Host "Already on latest version."
        } elseif ($fetchOk -and $local -and $remote) {
            Write-Host "Updating..."
            git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=5 pull --ff-only origin main 2>$null | Out-Null
            if ($LASTEXITCODE -eq 0) { Write-Host "Updated to latest version." }
            else { Write-Host "Could not reach GitHub - continuing with local version." }
        } else {
            Write-Host "Update check failed (offline?) - continuing with local version."
        }
    } finally {
        $ErrorActionPreference = $prevEap
        $env:GIT_SSL_NO_VERIFY = $null
    }
} else {
    Write-Host "Not a git repo - skipping update check."
}

# -- 4. Resolve data directory --
$parentDir = Split-Path -Parent $ptosDir
$homeFile = Join-Path $ptosDir ".ptos_home"
if (Test-Path $homeFile) {
    $dataDir = [System.IO.File]::ReadAllText($homeFile).Trim()
    Write-Host "Data directory: $dataDir (from .ptos_home)"
} else {
    $dataDir = Join-Path $parentDir "ptos-data"
    if (-not (Test-Path $dataDir)) {
        Write-Step "Creating data directory"
        New-Item -ItemType Directory -Path $dataDir | Out-Null
        Write-Host "Data directory created at: $dataDir"
    } else {
        Write-Host "Data directory: $dataDir"
    }
    [System.IO.File]::WriteAllText($homeFile, "$dataDir`n")
    Write-Host "Configured .ptos_home -> $dataDir"
}

# -- 5. Set PTOS_HOME for this session --
$env:PTOS_HOME = $dataDir

# -- 6. Install runtime dependencies (requirements.txt) --
$configDir = Join-Path $dataDir "config"
$freshInstall = -not (Test-Path $configDir)

function Test-PtosDeps([string]$Exe, [string]$Modules = "flask, tomli_w") {
    Invoke-Quiet { & $Exe -c "import $Modules" 2>$null | Out-Null }
    return ($LASTEXITCODE -eq 0)
}

function Test-Pip([string]$Exe) {
    Invoke-Quiet { & $Exe -m pip --version 2>$null | Out-Null }
    return ($LASTEXITCODE -eq 0)
}

$forcePip = $env:PTOS_FORCE_PIP -eq "1"
# On a fresh install (no config/ yet) install requirements unconditionally, so
# a first run never depends on interpreting a failed probe. pip install is
# idempotent; daily launches keep the fast probe.
if ($forcePip -or $freshInstall -or -not (Test-PtosDeps $pythonExe)) {
    Write-Step "Installing runtime dependencies (flask, tomli-w)"
    if (-not (Test-Pip $pythonExe)) {
        Write-Host "pip not found for this Python - bootstrapping with ensurepip..."
        Invoke-Quiet { & $pythonExe -m ensurepip --upgrade }
    }
    & $pythonExe -m pip install -r "$ptosDir\requirements.txt" --quiet
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Retrying with full pip output..."
        & $pythonExe -m pip install -r "$ptosDir\requirements.txt"
        if ($LASTEXITCODE -ne 0) {
            Write-Host ""
            Write-Host "ERROR: Could not install Python packages required by PTOS."
            Write-Host "Run this exact command, then re-run run_ptos.bat:"
            Write-Host ""
            Write-Host "  `"$pythonExe`" -m pip install -r `"$ptosDir\requirements.txt`""
            Read-Host "Press Enter to exit"
            exit 1
        }
    }
    if (-not (Test-PtosDeps $pythonExe)) {
        Write-Host ""
        Write-Host "ERROR: PTOS dependencies are missing (flask / tomli-w)."
        Write-Host "Run this exact command, then re-run run_ptos.bat:"
        Write-Host ""
        Write-Host "  `"$pythonExe`" -m pip install -r `"$ptosDir\requirements.txt`""
        Read-Host "Press Enter to exit"
        exit 1
    }
    Write-Host "Dependencies ready."
}

# -- 7. First-time init (only if config/ doesn't exist) --
if (-not (Test-Path $configDir)) {
    Write-Step "Initialising PTOS"
    & $pythonExe ptos.py --init
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: ptos --init failed."
        Read-Host "Press Enter to exit"
        exit 1
    }

    Write-Step "Your Name"
    $userName = Read-Host "Enter your name (leave blank for 'User')"
    if ($userName) {
        & $pythonExe ptos.py --set-name $userName
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Name set to: $userName"
        } else {
            Write-Host "Warning: Could not set name."
        }
    }
    Write-Host "PTOS initialised."
} else {
    Write-Host "PTOS already initialised (config/ exists)."
}

# -- 7b. Syncthing detection (Windows runs its own daemon; never started here) --
# --sync-check exits 1 when Syncthing is absent, which is a normal state -- run
# it through Invoke-Quiet so the expected non-zero exit can never abort here.
Invoke-Quiet { & $pythonExe ptos.py --sync-check 2>$null | Out-Null }
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Syncthing not detected. Install it from https://syncthing.net/downloads/"
    Write-Host "and enable 'Run as a Windows service' during setup."
    Write-Host "Once it is running, pair devices at http://127.0.0.1:8384"
    Write-Host "(share the PTOS data folder: $dataDir). You can ignore this"
    Write-Host "message if you're not syncing across devices."
}

# -- 9. Kill anything on port 5000 --
Write-Step "Checking port 5000"
$conn = Get-NetTCPConnection -LocalPort 5000 -State Listen -ErrorAction SilentlyContinue
if ($conn) {
    foreach ($c in $conn) {
        Write-Host "Stopping process $($c.OwningProcess) on port 5000..."
        Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 1
}
Write-Host "Port 5000 ready."

# -- 9b. Never start the server with missing runtime deps --
if (-not (Test-PtosDeps $pythonExe)) {
    Write-Host ""
    Write-Host "ERROR: PTOS dependencies are missing (flask / tomli-w)."
    Write-Host "Run this exact command, then re-run run_ptos.bat:"
    Write-Host ""
    Write-Host "  `"$pythonExe`" -m pip install -r `"$ptosDir\requirements.txt`""
    Read-Host "Press Enter to exit"
    exit 1
}

# -- 10. Start Flask and open browser --
Write-Banner "Starting PTOS Web Server"
Write-Host "Open in browser: http://localhost:5000"
Write-Host "Press Ctrl+C in this window to stop the server."
Write-Host ""

$proc = Start-Process -FilePath $pythonExe -ArgumentList "ptos_web.py" `
    -PassThru -NoNewWindow

# Kill Flask when PowerShell exits
Register-EngineEvent -SourceIdentifier PowerShell.Exiting -Action {
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
}

# Health check (up to 15s)
Write-Host "Waiting for server..." -NoNewline
$serverReady = $false
for ($i = 0; $i -lt 15; $i++) {
    try {
        $tcp = [System.Net.Sockets.TcpClient]::new()
        $result = $tcp.ConnectAsync("127.0.0.1", 5000).Wait(1000)
        if ($result) { $serverReady = $true; $tcp.Close(); break }
        $tcp.Close()
    } catch {}
    Write-Host "." -NoNewline
    Start-Sleep -Seconds 1
}
Write-Host ""

if ($serverReady) {
    Start-Process "http://localhost:5000"
} else {
    Write-Host ""
    Write-Host "Server is taking longer than usual to start."
    Write-Host "Waiting for server to become available..."
    for ($i = 0; $i -lt 120; $i++) {
        try {
            $tcp = [System.Net.Sockets.TcpClient]::new()
            $result = $tcp.ConnectAsync("127.0.0.1", 5000).Wait(1000)
            if ($result) { $tcp.Close(); Start-Process "http://localhost:5000"; break }
            $tcp.Close()
        } catch {}
        Start-Sleep -Seconds 1
    }
}

# -- 11. Wait for Flask, then clean up --
try {
    Wait-Process -Id $proc.Id -ErrorAction SilentlyContinue
} finally {
    if (-not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
}
