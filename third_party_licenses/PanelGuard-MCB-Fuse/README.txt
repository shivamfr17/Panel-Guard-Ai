Panel Guard AI | MCB + fuse pilot
23 December 2026

This private research pilot suggests bounding boxes for miniature circuit
breakers (MCB, ID 0) and cartridge fuses (ID 6). The 51 label names are
for app compatibility. Only these two categories were trained. It cannot
assess wire damage, identify all kinds of breakers, or confirm safety.

Windows and VS Code
1. Extract to a separate folder. Keep your previous fuse model.
2. Update development/showcase-ready to 4a510570905c7a9a88fa930cd24caf84ba1d6c81
   or newer so scans use the trained 352-pixel resolution.
3. In PowerShell at your project root, set the path for this session.
   Adjust the first line to the actual extracted file.

$env:PANEL_GUARD_YOLO_MODEL = "C:\PanelGuard-MCB-Fuse\models\panel_components.pt"
.\START_PANEL_GUARD.bat

4. Open a photo. Choose Components > Panel YOLO > Detect components.
   To revert, close the app, open a new terminal and launch normally.
   For permanent use back up any existing models/panel_components.pt
   before copying the new file into that location in your project.
   The environment variable takes precedence when set.

Training and sources
- YOLO11n, Ultralytics 8.3.228, CPU PyTorch 2.8.0, 352 px, 18 epochs.
  Started from PanelGuard-Fuse-Pilot, SHA256
  8517f230ddc8d6e5f82e862d6da5507d92464015c7ac27fac3518ea69ab83a4f.
  Trained with 67 MCB images (128 boxes) and 145 fuse images (408 boxes).
  Validation used 13 MCB and 48 fuse images. Best validation checkpoint.
- MCB images from sriom1/electrical-panels-dataset on Hugging Face
  revision 879cb5726bdb10b8ab6351f55c94dcba3de1d74b.
  https://huggingface.co/datasets/sriom1/electrical-panels-dataset
  Manually selected and annotated from visual inspection by AI, without
  relying on the original automatic labels. These approximate boxes were
  not verified by a specialist. Many examples are isolated product images.
  Similar devices can be mistaken for MCBs. Exact image hashes and a
  perceptual similarity screen cannot guarantee distinct physical cabinets.
  No clear redistribution license was found. Images are excluded. Confirm
  rights before public distribution or commercial use.
- Fuses from Simon Giard-Leroux, Guillaume Cléroux, Shreyas Sunil Kulkarni,
  François Bouffard and Martin Vallières. Electric Power Fuse Identification
  with Deep Learning, 2023. https://doi.org/10.5281/zenodo.7613425
  GPL-3.0-only. Fuse variants combined into one class. Original holdout
  subset reused for comparison against the previous pilot.
- Ultralytics YOLO11n https://github.com/ultralytics/ultralytics
  AGPL-3.0. License texts included. No original photos are bundled.

Optional reproduction
In training/ supply the Zenodo images.zip and the HF files in hf/ at the
relative paths in inventory.csv. Use a fresh copy, the earlier pilot
checkpoint as fuse.pt, and the Panel Guard project in checkout/.
With the versions above, Python 3.12, Pillow, NumPy, PyYAML and OpenCV:
python rebuild.py
python train_pair.py fuse.pt 18 fuse_mcb
python eval_pair.py runs/fuse_mcb/weights/best.pt test
See training/test.json for the actual app detector predictions and matches.

Results and limitations
On 59 held-out images scored through the app at 352 px, confidence 0.35,
one-to-one same-class IoU >= 0.50, the model detected 16 of 31 labeled
MCBs with 5 false positives (76.2% precision, 51.6% recall). It detected
59 of 83 fuses with 25 false positives (70.2% precision, 71.1% recall).
25 images had MCB labels, 24 had fuse labels and 10 were negatives.
Two negatives produced MCB boxes. On the same 24 fuse photos the first
fuse-only model found 61 with 14 false positives, versus 59 and 23 here.
Keep the previous model for fuse-only use. This is a small pilot. Mixed
cabinets and small, distant components remain difficult. In the original
photo worker test B029, the MCB was mistaken for a fuse. Do not use the
output to conclude that a device is absent, faulty or safe.

An original example (B026) that the app's worker identified as one MCB
https://huggingface.co/datasets/sriom1/electrical-panels-dataset/resolve/main/images/train/mcb/mcb_78464f1f03799b8509859db9853e65a2.jpg

SHA-256 for the combined model
25427b9312bdd611e3a698ff3d99540adb630ffc869429815884c01ccf98bae0
