"""Guard the encoding and catalog prerequisites for query folder management."""
import os
import subprocess


REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_tracked_source_and_markdown_files_are_utf8():
    paths = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, check=True,
        capture_output=True).stdout.split(b"\0")
    checked = (".py", ".js", ".html", ".md")
    invalid = []
    for raw_path in paths:
        if not raw_path:
            continue
        path = raw_path.decode("utf-8")
        if not path.endswith(checked):
            continue
        try:
            with open(os.path.join(REPO, path), "rb") as source:
                source.read().decode("utf-8")
        except UnicodeDecodeError:
            invalid.append(path)
    assert not invalid, "Files are not valid UTF-8: " + ", ".join(invalid)


def test_changelog_has_one_header():
    with open(os.path.join(REPO, "CHANGELOG.md"), encoding="utf-8") as changelog:
        assert changelog.read().count("# CHANGELOG") == 1


def test_query_folder_controller_has_no_utf8_bom():
    path = os.path.join(REPO, "web_static", "js", "queries_controller.js")
    with open(path, "rb") as source:
        assert not source.read().startswith(b"\xef\xbb\xbf")
