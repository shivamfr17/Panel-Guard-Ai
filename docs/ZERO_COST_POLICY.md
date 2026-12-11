# Zero-cost development and deployment policy

## Non-negotiable budget

The project must be buildable, usable for its core inspection workflow, and distributable without paying for subscriptions, API calls, cloud compute, paid model access, or paid backend services.

Do not introduce a paid dependency or service without explicit approval from the project owner. The default decision is to find a free, open-source, local alternative or leave the feature optional.

## Approved direction

- Python and PySide6 for the Windows desktop application.
- OpenCV and Pillow for local image handling.
- Tesseract OCR and PaddleOCR as free local OCR candidates.
- Open-source YOLO-compatible models and local inference runtimes only; check each model's license and hardware requirements before selection.
- Ollama with a locally downloaded open model as an optional second-stage reviewer. No hosted LLM API.
- SQLite for local records.
- ReportLab for local PDF reports.
- Flutter for the Android companion, with local-network transfer to the PC.
- Git and GitHub for source control. The app must not require GitHub to run.
- Local CSV/XLSX input and JSON output.
- Local packaging tools such as PyInstaller.

## Explicitly excluded by default

- Paid OpenAI, Gemini, Claude or other hosted inference APIs.
- Paid cloud GPU/CPU instances.
- Paid database hosting, storage buckets or authentication services.
- Paid OCR APIs.
- Paid app analytics, telemetry or crash-reporting services.
- Paid subscriptions, commercial SDKs or proprietary model licenses.
- Required cloud accounts, cloud uploads or always-on servers.
- Paid website hosting or paid mobile-app backend requirements.

## Cost and licensing checks

- Prefer software with permissive or otherwise compatible open-source licenses; verify licenses for code, models, datasets and redistribution before shipping.
- Do not assume a model is free to use commercially just because its weights can be downloaded.
- Avoid large downloads until the model has been selected and hardware compatibility checked.
- Keep model weights out of Git; document manual download steps and checksums.
- The core workflow must remain usable offline after required free dependencies and model files are installed.
- Use free hosting only as an optional project showcase. Never make hosted services necessary for inspection.
- If a supposedly free service has usage caps, expiring credits, required payment details, or a paid tier needed for normal use, it is not an approved core dependency.

## Practical meaning

The target software cost is ₹0. Existing computer/phone hardware and internet access for initial downloads are assumed to be already available. Electricity and the user's existing internet plan are not new project subscriptions. If a feature cannot be delivered reliably for zero additional cost, document the limitation and ask before proposing a paid option.
