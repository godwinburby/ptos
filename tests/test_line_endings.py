"""The line-ending guards must stay in place.

`.gitattributes`, `.editorconfig`, `.vscode/settings.json` and the CI
`line-endings` job are what keep CRLF out of the index and the Windows
launchers CRLF in the working tree. Nothing else pins them, so a quiet
deletion or a weaker setting would otherwise go unnoticed.
"""
import json
import os
import re

import pytest
import yaml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GITATTRIBUTES = os.path.join(REPO, ".gitattributes")
EDITORCONFIG = os.path.join(REPO, ".editorconfig")
VSCODE = os.path.join(REPO, ".vscode", "settings.json")
WORKFLOW = os.path.join(REPO, ".github", "workflows", "tests.yml")


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestGitAttributes:
    def test_exists(self):
        assert os.path.exists(GITATTRIBUTES), GITATTRIBUTES

    def test_text_files_normalize_to_lf(self):
        assert "* text=auto eol=lf" in _read(GITATTRIBUTES)

    @pytest.mark.parametrize("pattern", ["*.bat", "*.cmd", "*.ps1"])
    def test_windows_scripts_check_out_as_crlf(self, pattern):
        rule = re.compile(r"^" + re.escape(pattern) + r"\s+text\s+eol=crlf\s*$", re.M)
        assert rule.search(_read(GITATTRIBUTES)), pattern


class TestEditorConfig:
    def _sections(self):
        sections = {}
        current = None
        for raw in _read(EDITORCONFIG).splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("[") and line.endswith("]"):
                current = line[1:-1]
                sections[current] = {}
            elif current is not None and "=" in line:
                key, value = line.split("=", 1)
                sections[current][key.strip()] = value.strip()
        return sections

    def test_default_is_lf(self):
        assert self._sections()["*"]["end_of_line"] == "lf"

    def test_windows_scripts_override_to_crlf(self):
        assert self._sections()["*.{bat,cmd,ps1}"]["end_of_line"] == "crlf"


class TestVsCodeSettings:
    def _settings(self):
        return json.loads(_read(VSCODE))

    def test_default_is_lf(self):
        assert self._settings()["files.eol"] == "\n"

    @pytest.mark.parametrize("language", ["powershell", "bat"])
    def test_windows_scripts_override_to_crlf(self, language):
        assert self._settings()[f"[{language}]"]["files.eol"] == "\r\n"


@pytest.fixture(scope="module")
def line_job():
    return yaml.safe_load(_read(WORKFLOW))["jobs"]["line-endings"]


class TestWorkflow:
    def _runs(self, job):
        return "\n".join(step.get("run", "") for step in job["steps"])

    def test_runs_on_linux(self, line_job):
        assert line_job["runs-on"] == "ubuntu-latest"

    def test_rejects_non_lf_in_the_index(self, line_job):
        assert "i/(lf|none|-text)" in self._runs(line_job)

    def test_requires_crlf_for_windows_scripts(self, line_job):
        runs = self._runs(line_job)
        for pattern in ("'*.ps1'", "'*.bat'", "'*.cmd'"):
            assert pattern in runs, pattern
        assert "w/crlf" in runs
