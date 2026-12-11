# Panel Guard AI — Architecture

## Product boundary

Panel Guard AI is a Windows-first desktop inspection aid. Normal inspection must work without internet. Online links are optional conveniences and must not be dependencies of inspection. The project follows the [zero-cost policy](ZERO_COST_POLICY.md): no paid APIs, subscriptions, cloud compute or paid backend services.

## Hardware support

Target minimum is Windows 10/11 64-bit, 8 GB RAM, and integrated or dedicated graphics. Core inspection must remain accessible without CUDA. The selected AI stack remains unchanged; the optional Qwen3-VL 2B verification layer is gated by measured resource availability. See [SYSTEM_REQUIREMENTS.md](SYSTEM_REQUIREMENTS.md). Compatibility is pending real hardware benchmarks.

## Desktop application

- UI: PySide6.
- Local orchestration: Python services.
- Image processing: OpenCV and Pillow.
- Object detection: free/open model selected and benchmarked for the target dataset; verify model license before use or redistribution.
- OCR: evaluate Tesseract and PaddleOCR locally against labelled panel photographs.
- Second visual review: optional local vision-language model through Ollama. Qwen3-VL 2B is an initial candidate, subject to license and hardware checks. No hosted model API.
- Local persistence: SQLite plus local image/evidence directories.
- Reports: PDF generated locally with ReportLab.
- Packaging: free local tooling such as PyInstaller.

## Runtime diagnostics

The Settings diagnostics page checks whether the optional Ultralytics/PyTorch runtime is installed and whether PyTorch reports CUDA availability, otherwise recommending CPU execution. It also checks the local Ollama API and whether the exact `qwen3-vl:2b` tag is already present. These checks do not download weights, pull models, launch services or guarantee inference performance. Model execution adapters and hardware benchmarks remain separate tasks.

## Three-model inspection strategy

1. YOLO is the specialist detector, to be trained on labelled electrical-cabinet images.
2. Ollama + Qwen3-VL 2B is the independent visual reviewer.
3. Grounding DINO is an optional open-vocabulary proposal detector for natural-language component prompts. It is used to discover candidate regions and assist dataset annotation; all proposals require human review.

Grounding DINO is optional because it is resource-intensive and may be slow on CPU-only or 8 GB systems. It is not a replacement for a cabinet-trained detector. See [THIRD_AI_LAYER.md](THIRD_AI_LAYER.md).

## Evidence reconciliation

1. Layer 1 runs specialized local detectors, OCR and deterministic reference checks. It stores evidence, coordinates, model versions and confidence values.
2. Layer 2 independently reviews the original image and selected crops alongside Layer 1 findings. It can agree, dispute, add a suspected observation or mark uncertainty.
3. Reconciliation preserves both layer outputs. Disagreements and low-confidence findings go to human review.

The VLM is optional if hardware cannot run it acceptably. The VLM is not ground truth and must not certify electrical safety.

## Mobile scanner

Planned companion: Flutter Android application. The desktop starts a temporary local receiver and displays a short-lived QR pairing payload. The phone joins the same local network, pairs using a one-time token, and transfers images to the desktop. Receiver is bound to the local interface, validates file type and size, stores uploads in a local inbox and returns transfer status. No public internet exposure and no automatic cloud uploads.

Fallbacks: USB/manual import and local hotspot. The mobile companion must not require a paid backend, cloud storage or paid app service.

## Optional online features

Website, GitHub and community links open externally. They are not used for inference, storage or account requirements. Use free hosting only if available without a paid plan or expiring credit requirement. No inspection image or drawing is uploaded automatically.

## Data and safety

- Preserve original images; process copies.
- Record provenance, model/version, timestamps and evidence coordinates.
- Use PASS, FAIL and REVIEW statuses with explicit reasons.
- Missing OCR alone is not proof of a missing wire.
- OCR confidence is not a probability of correctness.
- A photograph cannot establish continuity, terminal connectivity or electrical safety.
- Human/qualified technician review remains required.

## Zero-cost gate for new features

Before adding any library, model, website, service or integration, check:
1. Is it free to install and use for the intended purpose?
2. Is its license compatible with the project and redistribution?
3. Does it work locally without an API key or paid account?
4. Does normal operation avoid recurring charges and usage-based billing?

If any answer is no or unclear, do not make it a required dependency. Document the limitation and ask the project owner before considering a paid alternative.
