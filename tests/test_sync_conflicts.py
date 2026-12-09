import os
import pytest
import ptos
from ptos import (find_sync_conflicts, diff_records_conflict,
                  diff_todos_conflict, _strip_conflict_suffix,
                  _parse_conflict_meta, _classify_conflict,
                  _name_parts, _decoration_noise, _is_safe_suffix,
                  _has_conflict_signal, _pair_similar_siblings)


class TestStripConflictSuffix:
    def test_sync_conflict_marker(self):
        assert _strip_conflict_suffix(
            "2026.sync-conflict-20260911-113533-XAJ7GJU.log") == "2026.log"

    def test_sync_conflict_marker_todo(self):
        assert _strip_conflict_suffix(
            "todo.sync-conflict-20260827-111614-K4BHCH2.txt") == "todo.txt"

    def test_nextcloud(self):
        assert _strip_conflict_suffix(
            "2026-07-03 (conflict 2026-07-03-14-36-49).md") == "2026-07-03.md"

    def test_rclone_conflict1(self):
        assert _strip_conflict_suffix("2026.log.conflict1") == "2026.log"

    def test_rclone_conflict2(self):
        assert _strip_conflict_suffix("todo.txt.conflict2") == "todo.txt"

    def test_legacy_conflict_suffix(self):
        assert _strip_conflict_suffix("2026.log.conflict") == "2026.log"

    def test_no_conflict(self):
        assert _strip_conflict_suffix("2026.log") == "2026.log"


class TestParseConflictMeta:
    def test_sync_conflict_marker(self):
        device, detected = _parse_conflict_meta(
            "2026.sync-conflict-20260911-113533-XAJ7GJU.log")
        assert device == "XAJ7GJU"
        assert detected == "2026-09-11 11:35:33"

    def test_nextcloud(self):
        device, detected = _parse_conflict_meta(
            "2026-07-03 (conflict 2026-07-03-14-36-49).md")
        assert device is None
        assert detected == "2026-07-03 14:36:49"

    def test_rclone(self):
        device, detected = _parse_conflict_meta("2026.log.conflict1")
        assert device is None
        assert detected is None


class TestClassifyConflict:
    def test_done_file(self):
        assert _classify_conflict("todo", "done.sync-conflict-20260827.txt") == "done"

    def test_todo_file(self):
        assert _classify_conflict("todo", "todo.sync-conflict-20260827.txt") == "todo"

    def test_records(self):
        assert _classify_conflict("records", "2026.sync-conflict-20260911.log") == "records"


class TestNameParts:
    def test_normal(self):
        assert _name_parts("2026.log") == ("2026", ".log")

    def test_rclone_logical_extension(self):
        assert _name_parts("2026.log.conflict1") == ("2026", ".log")

    def test_uppercase_extension(self):
        assert _name_parts("todo.TXT") == ("todo", ".txt")


class TestDecorationNoise:
    def test_onedrive(self):
        assert _decoration_noise(
            "2026", "2026-DESKTOP-ABC123") == "-DESKTOP-ABC123"

    def test_space_before_parenthesis(self):
        assert _decoration_noise(
            "Home", "Home (backup 2026-11-03 2240)") == \
            " (backup 2026-11-03 2240)"

    def test_identical_stem(self):
        assert _decoration_noise("2026", "2026") is None

    def test_not_a_prefix(self):
        assert _decoration_noise("2026", "2025") is None

    def test_needs_separator(self):
        assert _decoration_noise("2026", "2026backup") is None


class TestSafeSuffix:
    @pytest.mark.parametrize("noise", [
        "-summary", "-archive", "-backup", "-bak", "-old", "-draft", "-copy",
        " (backup 2026-11-03 2240)", " (copy)", "_summary_2026",
    ])
    def test_safe(self, noise):
        assert _is_safe_suffix(noise)

    @pytest.mark.parametrize("noise", [
        "-DESKTOP-ABC123", " (conflicted copy)",
        ".sync-conflict-20261203-120000-ABCDEFG", "-2026-12-03",
    ])
    def test_not_safe(self, noise):
        assert not _is_safe_suffix(noise)


class TestConflictSignal:
    @pytest.mark.parametrize("noise", [
        "-DESKTOP-ABC123", "-LAPTOP", " (conflicted copy)",
        ".sync-conflict-20261203-120000-ABCDEFG", "-2026-12-03", "-20261203",
    ])
    def test_signals(self, noise):
        assert _has_conflict_signal(noise)

    @pytest.mark.parametrize("noise", [
        "-summary", "-notes", "-report", " (1)", "-2025", "-laptop",
    ])
    def test_non_signals(self, noise):
        assert not _has_conflict_signal(noise)


