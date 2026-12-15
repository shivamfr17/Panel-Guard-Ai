# Implementation status

Last updated: 2026-12-15

Zero-cost policy: all required software and services must remain free; see [ZERO_COST_POLICY.md](ZERO_COST_POLICY.md).

## Milestone 1 — Desktop foundation

- [x] Initialize new repository and project documentation.
- [x] Add Python/PySide6 desktop entry point.
- [x] Add compact dark desktop control-center navigation with boxed work panels.
- [x] Add honest placeholder pages for planned workflows.
- [ ] Run desktop app on target Windows laptop.
- [x] Add automated service/regression tests and an offscreen main-window startup smoke test; full interactive GUI tests remain pending.

## Milestone 2 — Local image intake

- [x] Image import for JPG/JPEG/PNG/BMP/WEBP with a 40 MB per-file limit and image integrity checks.
- [x] Original-image copy into a local inspection workspace.
- [x] Basic image preview and imported-file list.
- [x] Create local inspection records and track imported photographs in SQLite.
- [x] Editable project naming on creation and from the searchable inspection history page.
- [x] Validate and preserve CSV/XLSX reference documents inside inspection workspaces with integrity manifests.

## Milestone 3 — Layer 1 inspection

- [x] Local YOLO/PyTorch runtime readiness check (installation and CUDA/CPU availability; no model weights downloaded).
- [x] Adaptive YOLO and Grounding DINO device selector: CUDA is chosen only after runtime initialization and model-specific free-VRAM checks; CPU fallback remains available.
- [x] Recognized CUDA out-of-memory during YOLO/Grounding DINO inference triggers one CPU retry; unrelated errors are surfaced.
- [x] Automated tests for CPU fallback, missing PyTorch, CUDA initialization, VRAM thresholds and CPU retry.
- [x] Canonical electrical-cabinet taxonomy (51 classes), including visible wire-condition prompt classes.
- [x] Local YOLO inference adapter with strict checkpoint class-ID order validation.
- [x] Desktop Components workflow wired to YOLO first and optional Grounding DINO fallback.
- [x] Shared component overlay and detector-source metadata are saved per photograph.
- [x] Local YOLO training/validation CLI and 51-class dataset YAML template; no data or pretrained weights are downloaded automatically.
- [ ] Collect and label a diverse cabinet-photo dataset, then train and validate cabinet-specific YOLO weights.
- [ ] Install/checkpoint Grounding DINO on target computers and validate proposals against labelled cabinet photos.
- [ ] Wire/component/label detection dataset and evaluation.
- [x] Tesseract OCR adapter: word text, bounding boxes, confidence values, JSON and annotated-image output.
- [x] One-click batch OCR for all photographs in an inspection, with per-image error isolation and a completion summary.
- [x] End-to-end batch inspection orchestration: OCR, optional CSV/XLSX reference comparison and QC for every photo, with per-stage failure isolation and an atomic local batch manifest.
- [x] Desktop action for processing the entire inspection and refreshing per-photo OCR, comparison and QC views from saved batch results.
- [x] Live stage/photo progress feedback while the full batch runs in a background worker.
- [x] Windows self-updater includes the new batch-processing service and its regression tests.
- [x] Tesseract executable discovery through PATH, common OS install locations and TESSERACT_CMD; verify executable version and English language data.
- [x] OCR regression tests for engine discovery, missing language data, output generation and original-image preservation.
- [x] Offline OCR benchmark CLI with JSONL ground truth, CER/WER, reference-label recall and JSON/CSV reports.
- [ ] Run the OCR benchmark against a permission-cleared, manually transcribed representative electrical-panel photo set.
- [ ] Evaluate PaddleOCR against Tesseract on the same labelled set before deciding whether to add it.
- [x] Initial CSV/XLSX reference-label loader and conservative exact-line comparison service.
- [x] Connect CSV/XLSX reference selection and OCR comparison to the desktop inspection screen.
- [x] Validate selected reference files and preserve an inspection-local copy with a SHA-256 manifest.
- [x] Enforce a 20 MB reference-file limit and reject empty, unsupported, malformed and corrupt workbook inputs.
- [x] Verify saved reference filenames, file hashes and label counts before trusting a stored reference.
- [x] Include portable reference provenance (original filename, unique-label count and SHA-256 digest) in PDF/JSON reports.
- [x] Save reference-comparison outputs separately per source photograph.
- [x] Match complete reference-label tokens within OCR lines, including labels beside other text, while rejecting partial-prefix matches.
- [x] Generate colour-coded photo overlays in the batch worker and show original/marked photo switching in the desktop preview; invalidate stale overlays when OCR or reference inputs change.
- [x] Generate colour-coded comparison overlays: green for matched OCR lines, red for extra OCR lines not in the reference, and orange for uncertain OCR readings; show the overlay in the desktop preview and PDF report.
- [x] Simplify the in-app reference result with a plain-language summary, colour legend and clear next steps.
- [x] Add deterministic QC review rules for low OCR scores, repeated OCR lines, expected reference labels not found and unmatched OCR lines; persist per-photo findings and show them in a dedicated review tab.
- [x] Add per-finding OPEN/REVIEWED decisions, optional reviewer notes, review timestamps and evidence fingerprints; persist decisions in SQLite and include review progress in exported reports.

