# Contributing to Panel Guard AI

Thank you for helping improve Panel Guard AI. Contributions should keep the application local-first, transparent about uncertainty and safe for human-reviewed inspection work.

## Before changing code

1. Read [the architecture](docs/ARCHITECTURE.md), [desktop UI guide](docs/UI_GUIDE.md) and [security/privacy notes](docs/SECURITY_PRIVACY.md).
2. Check [implementation status](docs/IMPLEMENTATION_STATUS.md) so planned work is not described as an existing feature.
3. For an issue, search existing GitHub issues and pull requests before opening another.
4. Do not add customer photographs, confidential panel drawings, credentials, API keys, tokens, model weights or private datasets to the repository.

## Local development

Use Python 3.11 or newer:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m compileall desktop scripts
pytest -q
```

For the desktop app:

```powershell
python -m desktop.app
```

## Pull request expectations

- Keep changes focused and explain the user-visible impact.
- Add or update tests for bug fixes and behavior changes.
- Update the relevant documentation and release notes when workflows change.
- Include screenshots for meaningful UI changes at the supported window size and at the minimum window size.
- Include reproduction steps for bug fixes.
- Do not mark optional model integration as complete unless its runtime, model files and error handling have been tested.
- Ensure Windows and Linux quality-check jobs pass. Windows installer changes also require a fresh Windows installer workflow run.
- Do not claim electrical fault detection accuracy without a labelled, representative validation dataset and documented metrics.

## UI changes

Panel Guard AI is a PySide6 desktop application. Keep typography, spacing, colors, focus states, keyboard behavior and scrolling consistent. Important controls must remain reachable without requiring horizontal page scrolling. Add an offscreen Qt regression test for layout behavior where practical.

## Data and safety rules

- Preserve original photographs; write annotations and processing results as separate files.
- Keep user inspection data under the per-user application-data directory.
- Never overwrite existing user records during restore.
- Keep cloud inference and automatic downloads out of local inspection workflows unless the project owner explicitly approves a design change.
- Never present OCR scores or model scores as probabilities of correctness.
- A missing OCR label, model observation or color-coded comparison is not proof of physical defect or safety.
- Do not claim that a photograph proves continuity, terminal torque, isolation or a safe/live state.

## License and third-party assets

Do not assume a license for code, model weights, fonts, photographs or datasets. Check upstream license terms before adding or redistributing third-party assets. The repository owner should publish an explicit project license before accepting contributions that depend on an open-source licensing promise.

## Reporting an issue

Use the GitHub issue templates and include environment details, reproduction steps, expected/actual result and screenshots with sensitive information removed.