class TestPairSimilarSiblings:
    def test_pairs_onedrive(self):
        assert _pair_similar_siblings(
            ["2026.log", "2026-DESKTOP-ABC123.log"], {".log"}) == [
            ("2026.log", "2026-DESKTOP-ABC123.log")]

    def test_ignores_safe_suffix(self):
        assert _pair_similar_siblings(
            ["2026.log", "2026-summary.log"], {".log"}) == []

    def test_ignores_lowercase_word_suffix(self):
        assert _pair_similar_siblings(
            ["meeting.md", "meeting-minutes.md"], {".md"}) == []

    def test_no_canonical(self):
        assert _pair_similar_siblings(
            ["2026-DESKTOP-ABC123.log"], {".log"}) == []

    def test_wrong_extension(self):
        assert _pair_similar_siblings(
            ["2026.log", "2026-DESKTOP.toml"], {".log"}) == []

    def test_prefers_most_specific_canonical(self):
        assert _pair_similar_siblings(
            ["2026-12-05.md", "2026-12-05-DESKTOP-XYZ.md", "2026.md"],
            {".md"}) == [("2026-12-05.md", "2026-12-05-DESKTOP-XYZ.md")]

    def test_skips_trashed(self):
        assert _pair_similar_siblings(
            ["2026.log", ".trashed-123-2026-DESKTOP.log"], {".log"}) == []

    def test_prefers_plain_file_when_stems_collide(self):
        # rclone's `2026.log.conflict1` shares the logical stem `2026`;
        # another sibling must pair with `2026.log`, not the conflict file.
        assert _pair_similar_siblings(
            ["2026.log", "2026.log.conflict1", "2026 (conflicted copy).log"],
            {".log"}) == [("2026.log", "2026 (conflicted copy).log")]


