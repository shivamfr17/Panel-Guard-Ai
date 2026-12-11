# AI model setup — Windows

This is the staged setup plan for Panel Guard AI. It follows the zero-cost, local-first requirement.

**Important:** Installing a package is not the same as having a trained electrical-cabinet model or validated detection accuracy. Do not download every model at once on an 8 GB laptop.

## 1. Check the laptop first

From the repository root, open PowerShell and run:

    Set-ExecutionPolicy -Scope Process Bypass
    .\scripts\check_ai_setup.ps1

The script is read-only. It reports RAM, graphics adapter, Python, Tesseract, Ollama and expected model files. It does not install software or download weights.

The 8 GB RAM + integrated or dedicated graphics specification is a project target, not yet benchmark-verified. The desktop app must remain usable without CUDA or optional AI models.

## 2. Create the base Python environment

Use Python 3.11 (64-bit). From the repository root:

    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt
    python -m desktop.app

This installs the desktop foundation only. It intentionally does not install large AI frameworks or download model weights.

## 3. Install OCR separately

Install the Tesseract OCR Windows application from its official project/distribution, then make sure tesseract.exe is on PATH. Close and reopen PowerShell after changing PATH.

Verify:

    tesseract --version

Panel Guard AI uses the pytesseract Python wrapper, but that wrapper alone is not the Tesseract engine. OCR language data must also be present locally.

## 4. YOLO specialist detector

The project adapter expects a locally trained checkpoint at:

    models/panel_components.pt

or the path set by PANEL_GUARD_YOLO_MODEL.

The checkpoint does not exist just because Ultralytics is installed. We still need to create and label an electrical-panel dataset, train the chosen detector, and validate per-class precision and recall on held-out photographs.

Do not use a generic pretrained COCO checkpoint as if it recognizes all 47 electrical component classes. Do not claim a component is absent because YOLO did not detect it.

PyTorch installation must be selected for the actual machine. For an 8 GB integrated-graphics laptop, start with a CPU-compatible build and measure RAM before enabling heavier models. For NVIDIA acceleration, use the official PyTorch selector and match its supported CUDA build; do not guess a CUDA version or install CUDA-specific packages blindly.

## 5. Qwen3-VL 2B through Ollama (optional)

Install Ollama for Windows from its official site. Review available disk space and the model's current download size before pulling it.

The selected candidate tag in the application is:

    ollama pull qwen3-vl:2b
    ollama run qwen3-vl:2b

This downloads model data and requires internet and disk space during setup. It is not required for the desktop application to launch. On 8 GB RAM, this layer may be slow or fail due to memory pressure; disable or defer it when resources are insufficient. Inference remains local after installation.

Check that Ollama is responding:

    ollama list

The model tag must match the application configuration. Do not silently substitute another model.

## 6. Grounding DINO (optional third detector)

Grounding DINO is optional because it has a heavier dependency stack and may require a compiled extension. Follow the official installation instructions for the exact release and the machine's PyTorch environment:

https://github.com/IDEA-Research/GroundingDINO

The adapter currently expects these local files by default:

    models/GroundingDINO_SwinT_OGC.py
    models/groundingdino_swint_ogc.pth

You may override them with PANEL_GUARD_GDINO_CONFIG and PANEL_GUARD_GDINO_WEIGHTS.

Do not redistribute a checkpoint until its exact license and terms have been checked. Source-code license and checkpoint license are not automatically the same. CPU-only execution may be possible but can be very slow. The module must remain optional and must not prevent the desktop app from starting.

## 7. What is still missing

- Annotated and quality-checked electrical cabinet image dataset.
- Trained Panel Guard YOLO checkpoint for our component taxonomy.
- Grounding DINO install/config/checkpoint verification on supported Windows machines.
- Ollama image-inference adapter and evidence-structured Qwen3-VL review.
- PaddleOCR integration and fair OCR benchmark.
- Held-out evaluation with per-class precision/recall, false positives, missed detections, peak RAM/VRAM and inference time.
- Human review workflow and final safety-focused report validation.

## 8. Safety and evidence rules

- Model confidence and similarity scores are not calibrated probabilities.
- A visual proposal is a candidate, not a confirmed component identity.
- OCR failure or a missing detection is not proof that a wire or component is missing.
- A photograph cannot establish continuity, torque, terminal connectivity, live/dead state or electrical safety.
- Preserve the original photo; save annotations separately.
- A qualified person must review findings. This application is not electrical safety certification.