## Milestone 4 — Layer 2 verification

- [x] Local Ollama service and exact Qwen3-VL 2B model-presence check (no automatic model download).
- [x] Ollama local chat inference adapter using the loopback API, exact Qwen3-VL 2B model tag and no automatic downloads.
- [x] Qwen3-VL image-review action in the desktop app, run in a background worker without blocking the UI.
- [x] Structured visual observations with visible-evidence descriptions, uncertainty/visibility and follow-up fields.
- [x] Exact-text cross-check prompts against saved OCR and expected reference labels; results are stored per photograph and included in PDF/JSON reports.
- [x] Independent human-review decision lifecycle for each Qwen3-VL observation (OPEN / CONFIRMED / DISMISSED), with reviewer notes and evidence fingerprints.
- [ ] Representative cabinet-photo validation of visual accuracy, missed observations, false observations, runtime memory and inference time.

## Milestone 5 — Records and reporting

- [x] Initial SQLite schema with inspection and photo records.
- [x] Inspection history page reads saved local records.
- [x] Open/resume saved inspections from History and Overview, restoring imported photos, OCR, reference comparisons, component suggestions, visual reviews and QC decisions without rerunning models.
- [x] Add SQLite schema versioning with safe idempotent v1-to-v3 migrations; existing inspection and photo records are preserved.
- [x] PDF and JSON inspection report generation with source photographs, saved OCR/reference/component/QC/Qwen3-VL results, reviewer decisions/notes, report warnings and safety limitations.
- [x] Simplify PDF export into a photo-first, plain-language report; keep JSON as the detailed technical/audit export.

## Milestone 6 — Mobile scanner

- [ ] Local receiver and secure temporary pairing.
- [ ] Flutter camera/gallery capture.
- [ ] Local Wi-Fi transfer, retry and receipt confirmation.
- [ ] USB/manual fallback.

## Milestone 7 — Packaging and quality

