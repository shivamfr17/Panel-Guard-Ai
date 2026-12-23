Panel Guard AI | Fuse detector pilot
23 December 2026

Use this model for fuse demonstrations only. It cannot identify damaged
wires, classify other panel equipment, test connectivity or determine
whether equipment is safe. The 51 names are required for compatibility.
Only class 6 (fuse) had training examples. Leave Grounding DINO selected
for general component suggestions.

Quick start for Windows
-----------------------
1. Extract this ZIP to a new folder. Keep existing models backed up.
2. Update Panel Guard AI to development/showcase-ready at commit
   4a510570905c7a9a88fa930cd24caf84ba1d6c81 or later.
3. Copy the extracted models folder into the project root beside
   START_PANEL_GUARD.bat. The resulting path is models/panel_components.pt.
   For an updated installed build, place models beside PanelGuardAI.exe.
   Alternatively set PANEL_GUARD_YOLO_MODEL to the full path of the extracted
   .pt file before starting the app. That setting takes precedence.
4. For source runs, start START_PANEL_GUARD.bat with internet access for
   initial setup. This refreshes the private worker. Training is unnecessary.
5. Open an example JPG. Choose Components > Panel YOLO > Detect components.
   Start with S0281.jpg. The source labels contain three fuses. Inspect
   every box. Other examples demonstrate variation and possible misses.

Model SHA-256
8517f230ddc8d6e5f82e862d6da5507d92464015c7ac27fac3518ea69ab83a4f

Evidence
--------
Trained on CPU from YOLO11n. Six pilot epochs on 72 training images,
then 12 epochs on 264 training images including the pilot subset.
729 labeled fuse boxes. Validation used 48 separate images. We retained
the best validation checkpoint. Validation mAP50 was 0.816 and
mAP50-95 was 0.429. These are validation metrics, not general accuracy.

At confidence 0.35 on the 48 validation images, the default was changed
from 960 to the checkpoint's 352 input size. False positives fell from
55 to 18 and matches fell from 113 to 107. Small objects can be missed.
Test data was excluded from training and validation. On 24 held-out
photos (83 labeled fuses), the app detector at 352, confidence 0.35,
and one-to-one matches at IoU >= 0.50 returned 61 matches, 14 extra
boxes and 22 misses. Precision 81.3%, recall 73.5%.
This is a small subset of one source. No independent site validation or
comprehensive negative-only testing. Some photographs may be similar.
Evaluation JPEGs used a maximum side of 640. The examples folder contains
three unmodified originals and worker predictions are logged separately.
Resizing and platform differences may affect individual boxes.

Sources and credits
-------------------
Simon Giard-Leroux, Guillaume Cléroux, Shreyas Sunil Kulkarni,
François Bouffard and Martin Vallières (2023), Electric Power Fuse
Identification with Deep Learning. https://doi.org/10.5281/zenodo.7613425
Photos and annotations listed as GPL-3.0-only. The examples are from
holdout/ in images.zip. Training converted box coordinates, collapsed
fuse variants into a single category and resized images. No photos
from general Google Images search or the auto-labeled dataset were used.

Ultralytics YOLO11n, AGPL-3.0. https://github.com/ultralytics/ultralytics
Initial weights https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt
Initial SHA-256 0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1
The fine-tuned model and supplied training code are provided under
AGPL-3.0. See licenses/ for texts. See the source dataset for original
files and retain the credits and licenses when sharing.

Optional reproduction for developers
-------------------------------------
In a fresh copy of training/ use Python 3.12, PyTorch 2.8.0 CPU,
torchvision 0.23.0, Ultralytics 8.3.228, PyYAML, Pillow, NumPy and
OpenCV. Download images.zip and annotations.csv from the cited record
and the base yolo11n.pt from the URL above. Keep those files here.
Clone https://github.com/shivamfr17/Panel-Guard-Ai into checkout/
at the commit above for evaluate.py. Run in this order.

python prepare.py pilot
python train.py yolo11n.pt 6 pilot
python prepare.py refine
python refine.py runs/pilot/weights/best.pt 12 refine
python evaluate.py runs/refine/weights/best.pt test

Use a clean directory. CPU and library differences may affect results.
