# Minimum system requirements

These are **project targets**, not yet benchmark-verified minimums. The desktop application and AI pipeline still require testing on representative laptops.

| Component | Minimum target | Recommended |
| --- | --- | --- |
| Operating system | Windows 10/11, 64-bit | Windows 11, 64-bit |
| RAM | **8 GB** | 16 GB or more |
| Processor | 64-bit Intel Core i5 / AMD Ryzen 5 class or equivalent | Recent 6-core CPU or better |
| Graphics | **Integrated or dedicated GPU** (Intel UHD/Iris Xe, AMD Radeon integrated, or compatible discrete GPU) | NVIDIA RTX with sufficient VRAM for optional accelerated models |
| Storage | 10 GB available for app, OCR and initial local assets (planning allowance) | SSD and 25 GB+ available for additional model weights and inspection data |
| Python (development) | Python 3.11+ | Python 3.11+ |
| Internet | Needed for initial installation/downloads; not required for normal offline inspection | Same |

## Execution behavior

- **8 GB RAM + integrated GPU:** target the desktop UI, photograph import, Tesseract OCR, conservative reference comparison and lightweight CPU inference. Performance and memory usage must be measured.
- **8 GB RAM + dedicated GPU:** use compatible GPU acceleration where available, with CPU fallback.
- **16 GB+ RAM and supported GPU:** allow heavier workloads when measured memory/VRAM permits.
- **Optional second-layer VLM:** keep Ollama + Qwen3-VL 2B as the selected candidate; do not silently replace the AI architecture. It may be too slow or too memory-intensive on minimum-spec laptops. Disable or defer this layer when resources are insufficient, and label the inspection as not VLM-verified.
- Do not require CUDA or a discrete NVIDIA GPU to open the application.
- An integrated GPU is acceptable even when inference runs on the CPU.
- Do not promise every AI feature or a particular speed on the minimum hardware until benchmarks pass.
- All models and dependencies remain local and free under the project's zero-cost policy.

## Acceptance testing before claiming compatibility

1. Verify desktop launch, image import and inspection history on Windows with 8 GB RAM and integrated graphics.
2. Benchmark Tesseract OCR and reference comparison using real panel photos.
3. Measure peak RAM, disk use, inference time and failure behavior for YOLO and optional Qwen3-VL 2B.
4. Ensure optional model failure does not crash the app or misrepresent an unverified inspection as complete.
5. Document tested CPU, GPU, RAM, OS, model versions and timings.

**Safety:** This is a visual inspection aid, not electrical safety certification.
