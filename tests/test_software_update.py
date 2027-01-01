import base64
import json
from urllib.error import URLError

import pytest

from desktop.services import software_update as sw


BASE, HEAD, NEXT = ("a"*40, "b"*40, "c"*40)
MODULE = "desktop/app/main_window.py"
SOURCE = b"VERSION = 2\n"


@pytest.fixture
def project(tmp_path):
    sha = sw.blob_id(SOURCE)
    build = dict(commit=BASE, branch="training/component-closeups", files={MODULE: "0"*40})
    run = dict(workflow_id=sw.QUALITY_ID, path=".github/workflows/quality-checks.yml",
               head_repository=dict(id=sw.REPO_ID), head_sha=HEAD, head_branch=build["branch"],
               event="pull_request", status="completed", conclusion="success")
    row = dict(path=MODULE, type="blob", mode="100644", sha=sha, size=len(SOURCE))
    responses = {
        "git/ref/heads/" + build["branch"]: dict(object=dict(sha=HEAD)),
        f"compare/{BASE}...{HEAD}?per_page=1": dict(status="ahead", merge_base_commit=dict(sha=BASE)),
        f"git/trees/{HEAD}?recursive=1": dict(truncated=False, tree=[row]),
        f"actions/runs?branch=training%2Fcomponent-closeups&head_sha={HEAD}&per_page=30":
            dict(workflow_runs=[run]),
        "git/blobs/" + sha: dict(encoding="base64", sha=sha, content=base64.b64encode(SOURCE).decode()),
    }
    return sw.Updater(build, tmp_path, responses.__getitem__), responses, run, row


def test_installer_loader_overrides_an_existing_module_offline():
    sw.verify_loader()


def test_current_or_documentation_only(project):
    updater, replies, run, row = project
    row["sha"] = updater.files[MODULE]
    run["conclusion"] = "failure"
    assert updater.check() is None
    replies["git/ref/heads/" + updater.channel]["object"]["sha"] = BASE
    assert updater.check() is None
    assert not updater.state.exists()


@pytest.mark.parametrize("change", [
    {"conclusion": "failure"}, {"status": "queued"}, {"head_repository": {"id": 42}},
    {"head_sha": BASE}, {"head_branch": "main"}, {"workflow_id": 42}, {"event": "pull_request_target"},
])
def test_requires_latest_passing_checks_from_this_repo(project, change):
    updater, _, run, _ = project
    run.update(change)
    with pytest.raises(sw.UpdateError, match="passed"):
        updater.check()
    assert not updater.state.exists()


@pytest.mark.parametrize("path", ["desktop/services/ai_worker.py", "desktop/services/software_update.py",
                                  "desktop/app/__main__.py", "models/test.pt", "requirements.txt",
                                  "desktop/app/../example.py", "desktop/resources/icons/new.svg"])
def test_rejects_non_patch_files(project, path):
    updater, replies, _, row = project
    replies[f"git/trees/{HEAD}?recursive=1"]["tree"].append(dict(row, path=path))
    with pytest.raises(sw.UpdateError, match="installer"):
        updater.check()


def test_no_partial_tree_or_diverged_history(project):
    updater, replies, _, _ = project
    replies[f"git/trees/{HEAD}?recursive=1"]["truncated"] = True
    with pytest.raises(sw.UpdateError, match="complete"):
        updater.check()
    replies[f"compare/{BASE}...{HEAD}?per_page=1"]["status"] = "diverged"
    with pytest.raises(sw.UpdateError, match="history"):
        updater.check()


def test_corrupt_download_never_activates(project):
    updater, replies, _, row = project
    plan = updater.check()
    replies["git/blobs/" + row["sha"]]["content"] = base64.b64encode(b"VERSION = 3\n").decode()
    with pytest.raises(sw.UpdateError, match="verification"):
        updater.install(plan)
    assert updater.current() == BASE
    assert not updater.state.exists()


def test_crash_recovery_and_restore(project, monkeypatch):
    import desktop.app
    import desktop.services
    for package in (desktop.app, desktop.services):
        monkeypatch.setattr(package, "__path__", list(package.__path__))
    updater, _, _, _ = project
    plan = updater.check()
    updater.install(plan)
    assert updater.pending()
    trial = updater.activate()
    assert not updater.pending()
    updater.retry(trial)
    assert updater.pending()
    trial = updater.activate()
    with pytest.raises(sw.UpdateError, match="finish starting"):
        updater.activate()
    updater.ready(trial)
    assert not updater.activate()["testing"]
    assert updater.current() == HEAD
    with pytest.raises(sw.UpdateError, match="again"):
        updater.install(plan)
    updater._verified_path().write_bytes(b"damaged")
    with pytest.raises(sw.UpdateError, match="integrity"):
        updater.activate()
    updater.restore()
    assert updater.current() == BASE


