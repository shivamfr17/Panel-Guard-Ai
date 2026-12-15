# AI model setup — Windows

This is the staged setup plan for Panel Guard AI. It follows the zero-cost, local-first requirement.

**Important:** Installing a package is not the same as having a trained electrical-cabinet model or validated detection accuracy. Do not download every model at once. Select optional models according to the computer's available memory, storage and supported runtime.

## 1. Check the computer first

From the repository root, open PowerShell and run:

    Set-ExecutionPolicy -Scope Process Bypass
    .\scripts\check_ai_setup.ps1

The script is read-only. It reports RAM, graphics adapter, Python, Tesseract, Ollama and expected model files. It does not install software or download weights.

There is no fixed RAM or GPU requirement for launching the desktop app. CPU is the baseline execution path. GPU acceleration is optional and must be verified against the installed runtime and exact device. Optional models can be deferred independently.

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

The checkpoint does not exist just because Ultralytics is installed. The repository includes a training CLI and the canonical 51-class dataset template at examples/panel_components_dataset.yaml. We still need to create and label an electrical-panel dataset, train the chosen detector, and validate per-class precision and recall on held-out photographs.

Prepare the YOLO-format dataset using the folder structure documented in examples/panel_components_dataset.yaml. Install a separate PyTorch/Ultralytics training environment, then run the training CLI from the repository root with a locally available, licensed pretrained checkpoint:

    python scripts/train_component_detector.py --data examples/panel_components_dataset.yaml --model path\to\local_pretrained_yolo.pt

The CLI validates the dataset class names and order, trains, evaluates the validation split, writes metrics and copies the best checkpoint to models/panel_components.pt. It never downloads a dataset or checkpoint. Keep private cabinet photos in the ignored datasets/ folder; do not upload customer or site images to a public repository.

Do not use a generic pretrained COCO checkpoint as if it recognizes the 51 electrical-panel classes. Do not claim a component is absent because YOLO did not detect it.

PyTorch installation must be selected for the actual machine and model. Start with a CPU-compatible build unless a supported accelerator is confirmed. For NVIDIA acceleration, use the official PyTorch selector and match its supported CUDA build; for other hardware, check the framework's officially supported backend. Do not guess a CUDA version or install accelerator-specific packages blindly. Installing a GPU framework is optional and must never be required for the core app. The YOLO and Grounding DINO adapters both use the shared adaptive device selector: they select CUDA only after a small tensor-allocation probe succeeds, otherwise they request CPU. The diagnostics page reports PyTorch/CUDA availability even when Ultralytics is not installed; YOLO inference still requires Ultralytics and a trained local checkpoint.

## 5. Qwen3-VL 2B through Ollama (optional)

Install Ollama for Windows from its official site. Review available disk space and the model's current download size before pulling it.

The selected candidate tag in the application is:

    ollama pull qwen3-vl:2b
    ollama run qwen3-vl:2b

This downloads model data and requires internet and disk space during setup. It is not required for the desktop application to launch. This layer may be slow or fail due to memory pressure on some computers; disable or defer it when resources are insufficient. Inference remains local after installation.

Check that Ollama is responding and the exact model tag is installed:

    ollama list

Qwen3-VL on Ollama requires Ollama 0.12.7 or newer. The model tag must match the application configuration. Do not silently substitute another model.

### Run a visual review inside Panel Guard AI

1. Start Ollama and confirm `qwen3-vl:2b` appears in `ollama list`.
2. Open Panel Guard AI → **New inspection**, add/select a photograph.
3. Optionally run **Read text (OCR)** and **Compare labels** first. Their saved outputs are supplied as context to the visual review.
4. Choose **Review photo with Qwen3-VL**. The app calls Ollama's loopback-only `http://127.0.0.1:11434/api/chat` endpoint and displays the structured result in **Visual AI review**.
5. Review the observations and every OCR/reference cross-check against the original photograph. The result is also saved beside the photo's other analysis JSON files and included in PDF/JSON exports.

The request contains a resized in-memory JPEG copy and, when present, saved OCR/reference text. It is not sent to a cloud endpoint. The original photo is not changed. The app does not run `ollama pull` or download weights. It asks Ollama to unload the model after the request to reduce idle memory use. Inference can still be slow, and local model availability is not proof of useful accuracy.

## 6. Grounding DINO (optional fallback detector)

Grounding DINO is an optional fallback when the cabinet-trained YOLO model cannot run. It has a heavier dependency stack and may require a compiled extension. Follow the official installation instructions for the exact release and the machine's PyTorch environment:

https://github.com/IDEA-Research/GroundingDINO

The adapter currently expects these local files by default:

    models/GroundingDINO_SwinT_OGC.py
    models/groundingdino_swint_ogc.pth

You may override them with PANEL_GUARD_GDINO_CONFIG and PANEL_GUARD_GDINO_WEIGHTS.

Do not redistribute a checkpoint until its exact license and terms have been checked. Source-code license and checkpoint license are not automatically the same. CPU-only execution may be possible but can be very slow. The module must remain optional and must not prevent the desktop app from starting.

## 7. Adaptive GPU and CPU execution

The YOLO and Grounding DINO adapters share one device-selection service.

- CUDA is selected only after PyTorch confirms CUDA availability and a tiny tensor allocation initializes the CUDA context.
- The selector queries free and total VRAM when the installed PyTorch build supports that query.
- YOLO requires at least 768 MiB of free VRAM before it initially selects CUDA. Grounding DINO uses a more conservative 1536 MiB floor.
- These values are safety thresholds, not model-size guarantees. Actual model memory use varies with image dimensions, model architecture, other running applications and driver overhead.
- If the inference operation raises a recognized CUDA out-of-memory error, the application clears the CUDA cache where possible and retries that operation once on CPU. Other errors are not hidden or retried.
- CPU remains available when PyTorch, CUDA, a GPU, or sufficient free VRAM is absent. GPU support is optional and does not gate application startup.
- Diagnostics report runtime readiness and available VRAM, but do not benchmark speed or certify detection accuracy.

No driver, Python package, checkpoint or model is installed or downloaded by these checks.

## 8. What is still missing

- A diverse, quality-checked and permission-cleared electrical-cabinet dataset with YOLO-format annotations.
- A trained Panel Guard YOLO checkpoint and held-out per-class evaluation, especially for wire-condition categories.
- Grounding DINO install/config/checkpoint verification on supported Windows machines.
- PaddleOCR integration and a fair OCR benchmark against Tesseract.
- Representative real-photo validation of Qwen3-VL observations, false observations, memory use and inference time.
- Target-computer validation of the full desktop workflow and final PDF/JSON reports.
- Optional mobile scanner companion; the current application scope is the Windows desktop client.

## 9. Safety and evidence rules

- Model confidence and similarity scores are not calibrated probabilities.
- Qwen3-VL observations and OCR/reference cross-checks are review prompts; an exact-text mismatch is not proof of a physical discrepancy.
- A visual proposal is a candidate, not a confirmed component identity.
- OCR failure or a missing detection is not proof that a wire or component is missing.
- A photograph cannot establish continuity, torque, terminal connectivity, live/dead state or electrical safety.
- Preserve the original photo; save annotations separately.
- A qualified person must review findings. This application is not electrical safety certification.
