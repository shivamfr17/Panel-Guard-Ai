# Panel Guard AI documentation

Welcome to the documentation for Panel Guard AI, an offline-first desktop assistant for reviewing photographs of electrical control panels.

## Start here

| I want to… | Read |
| --- | --- |
| Install the Windows application | [Installation guide](INSTALLATION.md) |
| Learn the desktop workflow | [Desktop user guide](UI_GUIDE.md) |
| Check whether my PC can run it | [System requirements](SYSTEM_REQUIREMENTS.md) |
| Test a new installer or report a bug | [Testing guide](TESTING.md) and [installer checklist](WINDOWS_INSTALLER_TESTING.md) |
| Fix a startup or OCR problem | [Troubleshooting guide](TROUBLESHOOTING.md) and [Tesseract notes](TESSERACT_TROUBLESHOOTING.md) |
| Understand the software structure | [Architecture](ARCHITECTURE.md) |
| Set up optional local AI models | [AI model setup](AI_MODEL_SETUP.md) |
| Compare labels with an approved drawing/list | [Reference comparison](REFERENCE_COMPARISON.md) |
| Train a component detector | [Component detection](COMPONENT_DETECTION.md) |
| Reproduce the public wiring-fault YOLO research pilot | [Wiring-fault pilot](PUBLIC_WIRING_FAULT_PILOT.md) |
| Understand privacy and local data | [Security and privacy](SECURITY_PRIVACY.md) |
| Check icon sources and bundled asset licences | [Icon attribution](ICON_ATTRIBUTION.md) |
| Check what is implemented | [Implementation status](IMPLEMENTATION_STATUS.md) |
| Contribute code | [Contributing guide](../CONTRIBUTING.md) |

## Product principles

- **Local-first:** inspection photographs, saved results and the SQLite database stay on the user's computer.
- **Offline during inspection:** normal local workflows do not require a cloud account or cloud inference.
- **Human review:** OCR, comparison, QC prompts and model suggestions are evidence for a person to review, not automatic defect declarations.
- **CPU baseline:** a dedicated GPU is optional for the core application.
- **No automatic model downloads:** large runtimes and model weights require a deliberate setup step.
- **No electrical-safety certification:** photographs and model output cannot verify continuity, torque, isolation or safe wiring.

## Community

Community and support links are intentionally not published yet. Discord and Ko-fi links can be added here when they are ready. No placeholder URLs are used.