class TestFindSyncConflicts:
    def test_no_conflicts(self, tmp_path):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("2026-01-01 type=expense amount=10\n")
        assert find_sync_conflicts() == []

    def test_detects_records_conflict(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("2026-01-01 type=expense amount=10\n")
        with open(os.path.join(records_dir,
                 "2026.sync-conflict-20260911-113533-XAJ7GJU.log"), "w") as f:
            f.write("2026-01-02 type=income amount=20\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["file_type"] == "records"
        assert conflicts[0]["device"] == "XAJ7GJU"
        assert "2026.log" in conflicts[0]["original_path"]

    def test_detects_legacy_conflict_suffix(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("")
        with open(os.path.join(records_dir, "2026.log.conflict"), "w") as f:
            f.write("")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["original_path"] == "records/2026.log"
        assert conflicts[0]["conflict_path"] == "records/2026.log.conflict"

    def test_detects_todo_conflict(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        with open(os.path.join(todo_dir, "todo.txt"), "w") as f:
            f.write("(A) Buy milk\n")
        with open(os.path.join(todo_dir,
                 "todo.sync-conflict-20260827-111614-K4BHCH2.txt"), "w") as f:
            f.write("(B) Buy eggs\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["file_type"] == "todo"

    def test_detects_done_conflict(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        with open(os.path.join(todo_dir, "done.txt"), "w") as f:
            f.write("x 2026-01-01 Finished task\n")
        with open(os.path.join(todo_dir,
                 "done.sync-conflict-20260827-111614-K4BHCH2.txt"), "w") as f:
            f.write("x 2026-01-02 Another done\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["file_type"] == "done"

    def test_excludes_trashed_files(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir,
                 ".trashed-1789295643-2026.sync-conflict-20260810.log"), "w") as f:
            f.write("")
        assert find_sync_conflicts() == []

    def test_excludes_stversions(self):
        records_dir = ptos.RECORDS_DIR
        stversions = os.path.join(records_dir, ".stversions")
        os.makedirs(stversions, exist_ok=True)
        with open(os.path.join(stversions,
                 "2026.sync-conflict-20260810.log"), "w") as f:
            f.write("")
        assert find_sync_conflicts() == []

    def test_multiple_conflicts(self):
        records_dir = ptos.RECORDS_DIR
        todo_dir = ptos.TODO_DIR
        os.makedirs(records_dir, exist_ok=True)
        os.makedirs(todo_dir, exist_ok=True)
        for dirpath, name in (
                (records_dir, "2026.log"),
                (todo_dir, "todo.txt"),
                (todo_dir, "done.txt")):
            with open(os.path.join(dirpath, name), "w") as f:
                f.write("")
        with open(os.path.join(records_dir,
                 "2026.sync-conflict-20260911-113533-XAJ7GJU.log"), "w") as f:
            f.write("")
        with open(os.path.join(todo_dir,
                 "todo.sync-conflict-20260827-111614-K4BHCH2.txt"), "w") as f:
            f.write("")
        with open(os.path.join(todo_dir,
                 "done.sync-conflict-20260827-111614-K4BHCH2.txt"), "w") as f:
            f.write("")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 3
        types = {c["file_type"] for c in conflicts}
        assert types == {"records", "todo", "done"}

    def test_notes_conflict(self):
        notes_dir = ptos.NOTES_DIR
        os.makedirs(notes_dir, exist_ok=True)
        with open(os.path.join(notes_dir, "meeting.md"), "w") as f:
            f.write("# Meeting\nOriginal content\n")
        with open(os.path.join(notes_dir,
                 "meeting.sync-conflict-20260911-113533-XAJ7GJU.md"), "w") as f:
            f.write("# Meeting\nConflicting content\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["file_type"] == "notes"

    def test_detects_onedrive_style_record_conflict(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("2026-01-01 type=expense amount=10\n")
        with open(os.path.join(records_dir,
                 "2026-DESKTOP-ABC123.log"), "w") as f:
            f.write("2026-01-02 type=income amount=20\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        c = conflicts[0]
        assert c["original_path"].endswith("records/2026.log")
        assert c["conflict_path"].endswith("records/2026-DESKTOP-ABC123.log")
        assert c["file_type"] == "records"
        assert c["device"] is None
        assert c["detected_at"] is None

    def test_detects_journal_onedrive_style_conflict(self):
        journal_dir = ptos.JOURNAL_DIR
        os.makedirs(journal_dir, exist_ok=True)
        with open(os.path.join(journal_dir, "2026-12-05.md"), "w") as f:
            f.write("today\n")
        with open(os.path.join(journal_dir,
                 "2026-12-05-DESKTOP-ABC123.md"), "w") as f:
            f.write("today again\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["original_path"].endswith(
            "journal/2026-12-05.md")
        assert conflicts[0]["file_type"] == "journal"

    def test_detects_conflicted_copy_todo(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        with open(os.path.join(todo_dir, "todo.txt"), "w") as f:
            f.write("(A) Buy milk\n")
        with open(os.path.join(todo_dir,
                 "todo (conflicted copy).txt"), "w") as f:
            f.write("(B) Buy eggs\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["original_path"].endswith("todo/todo.txt")
        assert conflicts[0]["file_type"] == "todo"

    def test_generic_conflict_word_recovers_real_original(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("")
        with open(os.path.join(records_dir,
                 "2026-conflict copy.log"), "w") as f:
            f.write("")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["original_path"].endswith("records/2026.log")
        assert conflicts[0]["conflict_path"].endswith(
            "records/2026-conflict copy.log")

    def test_no_duplicate_when_both_passes_match_one_file(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        for name in ("2026.log",
                     "2026.sync-conflict-20261203-120000-ABCDEFG.log",
                     "2026-DESKTOP-ABC123.log"):
            with open(os.path.join(records_dir, name), "w") as f:
                f.write("")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 2
        assert len({c["conflict_path"] for c in conflicts}) == 2
        by_path = {c["conflict_path"]: c for c in conflicts}
        conflict = by_path["records/2026.sync-conflict-20261203-120000-ABCDEFG.log"]
        assert conflict["device"] == "ABCDEFG"
        assert conflict["original_path"] == "records/2026.log"

    def test_safe_suffix_is_not_a_conflict(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        for name in ("2026.log", "2026-summary.log"):
            with open(os.path.join(records_dir, name), "w") as f:
                f.write("")
        assert find_sync_conflicts() == []

    def test_backup_note_with_date_is_not_a_conflict(self):
        notes_dir = ptos.NOTES_DIR
        os.makedirs(notes_dir, exist_ok=True)
        for name in ("Home.md", "Home (backup 2026-11-03 2240).md"):
            with open(os.path.join(notes_dir, name), "w") as f:
                f.write("# Home\n")
        assert find_sync_conflicts() == []

    def test_lowercase_word_suffix_is_not_a_conflict(self):
        notes_dir = ptos.NOTES_DIR
        os.makedirs(notes_dir, exist_ok=True)
        for name in ("meeting.md", "meeting-minutes.md"):
            with open(os.path.join(notes_dir, name), "w") as f:
                f.write("# Meeting\n")
        assert find_sync_conflicts() == []

    def test_onedrive_style_alone_is_not_a_conflict(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026-DESKTOP-X.log"), "w") as f:
            f.write("")
        assert find_sync_conflicts() == []

    def test_lone_conflict_named_note_is_not_a_conflict(self):
        notes_dir = ptos.NOTES_DIR
        os.makedirs(notes_dir, exist_ok=True)
        with open(os.path.join(
                notes_dir, "conflict-resolution-ideas.md"), "w") as f:
            f.write("# Ideas\n")
        assert find_sync_conflicts() == []

    def test_conflict_named_note_pairs_with_real_sync_file(self):
        notes_dir = ptos.NOTES_DIR
        os.makedirs(notes_dir, exist_ok=True)
        with open(os.path.join(
                notes_dir, "conflict-resolution-ideas.md"), "w") as f:
            f.write("# Ideas\n")
        with open(os.path.join(
                notes_dir,
                "conflict-resolution-ideas.sync-conflict-20261209-101010-ABCDEFG.md"),
                "w") as f:
            f.write("# Ideas\nMore\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["original_path"].endswith(
            "notes/conflict-resolution-ideas.md")
        assert conflicts[0]["conflict_path"].endswith(
            "notes/conflict-resolution-ideas.sync-conflict-20261209-101010-ABCDEFG.md")

    def test_no_conflict_is_its_own_original(self):
        records_dir = ptos.RECORDS_DIR
        notes_dir = ptos.NOTES_DIR
        os.makedirs(records_dir, exist_ok=True)
        os.makedirs(notes_dir, exist_ok=True)
        for name in ("2026.log",
                     "2026.sync-conflict-20261209-101010-ABCDEFG.log"):
            with open(os.path.join(records_dir, name), "w") as f:
                f.write("")
        for name in ("meeting-notes.md", "conflict-resolution-ideas.md"):
            with open(os.path.join(notes_dir, name), "w") as f:
                f.write("# Note\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        for c in conflicts:
            assert c["original_path"] != c["conflict_path"]

    def test_dropbox_conflicted_copy_pairs_with_canonical(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        with open(os.path.join(todo_dir, "todo.txt"), "w") as f:
            f.write("(A) Buy milk\n")
        with open(os.path.join(
                todo_dir, "todo (Alice's conflicted copy 2026-11-12).txt"),
                "w") as f:
            f.write("(B) Buy eggs\n")
        conflicts = find_sync_conflicts()
        assert len(conflicts) == 1
        assert conflicts[0]["original_path"].endswith("todo/todo.txt")

    def test_dropbox_conflicted_copy_without_canonical_is_not_a_conflict(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        with open(os.path.join(
                todo_dir, "todo (Alice's conflicted copy 2026-11-12).txt"),
                "w") as f:
            f.write("(B) Buy eggs\n")
        assert find_sync_conflicts() == []

    def test_orphan_conflict_file_is_not_listed(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(
                records_dir,
                "2026.sync-conflict-20261209-101010-ABCDEFG.log"), "w") as f:
            f.write("")
        assert find_sync_conflicts() == []

    def test_different_folder_is_not_a_pair(self):
        records_dir = ptos.RECORDS_DIR
        sub = os.path.join(records_dir, "other")
        os.makedirs(sub, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("")
        with open(os.path.join(sub, "2026-DESKTOP-X.log"), "w") as f:
            f.write("")
        assert find_sync_conflicts() == []

    def test_wrong_extension_is_not_a_pair(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("")
        with open(os.path.join(records_dir, "2026-DESKTOP.toml"), "w") as f:
            f.write("")
        assert find_sync_conflicts() == []


class TestDiffRecordsConflict:
    def test_append_only(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        orig = os.path.join(records_dir, "2026.log")
        conf = os.path.join(records_dir,
                "2026.sync-conflict-20260911-113533-XAJ7GJU.log")
        with open(orig, "w") as f:
            f.write("2026-01-01 type=expense amount=10\n")
            f.write("2026-01-02 type=expense amount=20\n")
        with open(conf, "w") as f:
            f.write("2026-01-01 type=expense amount=10\n")
            f.write("2026-01-03 type=income amount=30\n")
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_records_conflict(orig_rel, conf_rel)
        assert len(result["lines_only_in_conflict"]) == 1
        assert "income" in result["lines_only_in_conflict"][0]
        assert len(result["lines_only_in_original"]) == 1
        assert "2026-01-02" in result["lines_only_in_original"][0]
        assert len(result["edit_conflicts"]) == 0

    def test_same_date_type_is_a_hint_not_an_edit(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        orig = os.path.join(records_dir, "2026.log")
        conf = os.path.join(records_dir,
                "2026.sync-conflict-20260911-113533-XAJ7GJU.log")
        with open(orig, "w") as f:
            f.write("2026-01-01 type=expense amount=10\n")
        with open(conf, "w") as f:
            f.write("2026-01-01 type=expense amount=20\n")
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_records_conflict(orig_rel, conf_rel)
        assert result["edit_conflicts"] == []
        assert len(result["hints"]) == 1
        assert "amount=10" in result["hints"][0][0]
        assert "amount=20" in result["hints"][0][1]
        assert result["lines_only_in_conflict"] == [
            "2026-01-01 type=expense amount=20"]

    def test_same_id_is_an_edit_candidate(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        orig = os.path.join(records_dir, "2026.log")
        conf = os.path.join(records_dir,
                 "2026.sync-conflict-20260911-113533-XAJ7GJU.log")
        with open(orig, "w") as f:
            f.write("2026-01-01 type=expense id=abc amount=10\n")
        with open(conf, "w") as f:
            f.write("2026-01-01 type=expense id=abc amount=20\n")
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_records_conflict(orig_rel, conf_rel)
        assert len(result["edit_conflicts"]) == 1
        assert "amount=10" in result["edit_conflicts"][0][0]
        assert "amount=20" in result["edit_conflicts"][0][1]

    def test_identical_files(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        orig = os.path.join(records_dir, "2026.log")
        conf = os.path.join(records_dir,
                "2026.sync-conflict-20260911-113533-XAJ7GJU.log")
        content = "2026-01-01 type=expense amount=10\n"
        with open(orig, "w") as f:
            f.write(content)
        with open(conf, "w") as f:
            f.write(content)
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_records_conflict(orig_rel, conf_rel)
        assert len(result["lines_only_in_conflict"]) == 0
        assert len(result["lines_only_in_original"]) == 0
        assert len(result["edit_conflicts"]) == 0

    def _diff(self, orig_lines, conf_lines):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        orig = os.path.join(records_dir, "2026.log")
        conf = os.path.join(records_dir,
                "2026.sync-conflict-20260911-113533-XAJ7GJU.log")
        with open(orig, "w", encoding="utf-8") as f:
            f.write("".join(line + "\n" for line in orig_lines))
        with open(conf, "w", encoding="utf-8") as f:
            f.write("".join(line + "\n" for line in conf_lines))
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        return diff_records_conflict(orig_rel, conf_rel)

    def test_unrelated_same_day_records_are_not_paired(self):
        transport = ('2026-11-10 type=expense domain=self '
                     'category=transport amount=60 tag=auto')
        welfare = ('2026-11-10 type=expense domain=office '
                   'category="staff welfare" amount=115 tag=upi tag=snacks')
        result = self._diff([transport], [welfare])
        assert result["hints"] == []
        assert result["lines_only_in_conflict"] == [welfare]
        assert result["lines_only_in_original"] == [transport]

    def test_quoted_option_values_are_compared(self):
        old = '2026-11-10 type=expense category="staff welfare" amount=10'
        new = '2026-11-10 type=expense category="staff welfare" amount=20'
        result = self._diff([old], [new])
        assert result["hints"] == [(old, new)]

    def test_best_candidate_is_chosen_not_the_first(self):
        first = "2026-11-10 type=expense category=transport amount=10"
        second = "2026-11-10 type=expense category=food amount=10"
        changed = "2026-11-10 type=expense category=food amount=20"
        result = self._diff([first, second], [changed])
        assert result["hints"] == [(second, changed)]

    def test_each_original_is_paired_at_most_once(self):
        original = "2026-11-10 type=expense category=food amount=10"
        first = "2026-11-10 type=expense category=food amount=11"
        second = "2026-11-10 type=expense category=food amount=12"
        result = self._diff([original], [first, second])
        assert result["hints"] == [(original, first)]

    def test_duplicate_originals_pair_independently(self):
        original = "2026-11-10 type=expense category=food amount=10"
        first = "2026-11-10 type=expense category=food amount=11"
        second = "2026-11-10 type=expense category=food amount=12"
        result = self._diff([original, original], [first, second])
        assert result["hints"] == [(original, first), (original, second)]

    def test_hint_needs_at_least_half_the_fields(self):
        half_old = "2026-01-01 type=expense category=food"
        half_new = "2026-01-01 type=expense category=transport"
        assert self._diff([half_old], [half_new])["hints"] == [
            (half_old, half_new)]
        under_old = "2026-01-01 type=expense category=food amount=10"
        under_new = "2026-01-01 type=expense category=transport amount=20"
        assert self._diff([under_old], [under_new])["hints"] == []

    def test_note_edit_is_a_hint(self):
        old = '2026-01-01 type=expense note="bought lunch"'
        new = '2026-01-01 type=expense note="bought dinner"'
        result = self._diff([old], [new])
        assert result["hints"] == [(old, new)]

    def test_different_type_is_never_a_hint(self):
        old = "2026-01-01 type=expense category=food amount=10"
        new = "2026-01-01 type=income category=food amount=10"
        assert self._diff([old], [new])["hints"] == []


class TestDiffTodosConflict:
    def _write_todo(self, path, lines):
        with open(path, "w") as f:
            f.write("\n".join(lines) + "\n" if lines else "")

    def test_identical_todos(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        orig = os.path.join(todo_dir, "todo.txt")
        conf = os.path.join(todo_dir,
                "todo.sync-conflict-20260827-111614-K4BHCH2.txt")
        self._write_todo(orig, ["(A) Buy milk", "(B) Buy eggs"])
        self._write_todo(conf, ["(A) Buy milk", "(B) Buy eggs"])
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_todos_conflict(orig_rel, conf_rel)
        assert len(result["identical"]) == 2
        assert len(result["edit_conflicts"]) == 0
        assert len(result["only_in_conflict"]) == 0
        assert len(result["only_in_original"]) == 0

    def test_edit_conflicts(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        orig = os.path.join(todo_dir, "todo.txt")
        conf = os.path.join(todo_dir,
                "todo.sync-conflict-20260827-111614-K4BHCH2.txt")
        self._write_todo(orig, ["(A) Buy milk due:2026-09-01"])
        self._write_todo(conf, ["(B) Buy milk due:2026-08-15"])
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_todos_conflict(orig_rel, conf_rel)
        assert len(result["edit_conflicts"]) == 1
        orig_t, conf_t = result["edit_conflicts"][0]
        assert orig_t.priority == "A"
        assert conf_t.priority == "B"

    def test_unique_in_conflict(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        orig = os.path.join(todo_dir, "todo.txt")
        conf = os.path.join(todo_dir,
                "todo.sync-conflict-20260827-111614-K4BHCH2.txt")
        self._write_todo(orig, ["(A) Buy milk"])
        self._write_todo(conf, ["(A) Buy milk", "(B) Buy eggs"])
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_todos_conflict(orig_rel, conf_rel)
        assert len(result["only_in_conflict"]) == 1
        assert result["only_in_conflict"][0].priority == "B"

    def test_superset(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        orig = os.path.join(todo_dir, "done.txt")
        conf = os.path.join(todo_dir,
                "done.sync-conflict-20260827-111614-K4BHCH2.txt")
        self._write_todo(orig, [
            "x 2026-01-01 Task one",
            "x 2026-01-02 Task two",
            "x 2026-01-03 Task three",
        ])
        self._write_todo(conf, [
            "x 2026-01-01 Task one",
            "x 2026-01-02 Task two",
        ])
        orig_rel = os.path.relpath(orig, ptos.BASE_DIR).replace("\\", "/")
        conf_rel = os.path.relpath(conf, ptos.BASE_DIR).replace("\\", "/")
        result = diff_todos_conflict(orig_rel, conf_rel)
        assert len(result["only_in_original"]) == 1
        assert len(result["only_in_conflict"]) == 0
        assert len(result["edit_conflicts"]) == 0


class TestDoctorReportsConflicts:
    def test_conflict_warning(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("")
        with open(os.path.join(records_dir,
                 "2026.sync-conflict-20260911-113533-XAJ7GJU.log"), "w") as f:
            f.write("")
        errors, warnings, messages, fixes = ptos.doctor_check()
        conflict_warnings = [w for w in warnings if "sync conflict" in w.lower()]
        assert len(conflict_warnings) >= 1


class TestConflictsPageRenders:
    @staticmethod
    def _client():
        from ptos_web import app
        return app.test_client()

    def test_records_conflict_renders_actions(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("2026-01-01 type=expense id=abc amount=10\n")
        with open(os.path.join(records_dir,
                 "2026.sync-conflict-20260911-113533-XAJ7GJU.log"), "w") as f:
            f.write("2026-01-01 type=expense id=abc amount=99\n")
        resp = self._client().get("/conflicts")
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "Add" in html
        assert "Replace" in html
        assert "Skip" in html
        assert "loop.parent" not in html
        assert 'data-filetype="records"' in html
        assert "conflict-row" in html

    def test_todo_edit_conflict_renders(self):
        todo_dir = ptos.TODO_DIR
        os.makedirs(todo_dir, exist_ok=True)
        with open(os.path.join(todo_dir, "todo.txt"), "w") as f:
            f.write("(A) Buy milk due:2026-01-05\n")
        with open(os.path.join(todo_dir,
                 "todo.sync-conflict-20260827-111614-K4BHCH2.txt"), "w") as f:
            f.write("(B) Buy milk due:2026-01-06\n")
        resp = self._client().get("/conflicts")
        assert resp.status_code == 200
        assert "resolveTodoChoice" in resp.get_data(as_text=True)


class TestConflictFilterRecords:
    def test_get_log_files_excludes_conflict(self):
        records_dir = ptos.RECORDS_DIR
        os.makedirs(records_dir, exist_ok=True)
        with open(os.path.join(records_dir, "2026.log"), "w") as f:
            f.write("data\n")
        with open(os.path.join(records_dir,
                 "2026.sync-conflict-20260911.log"), "w") as f:
            f.write("conflict data\n")
        files = ptos.get_log_files()
        assert "2026.log" in files
        assert all("conflict" not in f.lower() for f in files)

    def test_list_dir_excludes_conflict(self):
        notes_dir = ptos.NOTES_DIR
        os.makedirs(notes_dir, exist_ok=True)
        with open(os.path.join(notes_dir, "meeting.md"), "w") as f:
            f.write("# Meeting\n")
        with open(os.path.join(notes_dir,
                 "meeting.sync-conflict-20260911.md"), "w") as f:
            f.write("# Conflict\n")
        result = ptos.list_dir("")
        names = [f["name"] for f in result["files"]]
        assert "meeting.md" in names
        assert not any("conflict" in n.lower() for n in names)


def _write(rel_or_dir, name, content):
    os.makedirs(rel_or_dir, exist_ok=True)
    with open(os.path.join(rel_or_dir, name), "w", encoding="utf-8") as f:
        f.write(content)


def _records_conflict():
    """A records conflict with one edit conflict and one unique line."""
    _write(ptos.RECORDS_DIR, "2026.log",
           "2026-01-01 type=expense amount=10\n"
           "2026-01-05 type=income amount=50\n")
    _write(ptos.RECORDS_DIR, "2026.sync-conflict-20260911-113533-XAJ7GJU.log",
           "2026-01-01 type=expense amount=99\n"
           "2026-01-08 type=expense amount=7\n")
    orig = "records/2026.log"
    conf = "records/2026.sync-conflict-20260911-113533-XAJ7GJU.log"
    return orig, conf


def _todo_conflict():
    _write(ptos.TODO_DIR, "todo.txt",
           "(A) Buy milk due:2026-01-05\nCall bob\n")
    _write(ptos.TODO_DIR, "todo.sync-conflict-20260827-111614-K4BHCH2.txt",
           "(B) Buy milk due:2026-01-06\nEmail alice\n")
    orig = "todo/todo.txt"
    conf = "todo/todo.sync-conflict-20260827-111614-K4BHCH2.txt"
    return orig, conf


def _read(rel):
    with open(os.path.join(ptos.BASE_DIR, rel), encoding="utf-8") as f:
        return f.read()


class TestLineScopedResolution:
    def test_keep_original_keeps_unique_lines(self):
        orig, conf = _records_conflict()
        key = "2026-01-01 type=expense amount=99"
        resolved = ptos.resolve_edit_conflict(orig, conf, key, None, "records")
        assert resolved is False
        assert os.path.exists(os.path.join(ptos.BASE_DIR, conf))
        orig_text = _read(orig)
        assert "2026-01-01 type=expense amount=10" in orig_text
        assert "amount=99" not in orig_text
        assert "2026-01-08 type=expense amount=7" in _read(conf)

    def test_replace_replaces_not_duplicates(self):
        orig, conf = _records_conflict()
        ptos.replace_conflict_line(
            orig, conf, "2026-01-01 type=expense amount=99",
            "2026-01-01 type=expense amount=10", "records")
        text = open(os.path.join(ptos.BASE_DIR, orig), encoding="utf-8").read()
        assert "amount=99" in text
        assert "amount=10" not in text
        assert text.count("2026-01-01 type=expense amount=99") == 1

    def test_import_selected_finalizes_when_all_resolved(self):
        orig, conf = _records_conflict()
        ptos.resolve_edit_conflict(
            orig, conf, "2026-01-01 type=expense amount=99", None, "records")
        resolved = ptos.import_conflict_lines(
            orig, conf, ["2026-01-08 type=expense amount=7"], "records")
        assert resolved is True
        assert not os.path.exists(os.path.join(ptos.BASE_DIR, conf))
        text = open(os.path.join(ptos.BASE_DIR, orig), encoding="utf-8").read()
        assert "2026-01-08 type=expense amount=7" in text
        assert "amount=10" in text

    def test_import_selected_keeps_file_when_edits_remain(self):
        orig, conf = _records_conflict()
        resolved = ptos.import_conflict_lines(
            orig, conf, ["2026-01-08 type=expense amount=7"], "records")
        assert resolved is False
        assert os.path.exists(os.path.join(ptos.BASE_DIR, conf))
        assert "2026-01-01 type=expense amount=99" in open(
            os.path.join(ptos.BASE_DIR, conf), encoding="utf-8").read()

    def test_import_all_appends_and_never_replaces(self):
        orig, conf = _records_conflict()
        ptos.import_all_conflict(orig, conf, "records")
        assert not os.path.exists(os.path.join(ptos.BASE_DIR, conf))
        text = open(os.path.join(ptos.BASE_DIR, orig), encoding="utf-8").read()
        assert "amount=99" in text
        assert "amount=10" in text  # the original line is never removed
        assert "2026-01-08 type=expense amount=7" in text
        assert text.count("amount=99") == 1

    def test_todo_edit_conflict_line_scoped(self):
        orig, conf = _todo_conflict()
        resolved = ptos.resolve_todo_edit_conflict(
            orig, conf, "Buy milk", "original", "todo")
        assert resolved is False
        assert os.path.exists(os.path.join(ptos.BASE_DIR, conf))
        assert "Buy milk due:2026-01-06" not in open(
            os.path.join(ptos.BASE_DIR, conf), encoding="utf-8").read()
        ptos.import_conflict_lines(orig, conf, ["Email alice"], "todo")
        assert not os.path.exists(os.path.join(ptos.BASE_DIR, conf))
        text = open(os.path.join(ptos.BASE_DIR, orig), encoding="utf-8").read()
        assert "Buy milk due:2026-01-05" in text
        assert "Email alice" in text


class TestConflictApiLineScoped:
    def _client(self):
        from ptos_web import app
        return app.test_client()

    def _post(self, payload):
        return self._client().post("/api/conflict/resolve", json=payload)

    def test_edit_record_keep_original_preserves_unique(self):
        orig, conf = _records_conflict()
        d = self._post({
            "action": "edit_record",
            "conflict_path": conf,
            "original_path": orig,
            "file_type": "records",
            "line": "2026-01-01 type=expense amount=99",
            "choice": "original",
        })
        data = d.get_json()
        assert data["ok"] is True
        assert data["resolved"] is False
        assert os.path.exists(os.path.join(ptos.BASE_DIR, conf))
        text = open(os.path.join(ptos.BASE_DIR, orig), encoding="utf-8").read()
        assert "amount=10" in text and "amount=99" not in text

    def test_replace_record_then_import_finalizes(self):
        orig, conf = _records_conflict()
        d = self._post({
            "action": "replace_record",
            "conflict_path": conf,
            "original_path": orig,
            "file_type": "records",
            "line": "2026-01-01 type=expense amount=99",
            "target": "2026-01-01 type=expense amount=10",
        })
        assert d.get_json()["resolved"] is False
        text = open(os.path.join(ptos.BASE_DIR, orig), encoding="utf-8").read()
        assert text.count("amount=99") == 1 and "amount=10" not in text
        d = self._post({
            "action": "import_records",
            "conflict_path": conf,
            "original_path": orig,
            "file_type": "records",
            "lines": ["2026-01-08 type=expense amount=7"],
        })
        assert d.get_json()["resolved"] is True
        assert not os.path.exists(os.path.join(ptos.BASE_DIR, conf))

    def test_skip_record_removes_without_import(self):
        orig, conf = _records_conflict()
        d = self._post({
            "action": "skip_record",
            "conflict_path": conf,
            "original_path": orig,
            "file_type": "records",
            "line": "2026-01-01 type=expense amount=99",
        })
        assert d.get_json()["resolved"] is False
        text = open(os.path.join(ptos.BASE_DIR, orig), encoding="utf-8").read()
        assert "amount=99" not in text and "amount=10" in text


class TestCliResolveRecordConflict:
    def _conflict(self, orig_lines, conf_lines):
        _write(ptos.RECORDS_DIR, "2026.log", "".join(l + "\n" for l in orig_lines))
        _write(ptos.RECORDS_DIR,
               "2026.sync-conflict-20260911-113533-XAJ7GJU.log",
               "".join(l + "\n" for l in conf_lines))
        return "records/2026.log", "records/2026.sync-conflict-20260911-113533-XAJ7GJU.log"

    def test_replace_is_explicit_and_finalizes(self, monkeypatch):
        import ptos_cli
        orig, conf = self._conflict(
            ["2026-01-01 type=expense id=abc amount=10"],
            ["2026-01-01 type=expense id=abc amount=99"])
        c = {"original_path": orig, "conflict_path": conf, "file_type": "records"}
        orig_full = os.path.join(ptos.BASE_DIR, orig)
        conf_full = os.path.join(ptos.BASE_DIR, conf)
        monkeypatch.setattr("builtins.input", lambda *a: "r")
        imported, skipped = ptos_cli._resolve_record_conflict(c, orig_full, conf_full)
        text = open(orig_full, encoding="utf-8").read()
        assert text.count("amount=99") == 1
        assert "amount=10" not in text
        assert imported == 1 and skipped == 0
        assert not os.path.exists(conf_full)

    def test_plain_conflict_defaults_to_add(self, monkeypatch):
        import ptos_cli
        orig, conf = self._conflict(
            ["2026-01-01 type=expense amount=10"],
            ["2026-01-08 type=expense amount=7"])
        c = {"original_path": orig, "conflict_path": conf, "file_type": "records"}
        orig_full = os.path.join(ptos.BASE_DIR, orig)
        conf_full = os.path.join(ptos.BASE_DIR, conf)
        monkeypatch.setattr("builtins.input", lambda *a: "")
        imported, skipped = ptos_cli._resolve_record_conflict(c, orig_full, conf_full)
        text = open(orig_full, encoding="utf-8").read()
        assert "2026-01-08 type=expense amount=7" in text
        assert "amount=10" in text
        assert imported == 1 and skipped == 0
        assert not os.path.exists(conf_full)

    def test_same_id_add_keeps_both(self, monkeypatch):
        import ptos_cli
        orig, conf = self._conflict(
            ["2026-01-01 type=expense id=abc amount=10"],
            ["2026-01-01 type=expense id=abc amount=99"])
        c = {"original_path": orig, "conflict_path": conf, "file_type": "records"}
        orig_full = os.path.join(ptos.BASE_DIR, orig)
        conf_full = os.path.join(ptos.BASE_DIR, conf)
        monkeypatch.setattr("builtins.input", lambda *a: "a")
        imported, skipped = ptos_cli._resolve_record_conflict(c, orig_full, conf_full)
        text = open(orig_full, encoding="utf-8").read()
        assert "amount=10" in text and "amount=99" in text
        assert imported == 1
        assert not os.path.exists(conf_full)


class TestNoSyncVendorTooling:
    def test_cli_has_no_sync_flags(self):
        import ptos_cli
        parser = ptos_cli.build_parser({})
        opts = [o for a in parser._actions for o in a.option_strings]
        assert not [o for o in opts if o.startswith("--sync")]

    def test_web_has_no_sync_status_route(self):
        from ptos_web import app
        rules = [r.rule for r in app.url_map.iter_rules()]
        assert not [r for r in rules if "/api/sync" in r]

    def test_settings_page_has_no_sync_card(self):
        from ptos_web import app
        client = app.test_client()
        html = client.get("/settings").get_data(as_text=True).lower()
        assert "sec-sync" not in html
