# Testing guide

Use this guide to test changes and report reproducible failures. The GitHub workflow passing is necessary, but it does not replace testing on a real target PC.

## Quick test after installing

- [ ] Application launches from the Start Menu.
- [ ] Overview, New inspection, History, Settings and About open.
- [ ] Resize the window to the supported minimum and verify important controls remain reachable.
- [ ] Scroll through a long New inspection page. The whole workspace should not shift sideways.
- [ ] Ordinary mouse-wheel scrolling should scroll the content, not resize the interface.
- [ ] Add a valid JPG/PNG photograph and confirm the preview shows it.
- [ ] Run OCR and confirm the result is saved for the selected image.
- [ ] Close and reopen the inspection from History.
- [ ] Export PDF and JSON reports and open both files.
- [ ] Disconnect the internet and repeat a local workflow that does not depend on downloading an optional model.
- [ ] Create a backup and confirm the ZIP file is produced.

Optional AI checks should only be tested after the relevant runtime and model are installed. Record an unavailable optional layer as such; do not treat it as a core installer failure.

## Developer checks

Activate the project virtual environment and install `requirements.txt). Run:

```powershell
python -m compileall desktop scripts
pytest -q
```

Qt UI tests use the offscreen platform in CI. Do not remove or skip a failing test simply to make a workflow green. Add a regression test for every fixed bug where practical.

## Windows installer acceptance

The Windows workflow builds the PyInstaller package, compiles the Inno Setup installer, then exercises the packaged startup check, silent install, installed startup, data-preservation check and silent uninstall before uploading the artifact.

For a separate clean-machine test, follow [Windows installer acceptance testing](WINDOWS_INSTALLER_TESTING.md). A workflow pass does not test every Windows build, graphics driver, antivirus product or real-world model accuracy.

## How to report a bug

Include:
1. Panel Guard AI version and installer/source build.
2. Windows edition and build (run `winver`).
3. CPU, installed RAM and graphics adapter (Settings → Refresh system check).
4. Exact steps to reproduce, including the photograph type/size when relevant.
5. Expected result and actual result.
6. Screenshot or short screen recording.
7. Error message and relevant log/diagnostic output.

Remove customer names, serial numbers, addresses, confidential cabinet labels and other sensitive information before sharing photographs or reports. Never upload private electrical-panel images without permission.

## Safety note

Do not use a software result as permission to touch, energize, isolate or modify electrical equipment. A qualified person must verify the installation using appropriate procedures and instruments.

## Real phone OCR loopback

With Tesseract and English data installed, set PANEL_GUARD_OCR_TEST_FONT to the absolute path of DejaVuSansMono.ttf. Run python -m pytest tests/test_phone_ocr_integration.py -q. The test sends three orientations of a generated label sheet to a loopback receiver and checks the stored originals, real OCR readings, returned coordinates and preview sizes. It uses a temporary SQLite database. A separate phone on the same Wi-Fi network is still needed to test QR pairing and firewall access.
