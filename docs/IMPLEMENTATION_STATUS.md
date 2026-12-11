# Implementation status

Last updated: 2026-12-11

Zero-cost policy: all required software and services must remain free; see [ZERO_COST_POLICY.md](ZERO_COST_POLICY.md).

## Milestone 1 — Desktop foundation

- [x] Initialize new repository and project documentation.
- [x] Add Python/PySide6 desktop entry point.
- [x] Add professional light industrial-style navigation shell.
- [x] Add honest placeholder pages for planned workflows.
- [ ] Run desktop app on target Windows laptop.
- [ ] Add automated UI/import smoke tests.

## Milestone 2 — Local image intake

- [x] Image import for JPG/JPEG/PNG/BMP/WEBP with a 40 MB per-file limit.
- [x] Original-image copy into a local inspection workspace.
- [x] Basic image preview and imported-file list.
- [x] Create local inspection records and track imported photographs in SQLite.
- [ ] Inspection metadata and editable project naming.
- [ ] Add reference-document import.

## Milestone 3 — Layer 1 inspection

- [x] Local YOLO/PyTorch runtime readiness check (installation and CUDA/CPU availability; no model weights downloaded).
- [x] Adaptive YOLO device selector: CUDA is chosen only after runtime initialization succeeds; CPU fallback remains available.
- [x] Automated tests for CPU fallback, missing PyTorch, successful CUDA probe and failed CUDA initialization.
- [x] Initial electrical-cabinet component taxonomy (47 classes) and local YOLO inference adapter scaffold.
- [ ] Train and validate cabinet-specific YOLO weights for the taxonomy.
- [x] Optional Grounding DINO third-layer open-vocabulary component proposal adapter and New Inspection UI action.
- [ ] Install/checkpoint Grounding DINO on target laptops and validate proposals against labelled cabinet photos.
- [x] Show Grounding DINO candidate boxes and labels in a separate review overlay; preserve original photo.
- [ ] Wire/component/label detection dataset and evaluation.
- [x] Tesseract OCR adapter: word text, bounding boxes, confidence values, JSON and annotated-image output.
- [ ] PaddleOCR adapter and OCR benchmark harness.
- [x] Initial CSV/XLSX reference-label loader and conservative exact-line comparison service.
- [x] Connect CSV/XLSX reference selection and OCR comparison to the desktop inspection screen.
- [ ] Add deterministic QC rules beyond exact label matching.
- [ ] Test OCR quality on representative electrical-panel photographs.

## Milestone 4 — Layer 2 verification

- [x] Local Ollama service and exact Qwen3-VL 2B model-presence check (no automatic model download).
- [ ] Ollama inference adapter and model availability check.
- [ ] Qwen3-VL image review adapter.
- [ ] Evidence-grounded structured verification output.
- [ ] Disagreement reconciliation and human review.

## Milestone 5 — Records and reporting

- [x] Initial SQLite schema with inspection and photo records.
- [x] Inspection history page reads saved local records.
- [ ] Schema migration/versioning.
- [ ] PDF/JSON report generation.

## Milestone 6 — Mobile scanner

- [ ] Local receiver and secure temporary pairing.
- [ ] Flutter camera/gallery capture.
- [ ] Local Wi-Fi transfer, retry and receipt confirmation.
- [ ] USB/manual fallback.

## Milestone 7 — Packaging and quality

- [x] Cross-platform hardware information detection (RAM, OS, CPU count and graphics adapters), with CPU fallback.
- [x] Settings page hardware diagnostics with no fixed RAM/GPU pass-fail gate.
- [ ] Verify detection on Windows 10/11 systems with Intel/AMD integrated and NVIDIA/AMD dedicated graphics; add representative Linux/macOS UI tests.
- [ ] Benchmark selected models and confirm CPU/GPU execution compatibility and VRAM requirements.

- [ ] Windows packaging and offline dependency/model bundle.
- [ ] Installer and first-run diagnostics.
- [ ] Tests on target hardware.
- [ ] Security and privacy review.

## Current truth

The desktop shell, local photograph import/preview, SQLite inspection records/history, hardware diagnostics and a first Tesseract OCR adapter are scaffolded in source. The OCR adapter requires the separate Tesseract Windows application and has not yet been validated against the project's panel-photo dataset. A cabinet component class catalog and YOLO inference adapter are scaffolded, but no trained cabinet-specific weights or annotated dataset exist yet. The YOLO adapter now resolves its execution device through a small, tested selector: CPU is the fallback, and CUDA is selected only after a tensor-allocation initialization probe succeeds. CUDA acceleration is not yet benchmarked across hardware families; DirectML and Metal are not integrated. An optional Grounding DINO open-vocabulary proposal adapter is connected to the inspection UI, but its code, config and checkpoint must be installed locally before use and its proposals are not yet accuracy-validated. PaddleOCR benchmarking, database migration/versioning, report generation and mobile transfer remain unimplemented. Hardware detection is advisory rather than a hardware gate. Runtime checks never download model weights. OCR output is not proof of correct wiring or electrical safety.
