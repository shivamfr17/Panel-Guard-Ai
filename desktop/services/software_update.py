"""Opt-in, per-user Windows desktop updates. Import and startup stay offline."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zipfile import ZipFile, ZIP_DEFLATED

REPO = "shivamfr17/Panel-Guard-Ai"
REPO_ID = 1492201107
QUALITY_ID = 449632911
CHANNELS = ("main", "development/showcase-ready", "training/component-closeups")
HEX = re.compile(r"[a-f0-9]{40}")
MODULE = re.compile(r"desktop/(?:app|services)/[a-zA-Z_][a-zA-Z0-9_]*[.]py")
# These modules run inside a separately packaged interpreter, or are part
# of the immutable startup and update path. Refresh them with a full build.
FIXED = {
    "desktop/app/__main__.py", "desktop/app/__init__.py", "desktop/services/__init__.py",
    "desktop/services/software_update.py", "desktop/services/local_ai.py",
    "desktop/services/ai_worker.py", "desktop/services/ai_device.py",
    "desktop/services/component_catalog.py", "desktop/services/component_detector.py",
    "desktop/services/cable_defect_detector.py", "desktop/services/open_vocabulary_detector.py",
    "desktop/services/image_store.py",
}
MAX_FILE = 2 * 1024 * 1024
MAX_PACKAGE = 8 * 1024 * 1024


class UpdateError(Exception):
    pass


def tracked(path):
    return path.startswith(("desktop/", "packaging/", "models/", "requirements")) or path in {
        "scripts/stage_ai.py", "scripts/write_update_build.py", ".github/workflows/windows-installer.yml",
        ".github/workflows/quality-checks.yml",
    }


def patchable(path):
    return bool(MODULE.fullmatch(path)) and path not in FIXED


def blob_id(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def github(endpoint):
    request = Request("https://api.github.com/repos/" + REPO + "/" + endpoint, headers={
        "User-Agent": "PanelGuardAI-Windows-Updater",
        "Accept": "application/vnd.github+json",
    })
    try:
        with build_opener(_NoRedirect()).open(request, timeout=15) as response:
            data = response.read(2*MAX_FILE + 1)
        if len(data) > 2*MAX_FILE:
            raise UpdateError("GitHub returned too much data.")
        return json.loads(data)
    except HTTPError as exc:
        if exc.code in (403, 429):
            raise UpdateError("GitHub limited update checks. Try again later.") from exc
        raise UpdateError(f"GitHub could not provide this update (HTTP {exc.code}).") from exc
    except (URLError, OSError, ValueError) as exc:
        raise UpdateError("Could not reach or verify GitHub. Check your connection and try again.") from exc


@dataclass(frozen=True)
class Plan:
    commit: str
    modules: dict[str, str]
    size: int
    previous: str


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        temp = Path(out.name)
        out.write(data)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class Updater:
    def __init__(self, build, root, get=github):
        self.base = build["commit"]
        self.channel = build["branch"]
        if self.channel not in CHANNELS or not HEX.fullmatch(self.base):
            raise UpdateError("This build has no supported update channel.")
        self.files = build["files"]
        self.root = root / self.base
        self.state = self.root / "active.json"
        self.get = get

    def current(self):
        if not self.state.exists():
            return self.base
        commit = json.loads(self.state.read_text(encoding="utf-8"))["commit"]
        if not HEX.fullmatch(commit):
            raise UpdateError("Invalid local update information.")
        return commit

    def pending(self):
        return self.state.exists() and json.loads(self.state.read_text(encoding="utf-8")).get("pending", False)

    def check(self):
        current = self.current()
        head = self.get("git/ref/heads/" + self.channel)["object"]["sha"]
        if not HEX.fullmatch(head):
            raise UpdateError("Unexpected branch response from GitHub.")
        if head == current:
            return None
        diff = self.get(f"compare/{current}...{head}?per_page=1")
        if diff["status"] != "ahead" or diff["merge_base_commit"]["sha"] != current:
            raise UpdateError("The branch history changed. Use a new full installer.")
        tree = self.get(f"git/trees/{head}?recursive=1")
        if tree["truncated"]:
            raise UpdateError("GitHub did not return the complete file list.")
        rows = {r["path"]: r for r in tree["tree"] if r["type"] != "tree" and tracked(r["path"])}
        changes = {}
        for path in self.files.keys() | rows.keys():
            row = rows.get(path)
            if row and row["sha"] == self.files.get(path):
                continue
            if not row or not patchable(path) or row.get("mode") != "100644" or row["type"] != "blob":
                raise UpdateError("This update changes bundled files. A new Windows installer is required.")
            if not HEX.fullmatch(row["sha"]) or not 0 <= row["size"] <= MAX_FILE:
                raise UpdateError("An update file is invalid or too large.")
            changes[path] = row["sha"]
        if current == self.base and not changes:
            return None
        if current != self.base and self._installed_modules() == changes:
            return None
        runs = self.get("actions/runs?branch=" + quote(self.channel, safe="") +
                        "&head_sha=" + head + "&per_page=30")["workflow_runs"]
        checks = [r for r in runs if r.get("workflow_id") == QUALITY_ID
                  and r.get("path") == ".github/workflows/quality-checks.yml"
                  and r.get("head_repository", {}).get("id") == REPO_ID
                  and r.get("head_branch") == self.channel and r.get("head_sha") == head
                  and r.get("event") in ("push", "pull_request", "workflow_dispatch")]
        if not checks or checks[0]["status"] != "completed" or checks[0]["conclusion"] != "success":
            raise UpdateError("The latest changes have not passed GitHub tests yet. Try again later.")
        size = sum(rows[p]["size"] for p in changes)
        if size > MAX_PACKAGE:
            raise UpdateError("This update is too large. Use the full Windows installer.")
        return Plan(head, changes, size, current)

    def _installed_modules(self):
        with ZipFile(self._verified_path()) as archive:
            return {p: blob_id(archive.read(p)) for p in archive.namelist()}

    def _verified_path(self):
        info = json.loads(self.state.read_text(encoding="utf-8"))
        path = self.root / (self.current() + ".zip")
        if path.stat().st_size > MAX_PACKAGE + 65536 or hashlib.sha256(path.read_bytes()).hexdigest() != info["digest"]:
            raise UpdateError("Stored update failed its integrity check.")
        return path

    def install(self, plan, progress=None):
        """Write a complete, verified patch before changing the active pointer."""
        from io import BytesIO

        if not HEX.fullmatch(plan.commit) or plan.commit == plan.previous or plan.previous != self.current():
            raise UpdateError("Please check for updates again.")
        buf = BytesIO()
        total = 0
        with ZipFile(buf, "w", ZIP_DEFLATED) as archive:
            for index, (path, sha) in enumerate(sorted(plan.modules.items()), 1):
                if not patchable(path) or not HEX.fullmatch(sha):
                    raise UpdateError("Unexpected update file.")
                if progress:
                    progress(index, len(plan.modules))
                row = self.get("git/blobs/" + sha)
                if row["encoding"] != "base64" or row["sha"] != sha:
                    raise UpdateError("Unexpected GitHub file response.")
                data = base64.b64decode("".join(row["content"].split()), validate=True)
                total += len(data)
                if len(data) > MAX_FILE or total > MAX_PACKAGE or blob_id(data) != sha:
                    raise UpdateError("Update verification failed. Your existing installation is unchanged.")
                compile(data, path, "exec")
                archive.writestr(path, data)
        if total != plan.size:
            raise UpdateError("Incomplete update.")
        data = buf.getvalue()
        if plan.previous != self.current():
            raise UpdateError("Your installed version changed. Check for updates again.")
        _write(self.root / (plan.commit + ".zip"), data)
        info = dict(commit=plan.commit, digest=hashlib.sha256(data).hexdigest(), pending=True)
        _write(self.state, json.dumps(info).encode())

    def restore(self):
        self.state.unlink(missing_ok=True)

    def activate(self):
        """Try a new patch once. If startup fails, the next launch boots the base."""
        if not self.state.is_file():
            return None
        info = json.loads(self.state.read_text(encoding="utf-8"))
        if info.get("testing"):
            raise UpdateError("The previous update did not finish starting.")
        path = self._verified_path()
        with ZipFile(path) as archive:
            if not all(patchable(p) for p in archive.namelist()) or archive.testzip():
                raise UpdateError("Invalid local update.")
        if info.get("pending"):
            info.update(pending=False, testing=True)
            _write(self.state, json.dumps(info).encode())
        packages = [importlib.import_module(p) for p in ("desktop.app", "desktop.services")]
        for module in packages:
            module.__path__.insert(0, str(path.joinpath(*module.__name__.split("."))))
        importlib.invalidate_caches()
        return info

    def retry(self, info):
        if self.current() == info["commit"]:
            _write(self.state, json.dumps(dict(info, testing=False, pending=True)).encode())

    def ready(self, info):
        if info and info.get("testing") and self.current() == info["commit"]:
            _write(self.state, json.dumps(dict(info, testing=False)).encode())


def installed():
    if not getattr(sys, "frozen", False):
        return None
    path = Path(sys.executable).parent / "panel-build.json"
    if not path.is_file():
        return None
    build = json.loads(path.read_text(encoding="utf-8"))
    return Updater(build, Path(os.environ["LOCALAPPDATA"]) / "PanelGuardAI-Updates")


def verify_loader():
    """Exercise the bundled interpreter's real import order without a network or user state."""
    import desktop.app
    import desktop.services

    source = b"UPDATE_PROBE = True\n"
    name = "desktop.app.update_dialog"
    path = "desktop/app/update_dialog.py"
    sha = blob_id(source)
    build = dict(commit="0"*40, branch="main", files={})
    previous = sys.modules.pop(name, None)
    paths = [(package, package.__path__[:]) for package in (desktop.app, desktop.services)]
    try:
        with tempfile.TemporaryDirectory() as folder:
            probe = Updater(build, Path(folder), lambda _: dict(
                encoding="base64", sha=sha, content=base64.b64encode(source).decode("ascii")))
            probe.install(Plan("1"*40, {path: sha}, len(source), probe.base))
            probe.activate()
            if not getattr(importlib.import_module(name), "UPDATE_PROBE", False):
                raise UpdateError("The bundled interpreter did not load the update.")
    finally:
        for package, original in paths:
            package.__path__[:] = original
        sys.modules.pop(name, None)
        if previous is not None:
            sys.modules[name] = previous
            desktop.app.update_dialog = previous
        elif hasattr(desktop.app, "update_dialog"):
            del desktop.app.update_dialog
        importlib.invalidate_caches()
