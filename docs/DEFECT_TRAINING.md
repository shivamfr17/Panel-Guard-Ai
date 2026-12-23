# MVTec cable-defect training

The repository includes scripts for converting MVTec AD cable ground-truth masks
into YOLO boxes. The source images remain outside the public repository.

## Dataset preparation

```powershell
python scripts/prepare_mvtec_defect_dataset.py `
  --source ".datasets/mvtec" `
  --output "datasets/cable_defects" `
  --seed 2026
```

The cable category provides normal cable images and eight supervised defect
classes:

- `bent_wire`
- `cable_swap`
- `combined`
- `cut_inner_insulation`
- `cut_outer_insulation`
- `missing_cable`
- `missing_wire`
- `poke_insulation`

Masks are converted to external connected-component YOLO boxes. MVTec `test/good`
images are retained as negative examples. Normal images from `train/good` are
split deterministically into fit and validation subsets. All images in
`test/*` remain in an independent test split and are never used for training or
validation.

## Limitation

MVTec cable images are close-up cable and connector photographs. They are not
cabinet photographs and do not validate cabinet-level component or defect
detection. The resulting model is not evidence of electrical continuity,
disconnection, fault state or safety.

## Local training

Supply a licensed local YOLO11n checkpoint:

```powershell
python scripts/train_defect_detector.py `
  --data "datasets/cable_defects/cable_defects.yaml" `
  --model "C:/weights/yolo11n.pt" `
  --epochs 100 `
  --batch 8 `
  --device auto
```

The script detects CUDA or CPU and validates the exact 8-class name order.
Training writes a metric report and copies `best.pt` to
`models/cable_defects.pt`.

## Review before publication

MVTec AD is licensed for noncommercial research use. Do not copy source images
into public releases. Confirm redistributability of derived weights and source
dataset obligations before distribution.