- [x] Cross-platform hardware information detection (RAM, OS, CPU count and graphics adapters), with CPU fallback.
- [x] Settings page hardware diagnostics with no fixed RAM/GPU pass-fail gate; optional runtime checks report VRAM and Grounding DINO setup readiness.
- [x] Reorganize desktop navigation into Overview, New inspection, History, Settings and About.
- [x] Group inspection tasks into a three-step workflow and add searchable inspection history.
- [x] Run automated tests and Python compile checks on Windows and Linux in GitHub Actions.
- [ ] Verify detection on Windows 10/11 systems with Intel/AMD integrated and NVIDIA/AMD dedicated graphics; add representative Linux/macOS UI tests.
- [ ] Benchmark selected models and confirm CPU/GPU execution compatibility and VRAM requirements.
- [x] Windows PyInstaller + Inno Setup installer pipeline; CI build and artifact upload verified successfully on 2026-12-15.
- [x] Add packaged-app non-GUI startup self-check for Qt, writable user data and SQLite migrations; optional OCR is reported without blocking launch.
- [x] Add Windows release-builder checks for packaged startup, silent install, installed startup and silent uninstall.
- [ ] Independently validate install, upgrade, data preservation and uninstall on a clean Windows 10/11 user machine.
- [ ] Optional AI model bundle (kept separate from the base installer because of size, hardware and licensing requirements).
- [ ] Tests on target hardware.
- [x] Document local data locations, local Ollama data flow, internet-dependent setup/update actions, user-controlled deletion and known privacy limitations.
- [x] Add checksummed ZIP backup and safe restore for the SQLite database and inspection files; restore validates archive paths, sizes, hashes and database integrity and refuses to overwrite a non-empty profile.
- [x] Bound untrusted OCR/reference context and local visual-model responses; add regression tests for size limits.
- [x] Handle storage/database failures while creating a new inspection without leaving an empty orphan folder.
- [ ] Independent security review / penetration testing, Windows ACL verification and signed-update design.

## Current truth

