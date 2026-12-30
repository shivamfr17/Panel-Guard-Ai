"""Record the exact checkout bundled into the Windows installer."""
import json
import os
from pathlib import Path
import subprocess

from desktop.services.software_update import CHANNELS, REPO, tracked


def main():
    branch = os.getenv("GITHUB_HEAD_REF") or os.getenv("GITHUB_REF_NAME")
    if os.getenv("GITHUB_REPOSITORY") != REPO or branch not in CHANNELS:
        print("Local or unsupported channel. Building without online updates.")
        return
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    listing = subprocess.check_output(["git", "ls-tree", "-r", "-z", "HEAD"])
    files = {}
    for row in listing.decode().split("\0"):
        if row:
            header, path = row.split("\t", 1)
            if tracked(path):
                files[path] = header.split()[2]
    target = Path("dist/PanelGuardAI/panel-build.json")
    target.write_text(json.dumps(dict(commit=commit, branch=branch, files=files)), encoding="utf-8")
    print(f"Update channel {branch} at {commit}")


if __name__ == "__main__":
    main()
