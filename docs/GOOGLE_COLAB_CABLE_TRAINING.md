# Google Colab cable-defect training

The notebook trains a YOLO11n defect pilot on the prepared MVTec cable dataset.
The dataset ZIP contains 374 images and 374 YOLO label files:

- 179 training images
- 45 validation images
- 150 independent test images
- 92 positive defect test labels
- 58 negative test labels
- 151 defect bounding boxes

## Local files

- Notebook:
  `C:\Users\Shivam A buradkar\Desktop\Panel-Guard-Latest\Panel-Guard-Ai\examples\cable_defects_colab.ipynb`
- Dataset ZIP:
  `C:\Users\Shivam A buradkar\Downloads\cable_defects_colab.zip`

Do not upload the 5 GB MVTec archive or the extracted MVTec folders.

## Run in Google Colab

1. Open Google Drive and upload the notebook.
2. Open the notebook with **Google Colab**.
3. Set the runtime to **T4 GPU**:
   - Click **Runtime**
   - Click **Change runtime type**
   - Select **T4 GPU**
   - Click **Save**
4. Mount Google Drive when the second cell asks for authorization.
5. Run cells in order with **Runtime → Run all**.
6. When the upload cell opens its file picker, select:
   `C:\Users\Shivam A buradkar\Downloads\cable_defects_colab.zip`
7. Wait for the training cell to finish. On a free T4, 100 epochs may require
   a session-hours limit or could be interrupted. Resume or reduce epochs before
   restarting if Colab ends the runtime.
8. The notebook evaluates the best checkpoint on `test/`, writes metrics JSON,
   downloads `cable_defects.pt`, and copies it to:
   `MyDrive/PanelGuardAI/cable-defects/checkpoints/cable_defects.pt`

## Verify the result

Before integrating the checkpoint:

- Review precision, recall and mAP from the metrics JSON.
- Inspect per-class metrics and false positives.
- Test the checkpoint only on independent cabinet photographs.
- Keep predictions marked as candidate findings for human review.
- Do not claim defect detection or electrical safety from close-up MVTec cable
  data.

MVTec AD is licensed for noncommercial research use. The original images,
extracted folders and derived ZIP remain outside the public Git repository.