An offline OCR benchmark command now evaluates Tesseract against user-supplied JSONL ground truth, calculates character error rate, word error rate and a simple expected-label recall diagnostic, and writes JSON/CSV reports; the repository does not include private cabinet images or fabricated ground truth, so a real representative benchmark remains open. The reference-document lifecycle now validates CSV/XLSX inputs, stores a copy inside the inspection workspace, records a portable SHA-256 manifest and exposes verified provenance in PDF/JSON reports. The desktop Components page runs YOLO first and falls back to Grounding DINO only when the YOLO checkpoint/runtime cannot be used; class-map validation prevents boxes from being assigned using an unknown YOLO taxonomy. The component training CLI validates a local dataset YAML against the canonical 51-class order, trains from a locally supplied checkpoint, evaluates the validation split, records metrics and installs the best checkpoint into the configured local model path. No labelled panel dataset or trained project checkpoint is included. Individual Qwen visual observations now have separate OPEN / CONFIRMED / DISMISSED decisions, reviewer notes and evidence fingerprints persisted in SQLite schema v3; changed evidence does not inherit an old decision, and both PDF and JSON exports include the decision state. Saved references are checked for path traversal, missing files, byte changes and label-count drift. The Windows release builder now runs the frozen executable's non-GUI startup self-check, performs a silent install into a temporary directory, checks the installed executable, runs its self-check, silently uninstalls it and verifies that the per-user inspection database survives uninstall before publishing the installer artifact. This is repeatable CI lifecycle coverage, but it is not a substitute for a clean physical Windows 10/11 machine test. The packaged self-check validates Qt loading, writable per-user data storage and SQLite schema initialization; missing Tesseract is reported as an optional OCR limitation rather than a launch blocker. The Windows installer pipeline now produces a successful CI artifact containing the desktop runtime, dependencies, Qt runtime and Tesseract OCR. The artifact is a temporary GitHub Actions download, not a permanent public release; clean-machine installation and upgrade/uninstall checks remain open. The desktop shell now uses a compact dark control-center layout inspired by desktop graphics utilities: grouped left navigation, a narrow top bar, compact boxed metrics, a recent-inspections table, and a photo-list / preview / inspection-tools workspace. Main navigation is Overview, New inspection, History, Settings and About. The unfinished mobile-scanner placeholder is not shown as an available feature. Inspection actions are grouped beside the selected photo and the results stay in a tabbed lower panel. The history page provides text search, renaming, PDF/JSON export and an Open inspection action. Opening a saved inspection restores its original photographs, integrity-checked reference document, saved OCR, reference comparison, component suggestions, Qwen3-VL review and QC decisions without rerunning model work; unavailable or unsafe paths are skipped with warnings. New workspaces can be named before the first photograph is imported; names are stored in the existing SQLite record and can be changed later without moving photo files. A separate user guide documents the controls. The desktop shell, local photograph import/preview, SQLite inspection records/history, hardware diagnostics and Tesseract OCR adapter are implemented in source. The New Inspection page also provides a full batch workflow that runs OCR, optional reference comparison and QC across every imported photograph, isolates per-photo/per-stage failures, and writes a local summary manifest. The OCR service now searches PATH and common OS installation locations, supports the explicit TESSERACT_CMD path, verifies the engine can start and checks that English language data is available. Batch OCR processes all imported photographs in one background task, preserves successful results when another image fails and reports per-photo failures. OCR and component-proposal tasks run in background workers so the window remains responsive. The dashboard reads live inspection/photo counts, the inspection results are separated into tabs and cached per selected image, and reference-comparison report names are unique per photo. The image-storage service no longer imports Qt and validates image files with Pillow before preserving the original bytes. The regression suite runs on both Ubuntu and Windows CI, including the main-window startup and QC-review UI smoke tests; the latest run on 2026-12-15 passed 173 tests on each platform. A checksummed ZIP backup/restore path is available in Settings: it uses SQLite's backup API for a consistent database snapshot, stages inspection files to avoid copying files that change mid-backup, validates file hashes and safe portable paths, rewrites saved absolute paths when restoring to another computer, checks SQLite integrity and foreign keys, and restores only into an empty app profile. Backup archives are not encrypted or digitally signed. New-inspection creation now reports storage/database failures and removes only a still-empty folder created by that failed attempt. These automated tests do not replace end-to-end hardware, data-volume, or OCR-accuracy validation. A manual CUDA smoke test also succeeded on an NVIDIA Quadro P620 using PyTorch 2.14.0+cu126, but this does not establish model-specific speed or detection accuracy. No trained cabinet-specific YOLO weights or labelled dataset exist yet. The YOLO and Grounding DINO adapters resolve their execution device through a shared tested selector: CPU is the fallback, and CUDA is selected only after a tensor-allocation initialization probe and model-specific free-VRAM threshold succeed. Recognized CUDA out-of-memory errors trigger one CPU retry. Diagnostics report free VRAM when PyTorch exposes it and Grounding DINO package/config/checkpoint readiness. CUDA acceleration is not yet benchmarked across hardware families; DirectML and Metal are not integrated. Grounding DINO requires its local code, config and checkpoint and its proposals are not yet accuracy-validated. OCR quality still needs to be tested on representative cabinet photographs. PaddleOCR benchmarking and mobile transfer remain unimplemented. SQLite schema versioning now migrates the original inspection/photo schema through versions 2 and 3 without dropping existing records. QC findings have independent OPEN/REVIEWED decisions, optional reviewer notes and timestamps. Decisions are linked to a SHA-256 fingerprint of the finding evidence, so changed findings do not inherit an old review decision. PDF/JSON exports report reviewed and open counts and include reviewer notes. PDF/JSON reports are generated locally from saved analysis outputs; they do not rerun models. Deterministic QC review outputs are saved per photograph and included in exports. Rules flag low OCR engine scores below the default 60 threshold, repeated OCR lines, expected reference labels not found and unmatched OCR lines. These findings are review prompts, not confirmed defects; OCR confidence is not a probability, and a clean QC summary is not evidence of electrical safety. The browser preview is static and is not the inspection engine. Hardware detection is advisory rather than a hardware gate. Runtime checks and the visual-review action never download model weights. The Qwen3-VL adapter calls only the local Ollama loopback API, sends a resized in-memory image plus optional saved OCR/reference context, requests schema-constrained JSON, unloads the model after the call and stores escaped review output alongside other per-photo results. Label cross-checks are deterministic exact-text comparisons that create review prompts, not confirmed discrepancies. Automated tests use a mocked local API; live inference and accuracy have not been validated on representative cabinet photographs or target hardware. OCR output and model observations are not proof of correct wiring or electrical safety.