def test_next_update_can_revert_to_bundled_module(project):
    updater, replies, run, row = project
    updater.install(updater.check())
    row["sha"] = updater.files[MODULE]
    run["head_sha"] = NEXT
    replies["git/ref/heads/" + updater.channel]["object"]["sha"] = NEXT
    replies[f"compare/{HEAD}...{NEXT}?per_page=1"] = dict(status="ahead", merge_base_commit=dict(sha=HEAD))
    for endpoint, response in list(replies.items()):
        if endpoint.startswith(("actions/", "git/trees/")):
            replies[endpoint.replace(HEAD, NEXT)] = response
    plan = updater.check()
    assert plan.modules == {}
    updater.install(plan)
    assert updater.current() == NEXT
    assert updater._installed_modules() == {}


def test_offline_is_recoverable(monkeypatch):
    def offline(*args, **kwargs):
        raise URLError("offline")
    monkeypatch.setattr(sw, "build_opener", offline)
    with pytest.raises(sw.UpdateError, match="connection"):
        sw.github("git/ref/heads/main")


def test_build_records_only_packaged_files(tmp_path, monkeypatch):
    from scripts import write_update_build as builder

    monkeypatch.chdir(tmp_path)
    target = tmp_path / "dist" / "PanelGuardAI"
    target.mkdir(parents=True)
    monkeypatch.setenv("GITHUB_REPOSITORY", sw.REPO)
    monkeypatch.setenv("GITHUB_HEAD_REF", "training/component-closeups")
    monkeypatch.setenv("GITHUB_REF_NAME", "44/merge")
    listing = f"100644 blob {HEAD}\t{MODULE}\0" + f"100644 blob {NEXT}\ttests/check.py\0"
    monkeypatch.setattr(builder.subprocess, "check_output",
                        lambda cmd, **kw: BASE if cmd[1] == "rev-parse" else listing.encode())
    builder.main()
    manifest = json.loads((target / "panel-build.json").read_text())
    assert manifest == dict(commit=BASE, branch="training/component-closeups", files={MODULE: HEAD})


def test_dialog_check_install_and_reopen(project, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QEventLoop, QTimer
    from desktop.app.main_window import TaskWorker
    from desktop.app.update_dialog import UpdateDialog

    app = QApplication.instance() or QApplication([])
    updater = project[0]
    dialog = UpdateDialog(None, TaskWorker, updater)

    def wait():
        loop = QEventLoop()
        if dialog.worker:
            dialog.worker.finished.connect(loop.quit)
            QTimer.singleShot(4000, loop.quit)
            loop.exec()
        app.processEvents()
        assert dialog.worker is None

    wait()
    assert dialog.action.text() == "Install update"
    dialog.action.click()
    wait()
    assert dialog.action.text() == "Restart now"
    assert updater.pending()
    dialog.close()
    reopened = UpdateDialog(None, TaskWorker, updater)
    assert reopened.worker is None
    assert reopened.action.text() == "Restart now"
    reopened.close()


@pytest.mark.parametrize("result", [True, (True, 12), False, (False, 0)])
def test_confirmed_restart_only_closes_on_success(project, monkeypatch, result):
    from types import SimpleNamespace
    from unittest.mock import Mock

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QWidget, QMessageBox
    from desktop.app import update_dialog

    app = QApplication.instance() or QApplication([])
    main = QWidget()
    main.new_inspection_page = SimpleNamespace(_mobile_receiver=None, _worker=None)
    main.hardware_page = SimpleNamespace(_worker=None, _backup_restore_worker=None)
    main.show()
    updater = project[0]
    updater.install(updater.check())
    dialog = update_dialog.UpdateDialog(main, None, updater)
    process = Mock()
    process.startDetached.return_value = result
    monkeypatch.setattr(update_dialog, "QProcess", lambda: process)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    try:
        main.new_inspection_page._mobile_receiver = object()
        dialog.restart()
        process.startDetached.assert_not_called()
        main.new_inspection_page._mobile_receiver = None
        dialog.restart()
        process.startDetached.assert_called_once()
        app.processEvents()
        assert main.isVisible() == (result in (False, (False, 0)))
    finally:
        main.close()


def test_worker_modules_require_full_installation(tmp_path, monkeypatch):
    """Every service copied to the embedded interpreter must stay in sync."""
    from scripts import stage_ai

    (tmp_path / "python.exe").touch()
    (tmp_path / "dependencies.json").write_text(json.dumps(stage_ai.DEPENDENCIES))
    for name, revision in stage_ai.REVISIONS.items():
        directory = tmp_path / name
        directory.mkdir()
        (directory / ".complete").write_text(revision)
        (directory / "placeholder.safetensors").touch()
    monkeypatch.setattr(stage_ai.subprocess, "run", lambda *args, **kwargs: None)
    stage_ai.stage(tmp_path)
    staged = {file.relative_to(tmp_path).as_posix()
              for file in (tmp_path / "desktop/services").glob("*.py")}
    assert "desktop/services/image_store.py" in staged
    assert not {module for module in staged if sw.patchable(module)}
