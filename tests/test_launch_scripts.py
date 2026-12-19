"""The start scripts are shell, so there is no test runner for them — pin the
launcher behaviour that was fixed (see SPEC-ptos-hardening Phase 3) by
asserting on the script text, and syntax-check them with bash where available.
"""
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANDROID = os.path.join(ROOT, "run_ptos_android.sh")
LINUX = os.path.join(ROOT, "run_ptos_linux.sh")
CHANGELOG_CHECKER = os.path.join(ROOT, "scripts", "check_changelog.sh")
BAT = os.path.join(ROOT, "run_ptos.bat")
BASH = shutil.which("bash")


def _real_bash_available(bash=None):
    if bash is None:
        bash = shutil.which("bash")
    if bash is None:
        return False
    try:
        result = subprocess.run(
            [bash, "-c", "printf ok"],
            capture_output=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0 and result.stdout.strip() == b"ok"


requires_bash = pytest.mark.skipif(
    not _real_bash_available(BASH),
    reason="real bash not available",
)


def test_real_bash_probe_returns_false_when_missing(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert not _real_bash_available()


def test_real_bash_probe_returns_false_when_stub_fails(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: "bash-stub")

    def failed_probe(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 1, b"", b"Windows Subsystem")

    monkeypatch.setattr(subprocess, "run", failed_probe)
    assert not _real_bash_available()


def test_real_bash_probe_returns_true_when_command_succeeds(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: "bash")

    def successful_probe(*args, **kwargs):
        return subprocess.CompletedProcess(args[0], 0, b"ok", b"")

    monkeypatch.setattr(subprocess, "run", successful_probe)
    assert _real_bash_available()


def _read(path):
    """Read a text file, trying UTF-8 first and falling back to UTF-16."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except UnicodeDecodeError:
        with open(path, encoding="utf-16") as f:
            return f.read()


def test__read_handles_utf8_and_utf16():
    """Verify _read can read both UTF-8 and UTF-16 encoded files."""
    import tempfile
    import os

    # Test UTF-8 file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("UTF-8 content\n")
        utf8_path = f.name

    try:
        text = _read(utf8_path)
        assert "UTF-8 content" in text
    finally:
        os.unlink(utf8_path)

    # Test UTF-16 file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-16") as f:
        f.write("UTF-16 content\n")
        utf16_path = f.name

    try:
        text = _read(utf16_path)
        assert "UTF-16 content" in text
    finally:
        os.unlink(utf16_path)


def _extract_function(text, name):
    match = re.search(r"(?ms)^function " + re.escape(name) + r"\b.*?^}", text)
    assert match, "function %s not found in run_ptos.ps1" % name
    return match.group(0)


def _ps_exe():
    if sys.platform != "win32":
        return None
    return shutil.which("powershell") or shutil.which("pwsh")


class TestScriptSyntax:
    @requires_bash
    @pytest.mark.parametrize("script", [ANDROID, LINUX])
    def test_bash_n(self, script):
        result = subprocess.run(
            [BASH, "-n"], input=_read(script).encode("utf-8"), capture_output=True)
        assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")

    @requires_bash
    def test_changelog_checker_syntax(self):
        result = subprocess.run(
            ["bash", "-n"], input=_read(CHANGELOG_CHECKER).encode("utf-8"),
            capture_output=True)
        assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")


class TestAndroidLauncher:
    @pytest.fixture(autouse=True)
    def _text(self):
        self.text = _read(ANDROID)

    def test_update_check_is_bounded(self):
        assert "GIT_TERMINAL_PROMPT=0 timeout 8 git" in self.text
        assert "timeout 30 git pull" in self.text
        assert "command -v timeout" in self.text

    def test_missing_timeout_skips_update(self):
        assert "Skipping update check ('timeout' not available)" in self.text
        assert self.text.count("fetch --quiet origin main") == 1

    def test_update_check_runs_every_launch(self):
        assert "UPDATE_INTERVAL" not in self.text
        assert "UPDATE_STAMP" not in self.text
        assert "FORCE_UPDATE" not in self.text
        assert ".ptos_last_update" not in self.text
        assert "--update" not in self.text
        assert "Skipping update check (checked recently)" not in self.text

    def test_fetch_failure_is_reported(self):
        assert "Update check failed (offline?)" in self.text

    def test_dependency_gate_covers_flask_and_tomli_w(self):
        assert 'import flask, tomli_w' in self.text
        assert 'import flask" 2>/dev/null' not in self.text

    def test_dependency_failure_is_fatal(self):
        assert "Could not install Python packages required by PTOS." in self.text
        assert "PTOS dependencies are missing (flask / tomli-w)." in self.text
        assert self.text.count("exit 1") >= 2

    def test_force_pip_env_is_honored(self):
        assert "PTOS_FORCE_PIP" in self.text

    def test_git_is_installed_before_the_clone(self):
        assert "pkg install -y git" in self.text
        assert self.text.index("pkg install -y git") < self.text.index("git clone")
        assert "Install it manually:  pkg install git" in self.text

    def test_clone_failure_is_fatal(self):
        assert "if ! git clone" in self.text
        assert "Could not clone PTOS from GitHub" in self.text

    def test_init_failure_is_fatal(self):
        assert "if ! python ptos.py --init" in self.text
        assert "ERROR: ptos --init failed." in self.text

    def test_pip_bootstrap_fallback(self):
        assert "python -m ensurepip --upgrade" in self.text

    def test_first_run_installs_deps_unconditionally(self):
        assert 'FRESH_INSTALL=1' in self.text
        assert '[ "$FRESH_INSTALL" = "1" ]' in self.text

    def test_update_check_precedes_dependencies_and_init(self):
        update = self.text.index("Checking for updates...")
        assert update < self.text.index("Install runtime dependencies")
        assert update < self.text.index("Initialising PTOS")

    def test_widget_shortcut_wrapper(self):
        assert ".shortcuts/run_ptos.sh" in self.text
        assert 'exec bash \\"$PTOS_DIR/run_ptos_android.sh\\"' in self.text

    def test_no_hardcoded_port(self):
        assert "localhost:5000" not in self.text
        assert "http://localhost:5000" not in self.text

    def test_port_comes_from_config(self):
        assert "PTOS_PORT" in self.text
        assert "[server]" in self.text or "ptos.get_config" in self.text
        assert 'PTOS_URL="http://localhost:$PTOS_PORT"' in self.text

    def test_port_guards_against_garbage(self):
        assert "*[!0-9]*" in self.text

    def test_fast_poll(self):
        assert "sleep 0.25" in self.text

    def test_no_unconditional_startup_sleep(self):
        assert "\npkill -f \"python.*ptos_web.py\" 2>/dev/null || true\nsleep 1\n" \
            not in self.text

    def test_readiness_checks_process_liveness(self):
        assert self.text.count('kill -0 "$FLASK_PID"') >= 2

    def test_all_urls_use_variable(self):
        for line in self.text.splitlines():
            if "curl -s" in line or "am start" in line:
                assert "localhost:5000" not in line, line
                if "http" in line:
                    assert "$PTOS_URL" in line, line


class TestLinuxLauncher:
    @pytest.fixture(autouse=True)
    def _text(self):
        self.text = _read(LINUX)

    def test_update_check_is_bounded(self):
        assert "GIT_TERMINAL_PROMPT=0 timeout 8 git" in self.text
        assert "timeout 30 git pull" in self.text
        assert "command -v timeout" in self.text

    def test_missing_timeout_skips_update(self):
        assert "Skipping update check ('timeout' not available)" in self.text
        assert self.text.count("fetch --quiet origin main") == 1

    def test_update_check_runs_every_launch(self):
        assert "UPDATE_INTERVAL" not in self.text
        assert "UPDATE_STAMP" not in self.text
        assert "FORCE_UPDATE" not in self.text
        assert ".ptos_last_update" not in self.text
        assert "--update" not in self.text
        assert "Skipping update check (checked recently)" not in self.text

    def test_fetch_failure_is_reported(self):
        assert "Update check failed (offline?)" in self.text

    def test_dependency_gate_covers_flask_and_tomli_w(self):
        assert 'import flask, tomli_w' in self.text
        assert 'import flask" 2>/dev/null' not in self.text

    def test_dependency_failure_is_fatal(self):
        assert "Could not install Python packages required by PTOS." in self.text
        assert "PTOS dependencies are missing (flask / tomli-w)." in self.text
        assert self.text.count("exit 1") >= 2

    def test_force_pip_env_is_honored(self):
        assert "PTOS_FORCE_PIP" in self.text

    def test_git_is_installed_before_the_clone(self):
        assert "Git not found. Installing..." in self.text
        assert self.text.index("command -v git") < self.text.index("git clone")
        assert "Install it manually, e.g.:  sudo apt install git" in self.text

    def test_clone_failure_is_fatal(self):
        assert "if ! git clone" in self.text
        assert "Could not clone PTOS from GitHub" in self.text

    def test_init_failure_is_fatal(self):
        assert "if ! $PYTHON ptos.py --init" in self.text
        assert "ERROR: ptos --init failed." in self.text

    def test_break_system_packages_only_when_supported(self):
        assert "pip install --help" in self.text
        assert 'PIP_EXTRA=" --break-system-packages"' in self.text
        assert "--break-system-packages --quiet" not in self.text

    def test_pip_bootstrap_fallback(self):
        assert '$PYTHON -m ensurepip --upgrade' in self.text

    def test_first_run_installs_deps_unconditionally(self):
        assert "FRESH_INSTALL=1" in self.text
        assert '[ "$FRESH_INSTALL" = "1" ]' in self.text

    def test_update_check_precedes_dependencies_and_init(self):
        update = self.text.index("Checking for updates...")
        assert update < self.text.index("Install runtime dependencies")
        assert update < self.text.index("Initialising PTOS")

    def test_no_hardcoded_port(self):
        assert "localhost:5000" not in self.text

    def test_port_comes_from_config(self):
        assert "PTOS_PORT" in self.text
        assert "ptos.get_config" in self.text
        assert 'PTOS_URL="http://localhost:$PTOS_PORT"' in self.text

    def test_port_guards_against_garbage(self):
        assert "*[!0-9]*" in self.text

    def test_fast_poll(self):
        assert "sleep 0.25" in self.text

    def test_no_unconditional_startup_sleep(self):
        assert '\n        kill "$PID" 2>/dev/null || kill -9 "$PID" ' \
            '2>/dev/null || true\n        sleep 1\n' not in self.text
        assert 'fuser -k "$PTOS_PORT"/tcp 2>/dev/null || true\n    sleep 1\n' \
            not in self.text

    def test_readiness_checks_process_liveness(self):
        assert self.text.count('kill -0 "$FLASK_PID"') >= 2

    def test_all_urls_use_variable(self):
        for line in self.text.splitlines():
            if "curl -s" in line or "xdg-open" in line:
                assert "localhost:5000" not in line, line
                if "http" in line:
                    assert "$PTOS_URL" in line, line


class TestWindowsLauncher:
    WINDOWS = os.path.join(ROOT, "run_ptos.ps1")

    @pytest.fixture(autouse=True)
    def _text(self):
        self.text = _read(self.WINDOWS)

    def test_update_check_is_bounded_and_conditional(self):
        assert "http.lowSpeedLimit" in self.text
        assert "fetch --quiet origin main" in self.text
        assert "pull --ff-only origin main" in self.text
        assert 'pull --ff-only origin main 2>$null' in self.text
        assert '2>$null | Out-Null' in self.text

    def test_update_check_runs_every_launch(self):
        assert "git pull 2>&1 | Out-Null" not in self.text
        assert "UPDATE_INTERVAL" not in self.text
        assert "--update" not in self.text

    def test_messages_match_shell_launchers(self):
        assert "Already on latest version." in self.text
        assert "Updated to latest version." in self.text
        assert "Update check failed (offline?)" in self.text
        assert "Not a git repo - skipping update check." in self.text

    def test_python_probes_prefer_specific_versions(self):
        for probe in ('"py", "-3.13"', '"py", "-3.12"', '"py", "-3"',
                      '"py"', '"python"'):
            assert probe in self.text, probe

    def test_python_is_normalized_via_sys_executable(self):
        assert "sys.executable" in self.text
        assert "Start-Process -FilePath $pythonExe" in self.text
        assert "& $pythonExe ptos.py --init" in self.text

    def test_post_winget_falls_back_to_known_locations(self):
        assert "LocalAppData" in self.text
        for folder in ("Python313", "Python312", "Python311"):
            assert folder in self.text, folder

    def test_re_run_message_after_failed_python_install(self):
        assert "Python 3.11+ was not found after installation." in self.text
        assert "Run run_ptos.bat again." in self.text
        assert "winget install -e --id Python.Python.3.13" in self.text

    def test_dependency_gate_covers_flask_and_tomli_w(self):
        assert 'import $Modules' in self.text
        assert '[string]$Modules = "flask, tomli_w"' in self.text
        assert 'import flask" 2>$null' not in self.text

    def test_dependency_failure_is_fatal(self):
        assert "Could not install Python packages required by PTOS." in self.text
        assert "PTOS dependencies are missing (flask / tomli-w)." in self.text
        assert "WARNING: dependency install may have failed." not in self.text

    def test_force_pip_env_is_honored(self):
        assert "PTOS_FORCE_PIP" in self.text

    def test_server_start_is_gated_on_deps(self):
        launch = self.text.index("Start-Process -FilePath $pythonExe")
        gate = self.text.index("PTOS dependencies are missing (flask / tomli-w).")
        assert gate < launch

    def test_redirected_probes_run_through_invoke_quiet(self):
        """PS 5.1 turns redirected native stderr into a terminating error under
        $ErrorActionPreference = "Stop". Every call that expects to fail must be
        wrapped, or the launcher dies before its recovery code runs."""
        assert "function Invoke-Quiet" in self.text
        assert '$ErrorActionPreference = "Continue"' in self.text
        sites = []
        in_git_block = False
        for line in self.text.splitlines():
            stripped = line.strip()
            if stripped.startswith("$prevEap = $ErrorActionPreference"):
                in_git_block = True
            elif stripped.startswith("$ErrorActionPreference = $prevEap"):
                in_git_block = False
                continue
            if stripped.startswith("#"):
                continue
            if "2>$null" in stripped or "2>&1" in stripped:
                sites.append((stripped, in_git_block or "Invoke-Quiet" in stripped))
        assert len(sites) >= 6
        for line, guarded in sites:
            assert guarded, line

    def test_first_run_installs_deps_unconditionally(self):
        assert "$freshInstall = -not (Test-Path $configDir)" in self.text
        assert "if ($forcePip -or $freshInstall -or -not (Test-PtosDeps $pythonExe))" in self.text

    def test_pip_bootstrap_fallback(self):
        assert "function Test-Pip" in self.text
        assert "-m ensurepip --upgrade" in self.text

    def test_git_known_location_fallback(self):
        assert "function Add-GitFromKnownLocations" in self.text
        assert 'Join-Path $env:ProgramFiles "Git\\cmd"' in self.text
        assert 'Join-Path $env:LocalAppData "Programs\\Git\\cmd"' in self.text

    def test_update_check_precedes_dependencies_and_init(self):
        update = self.text.index("Checking for updates...")
        assert update < self.text.index("Install runtime dependencies")
        assert update < self.text.index("Initialising PTOS")

    def test_dependency_probe_does_not_abort_launcher(self, tmp_path):
        ps = _ps_exe()
        if ps is None:
            pytest.skip("powershell not available")
        funcs = "\n".join([
            _extract_function(self.text, "Invoke-Quiet"),
            _extract_function(self.text, "Test-PtosDeps"),
        ])
        script = tmp_path / "probe.ps1"
        script.write_text(
            '$ErrorActionPreference = "Stop"\n'
            + funcs
            + "\n$exe = '" + sys.executable.replace("'", "''") + "'\n"
            + "if (Test-PtosDeps $exe 'ptos_module_that_does_not_exist_xyz') {\n"
            + "    Write-Output 'UNEXPECTED-TRUE'\n"
            + "} else {\n"
            + "    Write-Output 'PROBE-SURVIVED'\n"
            + "}\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "PROBE-SURVIVED" in result.stdout

    def test_python_launcher_probe_does_not_abort_launcher(self, tmp_path):
        ps = _ps_exe()
        if ps is None:
            pytest.skip("powershell not available")
        cmd = tmp_path / "fail_probe.cmd"
        cmd.write_bytes(b"@echo off\r\necho probe boom 1>&2\r\nexit /b 1\r\n")
        funcs = "\n".join([
            _extract_function(self.text, "Invoke-Quiet"),
            _extract_function(self.text, "Test-PythonLauncher"),
        ])
        script = tmp_path / "launcher.ps1"
        script.write_text(
            '$ErrorActionPreference = "Stop"\n'
            + funcs
            + "\n$launcher = '" + str(cmd).replace("'", "''") + "'\n"
            + "$exe = Test-PythonLauncher @($launcher)\n"
            + "if ($exe) {\n"
            + "    Write-Output 'UNEXPECTED-TRUE'\n"
            + "} else {\n"
            + "    Write-Output 'LAUNCHER-PROBE-SURVIVED'\n"
            + "}\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "LAUNCHER-PROBE-SURVIVED" in result.stdout

    def test_ps1_parses(self):
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if ps is None:
            pytest.skip("powershell not available")
        script = (
            "$tokens = $null; $errs = $null; "
            "$null = [System.Management.Automation.Language.Parser]::ParseFile("
            f"'{self.WINDOWS}', [ref]$tokens, [ref]$errs); "
            "if ($errs -and $errs.Count -gt 0) { "
            "$errs | ForEach-Object { Write-Output $_.Message }; exit 1 }; exit 0"
        )
        result = subprocess.run([ps, "-NoProfile", "-Command", script],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr


class TestBatLauncher:
    @pytest.fixture(autouse=True)
    def _text(self):
        self.text = _read(BAT)

    def test_clone_skips_the_refresh(self):
        # A clone updates run_ptos.ps1 through the launcher's own git pull.
        # Overwriting the tracked file also dirties the working tree (GitHub
        # serves LF, this repo checks *.ps1 out as CRLF) and can destroy a
        # local launcher fix being tested. No trailing slash on .git: "exist"
        # must also match a worktree's .git file, not just a directory.
        assert 'if exist "%~dp0.git" goto launch' in self.text
        assert self.text.index('if exist "%~dp0.git" goto launch') < self.text.index("curl.exe")

    def test_launcher_is_refreshed_without_a_clone(self):
        # A .bat-only install has no git pull, so the bootstrap still has to
        # download the current launcher on every run -- never only when the
        # file is missing (that left .bat-only users on a stale launcher).
        assert 'if not exist "%PS1_PATH%" (\n    echo Downloading' not in self.text
        assert "curl.exe -fsSL" in self.text
        assert 'move /y "%PS1_NEW%" "%PS1_PATH%"' in self.text

    def test_offline_launch_keeps_the_saved_copy(self):
        assert 'if not exist "%PS1_PATH%" (' in self.text
        assert "using the saved copy." in self.text

    def test_download_fails_on_http_errors(self):
        # -f turns a 404 body into a non-zero exit instead of saving it as the
        # launcher; -sS keeps the error message while staying quiet otherwise.
        assert "-fsSL" in self.text
