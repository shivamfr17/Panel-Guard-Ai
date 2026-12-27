# Cable detector training

The MVTec AD anomaly benchmark puts normal images in its training set and all annotated defects in the test set. Retain that export for anomaly research. A supervised YOLO experiment needs a separate partition with positive labels in all three splits. The scores from that experiment are **not comparable with the official benchmark**.

## Create the supervised pilot

Use the cable directory from MVTec AD. Keep images, masks and exports outside Git. Install project dependencies in a Python environment and run these commands from the repository root.

```powershell
python scripts/prepare_mvtec_defect_dataset.py --source .datasets/mvtec --output datasets/cable_benchmark
python scripts/supervised_cable_split.py datasets/cable_benchmark datasets/cable_supervised --max-normal 48
python scripts/train_defect_detector.py --data datasets/cable_supervised/data.yaml --model yolo11n.pt --output runs/research/cable_pilot.pt
```

The second command also works on an extracted legacy cable_defects_colab.zip with a data.yaml or cable_defects.yaml file. Use a fresh destination. It rejects duplicate decoded photos and missing categories. The split manifest records the seed, source identifiers and pixel hashes. Check for near-duplicates and shared physical specimens before drawing conclusions. Set aside a new, untouched panel dataset for real-world evaluation.

With all 92 defect photos and 48 normal controls, the split contains 94 training, 23 validation and 23 holdout photos. Small per-class counts make metrics unstable. Select models on validation only. Inspect the final precision, recall, false positives on normal images and per-class results. Never replace the desktop model automatically with a training output.

Data credit: P. Bergmann et al., MVTec AD, CVPR 2019. https://www.mvtec.com/company/research/datasets/mvtec-ad (CC BY-NC-SA 4.0). Masks are converted to boxes for noncommercial research. These cable close-ups do not establish performance on cabinets or electrical safety.

## Reproduce the 320 px CPU pilot

Use Python 3.12, PyTorch 2.8.0 CPU, torchvision 0.23.0 and ultralytics 8.3.228. Start in a clean checkout. The fetch step requires internet and verifies all 232 files and the base model by SHA-256. Desktop inference remains offline. This exact subset uses 48 specific normals and can differ from --max-normal on a full dataset.

```sh
python scripts/fetch_cable_pilot.py
python scripts/prepare_mvtec_defect_dataset.py --source .datasets/pilot --output .datasets/benchmark
python scripts/supervised_cable_split.py .datasets/benchmark .datasets/supervised
python scripts/train_defect_detector.py --data .datasets/supervised/data.yaml --device cpu --workers 0 --pilot --epochs 24 --imgsz 320 --batch 8
```

The pilot freezes the backbone and uses early stopping. The output runs/research/cable_pilot.pt is experimental. Test AP is measured at 320 px. The desktop uses a different resolution and confidence threshold. Keep this checkpoint separate from the installer. Only two positive holdout images represent each defect type. Do not use these scores for deployment decisions.

Research inputs come from the MSherbinii/mvtec-ad-cable and foersben/mvtec-ad mirrors on Hugging Face. See https://creativecommons.org/licenses/by-nc-sa/4.0/ for MVTec AD terms. YOLO11n and Ultralytics use AGPL-3.0, see https://github.com/ultralytics/ultralytics. No source photographs or masks belong in Git.
