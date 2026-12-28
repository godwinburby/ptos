import os
import zipfile
import json
import tomllib
from pathlib import Path
import pytest
import ptos
import ptos_web


class TestBackupData:
    def _setup(self, tmp_path):
        base = tmp_path / "ptos"
        config_dir = base / "config"
        records_dir = base / "records"
        backup_dir = base / "backups"
        config_dir.mkdir(parents=True)
        records_dir.mkdir(parents=True)
        backup_dir.mkdir(parents=True)
        (config_dir / "schema.toml").write_text(
            '[types]\nallowed = ["expense"]\n', encoding="utf-8"
        )
        (config_dir / "queries.toml").write_text(
            '[test]\nwhere = "type=expense"\n', encoding="utf-8"
        )
        (records_dir / "2026.log").write_text(
            "2026-01-15 type=expense domain=work amount=50\n", encoding="utf-8"
        )
        return base, config_dir, records_dir, backup_dir

    def test_creates_full_backup_zip(self, tmp_path, monkeypatch):
        base, config_dir, records_dir, backup_dir = self._setup(tmp_path)
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "CONFIG_DIR", str(config_dir))
        monkeypatch.setattr(ptos, "RECORDS_DIR", str(records_dir))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        monkeypatch.setattr(ptos, "get_backup_folders", lambda: ["config", "records"])
        monkeypatch.setattr(ptos, "_cleanup_old_backups", lambda: None)

        result = ptos.backup_data()
        assert result.startswith(str(backup_dir))
        assert result.endswith(".zip")
        assert os.path.exists(result)

        with zipfile.ZipFile(result, "r") as zf:
            names = zf.namelist()
            manifest = json.loads(zf.read(ptos.BACKUP_MANIFEST))
        assert "config/schema.toml" in names
        assert "config/queries.toml" in names
        assert "records/2026.log" in names
        assert manifest["backup_type"] == "full"
        assert manifest["format_version"] == ptos.BACKUP_FORMAT_VERSION
        assert manifest["file_count"] == 3

    def test_backup_skips_bak_and_tmp(self, tmp_path, monkeypatch):
        base, config_dir, records_dir, backup_dir = self._setup(tmp_path)
        (records_dir / "2026.bak").write_text("backup")
        (records_dir / ".temp.tmp").write_text("temp")
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "CONFIG_DIR", str(config_dir))
        monkeypatch.setattr(ptos, "RECORDS_DIR", str(records_dir))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        monkeypatch.setattr(ptos, "get_backup_folders", lambda: ["config", "records"])
        monkeypatch.setattr(ptos, "_cleanup_old_backups", lambda: None)

        result = ptos.backup_data()
        with zipfile.ZipFile(result, "r") as zf:
            names = zf.namelist()
        assert "records/2026.bak" not in names
        assert "records/.temp.tmp" not in names

    def test_raises_when_config_missing(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        backup_dir = base / "backups"
        backup_dir.mkdir(parents=True)
        monkeypatch.setattr(ptos, "CONFIG_DIR", str(base / "config"))
        monkeypatch.setattr(ptos, "RECORDS_DIR", str(base / "records"))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        monkeypatch.setattr(ptos, "get_backup_folders", lambda: ["config"])

        import pytest
        with pytest.raises(Exception, match="config/ folder missing"):
            ptos.backup_data()


class TestBackupConfig:
    def test_starter_backup_folders_omit_scripts(self):
        starter = os.path.join(ptos.STARTER_DIR, "starter_config.toml")
        with open(starter, "rb") as fh:
            folders = ptos.tomllib.load(fh)["backup"]["folders"]
        assert "scripts" not in folders

    def test_creates_config_backup_zip(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        config_dir = base / "config"
        backup_dir = base / "backups"
        config_dir.mkdir(parents=True)
        backup_dir.mkdir(parents=True)
        (config_dir / "schema.toml").write_text("data", encoding="utf-8")
        (config_dir / "queries.toml").write_text("data", encoding="utf-8")
        # Non-toml files should be excluded
        (config_dir / "notes.txt").write_text("ignored", encoding="utf-8")
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        monkeypatch.setattr(ptos, "_cleanup_old_backups", lambda: None)

        result = ptos.backup_config()
        assert result.startswith(str(backup_dir))
        assert result.endswith(".zip")
        assert os.path.exists(result)

        with zipfile.ZipFile(result, "r") as zf:
            names = zf.namelist()
            manifest = json.loads(zf.read(ptos.BACKUP_MANIFEST))
        assert "config/schema.toml" in names
        assert "config/queries.toml" in names
        assert "config/notes.txt" not in names
        assert manifest["backup_type"] == "config"
        assert "config/" in manifest["included_paths"]


class TestBackupIfNeeded:
    def test_creates_when_needed(self, monkeypatch):
        monkeypatch.setattr(ptos, "should_backup", lambda: True)
        monkeypatch.setattr(ptos, "backup_data", lambda force=False: "/fake/backup.zip")
        created, path = ptos.backup_if_needed()
        assert created is True
        assert path == "/fake/backup.zip"

    def test_skips_when_no_changes(self, monkeypatch):
        monkeypatch.setattr(ptos, "should_backup", lambda: False)
        created, path = ptos.backup_if_needed()
        assert created is False
        assert path is None

    def test_handles_exception_gracefully(self, monkeypatch):
        monkeypatch.setattr(ptos, "should_backup", lambda: True)
        monkeypatch.setattr(ptos, "backup_data", lambda force=False: (_ for _ in ()).throw(Exception("boom")))
        created, path = ptos.backup_if_needed()
        assert created is False
        assert path is None


class TestMigrateBackupDir:
    def test_moves_old_backups_to_sibling(self, tmp_path, monkeypatch):
        old_base = tmp_path / "ptos-data"
        old_backups = old_base / "backups"
        old_backups.mkdir(parents=True)
        (old_backups / "backup.zip").write_text("data")
        new_backup_dir = tmp_path / "ptos-backups"
        monkeypatch.setattr(ptos, "BASE_DIR", str(old_base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(new_backup_dir))
        ptos.migrate_backup_dir()
        assert (new_backup_dir / "backup.zip").exists()
        assert not old_backups.exists()

    def test_noop_when_no_old_backups(self, tmp_path, monkeypatch):
        old_base = tmp_path / "ptos-data"
        old_base.mkdir(parents=True)
        new_backup_dir = tmp_path / "ptos-backups"
        monkeypatch.setattr(ptos, "BASE_DIR", str(old_base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(new_backup_dir))
        ptos.migrate_backup_dir()
        assert not new_backup_dir.exists()

    def test_noop_when_sibling_already_exists(self, tmp_path, monkeypatch):
        old_base = tmp_path / "ptos-data"
        old_backups = old_base / "backups"
        old_backups.mkdir(parents=True)
        (old_backups / "old.zip").write_text("old")
        new_backup_dir = tmp_path / "ptos-backups"
        new_backup_dir.mkdir(parents=True)
        (new_backup_dir / "existing.zip").write_text("existing")
        monkeypatch.setattr(ptos, "BASE_DIR", str(old_base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(new_backup_dir))
        ptos.migrate_backup_dir()
        assert (new_backup_dir / "existing.zip").exists()
        assert (old_backups / "old.zip").exists()

    def test_respects_env_override(self, tmp_path, monkeypatch):
        old_base = tmp_path / "ptos-data"
        old_backups = old_base / "backups"
        old_backups.mkdir(parents=True)
        custom_dir = tmp_path / "my-backups"
        monkeypatch.setattr(ptos, "BASE_DIR", str(old_base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(custom_dir))
        ptos.migrate_backup_dir()
        assert (custom_dir / "backups").exists() or custom_dir.exists()


class TestDeleteBackup:
    def test_deletes_full_backup(self, tmp_path, monkeypatch):
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        f = backup_dir / "ptos-backup-full-20260101_000000.zip"
        f.write_text("data")
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        assert ptos.delete_backup(f.name) is True
        assert not f.exists()

    def test_deletes_config_backup(self, tmp_path, monkeypatch):
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        f = backup_dir / "ptos-backup-config-20260101_000000.zip"
        f.write_text("data")
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        assert ptos.delete_backup(f.name) is True
        assert not f.exists()

    def test_missing_backup_raises(self, tmp_path, monkeypatch):
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        with pytest.raises(FileNotFoundError):
            ptos.delete_backup("none.zip")

    def test_invalid_name_raises(self, tmp_path, monkeypatch):
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        f = backup_dir / "random.zip"
        f.write_text("data")
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        with pytest.raises(ValueError):
            ptos.delete_backup("random.zip")


class TestZipSlipProtection:
    def _make_zip(self, tmp_path, entries):
        zip_path = tmp_path / "evil.zip"
        with zipfile.ZipFile(str(zip_path), "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name, content in entries:
                zf.writestr(name, content)
            paths = sorted(zf.namelist())
            file_count = sum(not name.endswith("/") for name in paths)
            backup_type = "config" if all(
                name.startswith("config/") for name in paths
            ) else "full"
            zf.writestr(ptos.BACKUP_MANIFEST, json.dumps({
                "format": ptos.BACKUP_FORMAT,
                "format_version": ptos.BACKUP_FORMAT_VERSION,
                "backup_type": backup_type,
                "created_at": "2026-12-15T00:00:00+00:00",
                "ptos_version": "test",
                "included_paths": paths,
                "file_count": file_count,
            }))
        return str(zip_path)

    def test_traversal_in_full_restore_rejected(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "config" / "schema.toml").write_text('value = "original"\n')
        (base / "records").mkdir(parents=True)
        backup_dir = base / "backups"
        backup_dir.mkdir()

        evil_zip = self._make_zip(tmp_path, [
            ("config/schema.toml", "ok"),
            ("../../evil.py", "import os; os.system('echo pwned')"),
        ])

        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))

        with pytest.raises(Exception, match="backup path"):
            ptos.restore_data(evil_zip)

    def test_absolute_path_in_full_restore_rejected(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "config" / "schema.toml").write_text('value = "original"\n')
        (base / "records").mkdir(parents=True)
        backup_dir = base / "backups"
        backup_dir.mkdir()

        evil_zip = self._make_zip(tmp_path, [
            ("/etc/evil.txt", "pwned"),
        ])

        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))

        with pytest.raises(Exception, match="backup path"):
            ptos.restore_data(evil_zip)

    def test_traversal_in_config_restore_rejected(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "config" / "schema.toml").write_text('value = "original"\n')
        backup_dir = base / "backups"
        backup_dir.mkdir()

        evil_zip = self._make_zip(tmp_path, [
            ("config/schema.toml", "ok"),
            ("../../evil.py", "import os"),
        ])

        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))

        with pytest.raises(Exception, match="backup path"):
            ptos.restore_config(evil_zip)

    def test_valid_backup_restores_fine(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "config" / "schema.toml").write_text('[original]\nvalue = true\n')
        (base / "records").mkdir(parents=True)
        (base / "records" / "2026.log").write_text("orig line\n")
        backup_dir = base / "backups"
        backup_dir.mkdir()
        (base / "notes").mkdir()
        (base / "notes" / "keep.md").write_text("outside archive")

        good_zip = self._make_zip(tmp_path, [
            ("config/schema.toml", '[restored]\nvalue = true\n'),
            ("records/2026.log", "new line\n"),
        ])

        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        monkeypatch.setattr(ptos, "_invalidate_all", lambda: None)

        ptos.restore_data(good_zip)
        assert (base / "config" / "schema.toml").read_text() == '[restored]\nvalue = true\n'
        assert (base / "records" / "2026.log").read_text() == "new line\n"
        assert (base / "notes" / "keep.md").read_text() == "outside archive"

    def test_restore_rejects_archive_without_manifest(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "records").mkdir()
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = tmp_path / "legacy.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("config/schema.toml", '[types]\n')
            zf.writestr("records/2026.log", "record\n")
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        with pytest.raises(ptos.PTOSError, match="manifest"):
            ptos.restore_data(str(zip_path))
        assert (base / "records" / "2026.log").exists() is False

    def test_restore_rejects_malformed_manifest_before_live_changes(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "config" / "schema.toml").write_text('[old]\nvalue = true\n')
        (base / "records").mkdir()
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = tmp_path / "bad-manifest.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("config/", "")
            zf.writestr("config/schema.toml", '[new]\nvalue = true\n')
            zf.writestr("records/", "")
            zf.writestr("ptos-manifest.json", "{")
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        with pytest.raises(ptos.PTOSError, match="manifest"):
            ptos.restore_data(str(zip_path))
        assert (base / "config" / "schema.toml").read_text() == '[old]\nvalue = true\n'

    def test_config_restore_rejects_invalid_toml(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        config = base / "config"
        config.mkdir(parents=True)
        (config / "schema.toml").write_text('[old]\nvalue = true\n')
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [("config/schema.toml", "[invalid\n")])
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        with pytest.raises(ptos.PTOSError, match="Invalid TOML"):
            ptos.restore_config(zip_path)
        assert (config / "schema.toml").read_text() == '[old]\nvalue = true\n'

    def test_config_restore_replaces_config_only_and_keeps_other_data(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        config = base / "config"
        config.mkdir(parents=True)
        (config / "schema.toml").write_text('[old]\nvalue = true\n')
        (config / "presets.toml").write_text('[old]\nvalue = 1\n')
        records = base / "records"
        records.mkdir()
        (records / "2026.log").write_text("keep record\n")
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[new]\nvalue = true\n'),
        ])
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        ptos.restore_config(zip_path)
        assert (config / "schema.toml").read_text() == '[new]\nvalue = true\n'
        assert not (config / "presets.toml").exists()
        assert (records / "2026.log").read_text() == "keep record\n"
        assert list(backup_dir.glob("ptos-backup-config-recovery-*.zip"))

    def test_restore_rejects_unsupported_manifest_version(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "records").mkdir()
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[x]\nvalue = true\n'),
            ("records/2026.log", "line\n"),
        ])
        with zipfile.ZipFile(zip_path, "r") as zf:
            entries = [(info.filename, zf.read(info.filename))
                       for info in zf.infolist() if info.filename != ptos.BACKUP_MANIFEST]
            manifest = json.loads(zf.read(ptos.BACKUP_MANIFEST))
        manifest["format_version"] = ptos.BACKUP_FORMAT_VERSION + 1
        with zipfile.ZipFile(zip_path, "w") as zf:
            for name, data in entries:
                zf.writestr(name, data)
            zf.writestr(ptos.BACKUP_MANIFEST, json.dumps(manifest))
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        with pytest.raises(ptos.PTOSError, match="version"):
            ptos.restore_data(zip_path)

    def test_uploaded_restore_preview_requires_and_reports_manifest(self, tmp_path):
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[x]\nvalue = true\n'),
            ("records/2026.log", "line\n"),
        ])
        with open(zip_path, "rb") as fh:
            response = ptos_web.app.test_client().post(
                "/backup/restore/preview-upload",
                data={"file": (fh, "workspace.zip")},
                content_type="multipart/form-data",
            )
        data = response.get_json()
        assert response.status_code == 200 and data["ok"]
        assert data["preview"]["type"] == "full"
        assert data["preview"]["format_version"] == ptos.BACKUP_FORMAT_VERSION
        assert set(data["preview"]["included_folders"]) == {"config", "records"}

    def test_uploaded_restore_preview_rejects_archive_without_manifest(self, tmp_path):
        zip_path = tmp_path / "legacy.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("config/schema.toml", '[x]\nvalue = true\n')
            zf.writestr("records/2026.log", "line\n")
        with open(zip_path, "rb") as fh:
            response = ptos_web.app.test_client().post(
                "/backup/restore/preview-upload",
                data={"file": (fh, "workspace.zip")},
                content_type="multipart/form-data",
            )
        assert response.status_code == 400
        assert "manifest" in response.get_json()["error"].lower()

    def test_uploaded_config_preview_reports_config_scope(self, tmp_path):
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[x]\nvalue = true\n'),
        ])
        with open(zip_path, "rb") as fh:
            response = ptos_web.app.test_client().post(
                "/backup/restore/preview-upload",
                data={"file": (fh, "config.zip"), "type": "config"},
                content_type="multipart/form-data",
            )
        data = response.get_json()
        assert response.status_code == 200 and data["ok"]
        assert data["preview"]["type"] == "config"
        assert data["preview"]["included_folders"] == ["config"]

    def test_full_restore_rolls_back_replacement_failure(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        config = base / "config"
        records = base / "records"
        config.mkdir(parents=True)
        records.mkdir()
        (config / "schema.toml").write_text('[old]\nvalue = true\n')
        (records / "2026.log").write_text("old record\n")
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[new]\nvalue = true\n'),
            ("records/2026.log", "new record\n"),
        ])
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        real_rename = ptos.rename_with_retry
        failed = {"done": False}

        def fail_once(source, destination):
            source_parts = os.path.normpath(str(source)).split(os.sep)
            destination_name = os.path.basename(os.path.normpath(str(destination)))
            if (not failed["done"] and source_parts[-2:] == ["new", "records"]
                    and destination_name == "records"):
                failed["done"] = True
                raise OSError("simulated replacement failure")
            return real_rename(source, destination)

        monkeypatch.setattr(ptos, "rename_with_retry", fail_once)
        with pytest.raises(ptos.PTOSError, match="simulated replacement failure"):
            ptos.restore_data(zip_path)
        assert (config / "schema.toml").read_text() == '[old]\nvalue = true\n'
        assert (records / "2026.log").read_text() == "old record\n"
        assert list(backup_dir.glob("ptos-backup-full-recovery-*.zip"))

    def test_recovery_is_idempotent_after_interrupted_replacement(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        config = base / "config"
        config.mkdir(parents=True)
        backup_dir = base / "backups"
        backup_dir.mkdir()
        transaction_id = "a" * 32
        transaction = base / f".ptos-restore-txn-{transaction_id}"
        snapshot = transaction / "original" / "config"
        snapshot.mkdir(parents=True)
        (snapshot / "schema.toml").write_text('[old]\nvalue = true\n')
        (config / "schema.toml").write_text('[new]\nvalue = true\n')
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        ptos._write_restore_marker(transaction_id, ["config"], {"config": True})
        assert ptos.recover_pending_restore() is True
        assert ptos.recover_pending_restore() is False
        assert (config / "schema.toml").read_text() == '[old]\nvalue = true\n'

    def test_full_archive_restores_into_an_independent_workspace(self, tmp_path, monkeypatch):
        source = tmp_path / "source"
        source_config = source / "config"
        source_records = source / "records"
        source_config.mkdir(parents=True)
        source_records.mkdir()
        (source_config / "schema.toml").write_text('[source]\nvalue = true\n')
        (source_records / "2026.log").write_text("source record\n")
        source_backups = tmp_path / "source-backups"
        source_backups.mkdir()
        monkeypatch.setattr(ptos, "BASE_DIR", str(source))
        monkeypatch.setattr(ptos, "CONFIG_DIR", str(source_config))
        monkeypatch.setattr(ptos, "RECORDS_DIR", str(source_records))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(source_backups))
        monkeypatch.setattr(ptos, "get_backup_folders", lambda: ["config", "records"])
        monkeypatch.setattr(ptos, "_cleanup_old_backups", lambda: None)
        archive = ptos.backup_data()

        target = tmp_path / "target"
        target_config = target / "config"
        target_records = target / "records"
        target_config.mkdir(parents=True)
        target_records.mkdir()
        (target_config / "schema.toml").write_text('[target]\nvalue = true\n')
        target_backups = tmp_path / "target-backups"
        target_backups.mkdir()
        monkeypatch.setattr(ptos, "BASE_DIR", str(target))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(target_backups))
        monkeypatch.setattr(ptos, "_invalidate_all", lambda: None)
        ptos.restore_data(archive)
        assert (target_config / "schema.toml").read_text() == '[source]\nvalue = true\n'
        assert (target_records / "2026.log").read_text() == "source record\n"


    def test_existing_workspace_root_file_is_rejected_without_displacement(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        base.mkdir()
        config_file = base / "config"
        config_file.write_text("do not replace", encoding="utf-8")
        records = base / "records"
        records.mkdir()
        (records / "2026.log").write_text("keep record", encoding="utf-8")
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[new]\nvalue = true\n'),
            ("records/2026.log", "new record\n"),
        ])
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))

        with pytest.raises(ptos.PTOSError, match="not a directory"):
            ptos.restore_data(zip_path)

        assert config_file.is_file()
        assert config_file.read_text(encoding="utf-8") == "do not replace"
        assert (records / "2026.log").read_text(encoding="utf-8") == "keep record"
        assert not list(base.glob(".ptos-restore-txn-*"))

    def test_duplicate_case_insensitive_archive_paths_are_rejected(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        (base / "records").mkdir()
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[x]\nvalue = true\n'),
            ("config/SCHEMA.toml", '[y]\nvalue = true\n'),
            ("records/2026.log", "line\n"),
        ])
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))

        with pytest.raises(ptos.PTOSError, match="Duplicate or conflicting"):
            ptos.restore_data(zip_path)

    def test_archive_entry_limit_is_enforced(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", '[x]\nvalue = true\n'),
            ("config/queries.toml", '[y]\nvalue = true\n'),
        ])
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        monkeypatch.setattr(ptos, "BACKUP_MAX_ENTRIES", 2)

        with pytest.raises(ptos.PTOSError, match="too many entries"):
            ptos.restore_config(zip_path)

    def test_archive_compression_ratio_limit_is_enforced(self, tmp_path, monkeypatch):
        base = tmp_path / "ptos"
        (base / "config").mkdir(parents=True)
        backup_dir = base / "backups"
        backup_dir.mkdir()
        zip_path = self._make_zip(tmp_path, [
            ("config/schema.toml", 'value = "' + ("x" * 10000) + '"\n'),
        ])
        monkeypatch.setattr(ptos, "BASE_DIR", str(base))
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))
        monkeypatch.setattr(ptos, "BACKUP_MAX_RATIO", 2)

        with pytest.raises(ptos.PTOSError, match="compression ratio"):
            ptos.restore_config(zip_path)

    def test_history_restore_preview_rejects_invalid_archive(self, tmp_path, monkeypatch):
        backup_dir = tmp_path / "backups"
        backup_dir.mkdir()
        filename = "ptos-backup-full-20261226_120000.zip"
        (backup_dir / filename).write_bytes(b"not a zip archive")
        monkeypatch.setattr(ptos, "BACKUP_DIR", str(backup_dir))

        response = ptos_web.app.test_client().get(
            "/backup/restore/preview/" + filename
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data["ok"] is False
        assert "invalid backup zip" in data["error"].lower()


class TestStartupBackupThread:
    def test_thread_targets_startup_backup_as_daemon(self, monkeypatch):
        started = []

        class FakeThread:
            def __init__(self, *a, **kw):
                self.target = kw.get("target")
                self.daemon = kw.get("daemon")
                self.name = kw.get("name")

            def start(self):
                started.append(self)

        monkeypatch.setattr(ptos_web.threading, "Thread", FakeThread)
        result = ptos_web._start_startup_backup_thread()
        assert result is not None
        assert len(started) == 1
        assert started[0].target == ptos_web._startup_backup
        assert started[0].daemon is True
        assert started[0].name == "ptos-startup-backup"

    def test_created_message(self, monkeypatch, capsys):
        monkeypatch.setattr(ptos_web.svc, "get_backup_config",
                            lambda: {"auto_backup_on_startup": True})
        monkeypatch.setattr(ptos_web.svc, "backup_if_needed",
                            lambda: (True, os.path.join("backups", "ptos-x.zip")))
        ptos_web._startup_backup()
        assert "Startup backup created: ptos-x.zip" in capsys.readouterr().out

    def test_skipped_message(self, monkeypatch, capsys):
        monkeypatch.setattr(ptos_web.svc, "get_backup_config",
                            lambda: {"auto_backup_on_startup": True})
        monkeypatch.setattr(ptos_web.svc, "backup_if_needed", lambda: (False, None))
        ptos_web._startup_backup()
        assert "Startup backup skipped: no changes detected" in capsys.readouterr().out

    def test_disabled_message(self, monkeypatch, capsys):
        monkeypatch.setattr(ptos_web.svc, "get_backup_config",
                            lambda: {"auto_backup_on_startup": False})
        ptos_web._startup_backup()
        assert "Startup backup disabled in config" in capsys.readouterr().out

    def test_backup_error_is_contained(self, monkeypatch, capsys):
        def boom():
            raise RuntimeError("disk full")

        monkeypatch.setattr(ptos_web.svc, "get_backup_config",
                            lambda: {"auto_backup_on_startup": True})
        monkeypatch.setattr(ptos_web.svc, "backup_if_needed", boom)
        ptos_web._startup_backup()
        assert "Startup backup skipped: disk full" in capsys.readouterr().out


class TestBackupTemplatePreviewHandlers:
    def test_backup_template_defines_preview_handlers(self):
        p = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        html = open(os.path.join(p, "web_templates", "backup.html"), encoding="utf-8").read()
        # Regression: restore/upload preview and history buttons call these handlers.
        assert "function showPreviewModal(" in html
        assert "function showRestorePreview(" in html
        assert "function showBackupPreview(" in html
        assert "function exportConfig(" in html
        assert "/backup/restore/preview/" in html
        assert "/backup/preview" in html
        assert "renderRestorePreview(preview, backupName)" in html


class TestSchemaBundleImport:
    def _sample_schema(self):
        return """
[types]
allowed = ["expense", "custom"]

[fields.amount]
type = "int"
dimension = false
aggregatable = true

[type.expense]
required = ["amount"]

[type.expense.fields.amount]

[type.custom]
required = ["name"]

[type.custom.fields.name]
type = "string"
"""

    def _save_bundle(self, tmp_path, zip_bytes):
        path = tmp_path / "share.zip"
        path.write_bytes(zip_bytes)
        return str(path)

    def test_share_bundle_zip_carries_valid_manifest(self, tmp_path):
        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        open(ptos.QUERIES_PATH, "w", encoding="utf-8").write(
            '[expenses]\nwhere = "type=expense"\n'
        )
        open(ptos.PRESETS_PATH, "w", encoding="utf-8").write(
            '[presets.coffee]\ntype = "expense"\namount = 100\n'
        )
        open(ptos.CONFIG_PATH, "w", encoding="utf-8").write('[user]\nname = "Test"\n')
        ptos._invalidate_all()

        zip_bytes, filename = ptos.build_schema_bundle_zip(["expense", "custom"])
        assert filename.startswith("ptos-schema-share-")
        path = self._save_bundle(tmp_path, zip_bytes)
        with zipfile.ZipFile(path) as zf:
            assert ptos.BACKUP_MANIFEST in zf.namelist()
            manifest = json.loads(zf.read(ptos.BACKUP_MANIFEST).decode("utf-8"))
        assert manifest["format"] == ptos.BACKUP_FORMAT
        assert manifest["format_version"] == ptos.BACKUP_FORMAT_VERSION
        assert manifest["backup_type"] == "schema-bundle"
        assert manifest["included_paths"] == sorted(
            p for p in zipfile.ZipFile(path).namelist() if p != ptos.BACKUP_MANIFEST
        )
        assert manifest["file_count"] == 4
        assert ptos._validate_backup_archive(path, "schema-bundle")["backup_type"] == "schema-bundle"

    @pytest.mark.parametrize("expected_type", ["full", "config"])
    def test_import_config_rejects_schema_bundle_with_guidance(self, tmp_path, expected_type):
        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        ptos._invalidate_all()
        zip_bytes, _ = ptos.build_schema_bundle_zip(["expense"])
        path = self._save_bundle(tmp_path, zip_bytes)
        with pytest.raises(ptos.PTOSError, match="Import Bundle"):
            ptos._validate_backup_archive(path, expected_type)

    def test_restore_preview_routes_point_to_import_bundle(self, tmp_path):
        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        ptos._invalidate_all()
        zip_bytes, _ = ptos.build_schema_bundle_zip(["expense"])
        path = self._save_bundle(tmp_path, zip_bytes)
        with open(path, "rb") as fh:
            response = ptos_web.app.test_client().post(
                "/backup/restore/preview-upload",
                data={"file": (fh, "share.zip"), "type": "config"},
                content_type="multipart/form-data",
            )
        assert response.status_code == 400
        assert "Import Bundle" in response.get_json()["error"]

    def test_preview_summarizes_bundle_contents(self, tmp_path):
        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        open(ptos.QUERIES_PATH, "w", encoding="utf-8").write(
            '[expenses]\nwhere = "type=expense"\n'
        )
        open(ptos.PRESETS_PATH, "w", encoding="utf-8").write(
            '[presets.coffee]\ntype = "expense"\namount = 100\n'
        )
        open(ptos.CONFIG_PATH, "w", encoding="utf-8").write('[user]\nname = "Test"\n')
        ptos._invalidate_all()
        zip_bytes, _ = ptos.build_schema_bundle_zip(["expense"])
        path = self._save_bundle(tmp_path, zip_bytes)

        preview = ptos.get_schema_bundle_preview(path)
        assert preview["type"] == "bundle"
        assert preview["file_count"] == 4
        assert preview["types"] == ["expense"]
        assert preview["query_count"] == 1
        assert preview["preset_count"] == 1
        assert "config/schema.toml" in preview["files"]

    def test_apply_merges_without_replacing_existing_config(self, tmp_path):
        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        open(ptos.QUERIES_PATH, "w", encoding="utf-8").write(
            '[local]\nwhere = "type=custom"\n[expenses]\nwhere = "type=expense"\ntime = "ty"\n'
        )
        open(ptos.PRESETS_PATH, "w", encoding="utf-8").write(
            '[presets.local]\ntype = "custom"\n[presets.coffee]\ntype = "expense"\n'
        )
        open(ptos.CONFIG_PATH, "w", encoding="utf-8").write(
            '[user]\nname = "Local"\n[auth]\npassword = "local-hash"\n'
            '[server]\nport = 5099\n'
        )
        ptos._invalidate_all()
        zip_bytes, _ = ptos.build_schema_bundle_zip(["expense"])
        path = self._save_bundle(tmp_path, zip_bytes)

        result = ptos.apply_schema_bundle(path)
        assert result["ok"] is True
        assert result["applied"] == ["config", "presets", "queries", "schema"]
        assert list(Path(ptos.BACKUP_DIR).glob("ptos-backup-config-*.zip"))

        schema = tomllib.loads(open(ptos.SCHEMA_PATH, encoding="utf-8").read())
        assert set(schema["types"]["allowed"]) == {"expense", "custom"}
        queries = tomllib.loads(open(ptos.QUERIES_PATH, encoding="utf-8").read())
        assert queries["local"]["where"] == "type=custom"
        assert queries["expenses"]["time"] == "ty"
        presets = tomllib.loads(open(ptos.PRESETS_PATH, encoding="utf-8").read())
        assert "local" in presets and "coffee" in presets
        config = tomllib.loads(open(ptos.CONFIG_PATH, encoding="utf-8").read())
        assert config["auth"]["password"] == "local-hash"
        assert config["server"]["port"] == 5099

    def test_apply_rejects_unsafe_and_invalid_bundles(self, tmp_path):
        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        ptos._invalidate_all()
        before = open(ptos.SCHEMA_PATH, encoding="utf-8").read()

        evil = tmp_path / "evil.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("config/../escape.toml", "x = 1\n")
        with pytest.raises(ptos.PTOSError, match="Invalid bundle path"):
            ptos.apply_schema_bundle(str(evil))
        assert open(ptos.SCHEMA_PATH, encoding="utf-8").read() == before

        bad_toml = tmp_path / "bad.zip"
        with zipfile.ZipFile(bad_toml, "w") as zf:
            zf.writestr("config/schema.toml", "not = [valid\n")
            ptos._write_backup_manifest(zf, "schema-bundle")
        with pytest.raises(ptos.PTOSError, match="Invalid TOML"):
            ptos.get_schema_bundle_preview(str(bad_toml))

    def test_unmanifested_bundle_is_rejected(self, tmp_path):
        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        ptos._invalidate_all()
        legacy = tmp_path / "legacy-share.zip"
        with zipfile.ZipFile(legacy, "w") as zf:
            zf.writestr("config/queries.toml", '[from_legacy]\nwhere = "type=expense"\n')
        with pytest.raises(ptos.PTOSError, match="Bundle manifest is missing"):
            ptos.get_schema_bundle_preview(str(legacy))
        with pytest.raises(ptos.PTOSError, match="Bundle manifest is missing"):
            ptos.apply_schema_bundle(str(legacy))

    def test_web_preview_and_import_routes(self, tmp_path):
        import io

        open(ptos.SCHEMA_PATH, "w", encoding="utf-8").write(self._sample_schema())
        open(ptos.QUERIES_PATH, "w", encoding="utf-8").write(
            '[local]\nwhere = "type=custom"\n[expenses]\nwhere = "type=expense"\n'
        )
        ptos._invalidate_all()
        zip_bytes, _ = ptos.build_schema_bundle_zip(["expense"])
        client = ptos_web.app.test_client()

        with io.BytesIO(zip_bytes) as fh:
            resp = client.post(
                "/backup/schema-bundle/preview-upload",
                data={"file": (fh, "share.zip")},
                content_type="multipart/form-data",
            )
        assert resp.status_code == 200 and resp.get_json()["ok"]
        assert resp.get_json()["preview"]["types"] == ["expense"]

        with io.BytesIO(zip_bytes) as fh:
            resp = client.post(
                "/backup/schema-bundle/import",
                data={"file": (fh, "share.zip")},
                content_type="multipart/form-data",
            )
        assert resp.status_code == 200 and resp.get_json()["ok"], resp.get_json()
        queries = tomllib.loads(open(ptos.QUERIES_PATH, encoding="utf-8").read())
        assert "local" in queries and "expenses" in queries

        bad = io.BytesIO(b"not a zip")
        resp = client.post(
            "/backup/schema-bundle/preview-upload",
            data={"file": (bad, "broken.zip")},
            content_type="multipart/form-data",
        )
        assert resp.status_code == 400 and not resp.get_json()["ok"]

    def test_backup_template_has_separate_import_bundle_workflow(self):
        p = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        html = open(os.path.join(p, "web_templates", "backup.html"), encoding="utf-8").read()
        assert "Import Bundle" in html
        assert "bundle-import-input" in html
        assert "function handleBundleImport(" in html
        assert "function importUploadedBundle(" in html
        assert "function renderBundlePreview(" in html
        assert "/backup/schema-bundle/preview-upload" in html
        assert "/backup/schema-bundle/import" in html
        assert "renderRestorePreview(preview, backupName)" in html
