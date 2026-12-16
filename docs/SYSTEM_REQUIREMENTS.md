# System requirements and adaptive execution

Panel Guard AI is designed to run across a range of personal computers. These are compatibility goals, not benchmark-certified minimum specifications. The app must not reject a computer solely because it has less than a chosen RAM amount or lacks a dedicated GPU.

## Core desktop application

| Area | Core application policy |
| --- | --- |
| Operating system | Windows is the currently maintained desktop setup. Linux and macOS hardware detection is included, but full UI packaging and testing remain future work. |
| Display | Minimum application window: 980 × 640 logical pixels. Workspace pages provide scrollbars when their content does not fit. |
| RAM | No hard RAM gate. Lower-memory systems may need smaller images, fewer simultaneous tasks and optional models disabled. |
| Processor | 64-bit CPU; CPU execution is the baseline fallback. |
| Graphics | Integrated graphics, dedicated graphics or no detected accelerator. A GPU is not required to open or use core workflows. |
| Storage | Depends on photographs, local database, reports and optional model files. Check free space before adding models. |
| Internet | Needed for first-time installation and optional model downloads; normal local inspections are designed to work offline. |

## Adaptive execution policy

- Start the desktop shell and core workflows without CUDA, PyTorch, a discrete GPU or downloaded model weights.
- Treat CPU execution as the baseline. The current YOLO device selector uses CPU by default as fallback and selects PyTorch CUDA only after a small tensor-allocation initialization probe succeeds.
- Do not assume every NVIDIA, AMD, Intel or Apple GPU supports the same acceleration backend. CUDA is the only GPU backend currently selected by the YOLO adapter; DirectML and Metal are not yet integrated.
- Detect RAM, CPU and graphics information for guidance, not as a blanket pass/fail decision.
- Check available memory and storage before loading or downloading optional models. If resources are insufficient, defer that model and keep the rest of the application usable.
- If CUDA fails to initialize, use CPU fallback when the installed model/runtime supports it.
- Do not automatically install CUDA, PyTorch GPU builds, drivers or large model weights.
- Model-specific compatibility is separate from application compatibility. A computer may run the desktop app and OCR while being unable to run a particular VLM or detector efficiently.

## Component-detection runtime and optional AI layers

PyTorch, TorchVision, Ultralytics YOLO and OpenCV are required project dependencies for the Components detection feature. The source launcher installs them and the Windows installer bundles them. The desktop shell can still open if a local runtime is damaged, but Components detection must report the missing dependency instead of silently pretending to run. A trained electrical-panel checkpoint (`models/panel_components.pt`) is a separate required asset and is not currently included in the repository. Without that checkpoint, component and wire-defect detection cannot run.

Grounding DINO and Ollama/Qwen3-VL remain optional specialist layers. Each needs its own model files, device and memory checks. The app must never claim a model ran when it did not. No particular model speed or accuracy is guaranteed until benchmarked on representative hardware.

## Compatibility test matrix

Before claiming broad compatibility, test at least:
1. Windows computer with integrated graphics and limited RAM.
2. Windows computer with a dedicated NVIDIA GPU.
3. Windows computer with an AMD GPU.
4. Windows computer with no supported accelerator (CPU-only).
5. Linux and macOS after their desktop packaging and UI support are implemented.

Record OS version, CPU, RAM, graphics adapter, runtime/backend, peak memory, model version and inference time for each test.

**Safety:** Panel Guard AI is a visual inspection aid, not electrical safety certification. Human review remains mandatory.
