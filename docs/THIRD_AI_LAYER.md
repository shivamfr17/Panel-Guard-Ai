# Third AI layer: Grounding DINO open-vocabulary proposals

## Why add it?

The project keeps its selected YOLO + OpenCV, Tesseract + PaddleOCR and Ollama + Qwen3-VL architecture. Grounding DINO is added as an **optional third visual detector** to propose component regions from natural-language prompts. Its job is to help find possible electrical devices that the cabinet-specific YOLO model has not yet learned.

The official Grounding DINO project describes text-conditioned open-set object detection: an image and text prompt are used to produce boxes and phrase scores. It documents CPU-only operation, although performance can be slow. Official repository: https://github.com/IDEA-Research/GroundingDINO

## Roles of the AI layers

1. **YOLO specialist detector:** fast, repeatable cabinet-specific detections after training on our annotated electrical-panel dataset.
2. **Qwen3-VL 2B visual reviewer:** independently reviews the original photograph and selected crops, describes evidence and uncertainty.
3. **Grounding DINO open-vocabulary proposer:** searches for component phrases and proposes candidate bounding boxes, including classes not yet represented in a trained YOLO checkpoint.

Grounding DINO proposals are not automatically accepted as facts. Every proposal is marked for human review. Disagreements between the models are preserved for review rather than hidden.

## Current code

- Adapter: desktop/services/open_vocabulary_detector.py
- UI action: New inspection → Components → Detect components (YOLO first); Grounding DINO is used as an optional fallback when the trained YOLO checkpoint or runtime is unavailable
- Local config default: models/GroundingDINO_SwinT_OGC.py
- Local checkpoint default: models/groundingdino_swint_ogc.pth
- Environment overrides: PANEL_GUARD_GDINO_CONFIG and PANEL_GUARD_GDINO_WEIGHTS

The adapter does not download models, start network services or upload photographs. Place the official code, config and checkpoint locally after checking the exact code and weight licenses. The upstream repository lists Apache-2.0 for its source; confirm the terms accompanying the exact checkpoint before redistribution.

## Installation is optional

Follow the official installation instructions from the Grounding DINO repository. The upstream project uses PyTorch and a compiled extension; CUDA setup must match the installed PyTorch/CUDA environment. Its documented CPU-only mode is a fallback, not a performance promise.

Do not add Grounding DINO to the mandatory base requirements. It is a separate, optional module because it is large and may be slow on laptops with integrated graphics or 8 GB RAM.

## Important limitations

- Open-vocabulary does not mean domain-perfect. A generic model may confuse visually similar electrical devices or miss small crowded components.
- Text prompts can affect results. Scores are model similarity scores, not calibrated probabilities of correctness.
- A proposed box does not establish component rating, wiring, terminal connectivity, state or safety.
- Grounding DINO is initially a proposal/annotation-assistance model. It is a fallback, not a replacement for the cabinet-trained YOLO model. Fine-tune or train on our own diverse cabinet images before claiming reliable component recognition.
- Wire-condition phrases (cut wire, damaged insulation, exposed conductor and possible burn marks) are included as candidate prompts. Generic open-vocabulary proposals are not proof of wire damage or disconnection.
- All output remains review-required until validated against a labelled test set.

## Evaluation plan

Compare YOLO, Grounding DINO and Qwen3-VL on the same held-out cabinet photographs. Record per-class precision, recall, missed components, false positives, inference time, peak RAM and VRAM. Evaluate full cabinet images and close-up crops separately. Include multiple manufacturers, camera angles, occlusion, glare and dense DIN-rail layouts.
