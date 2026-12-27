# Training on Google Colab

Open examples/cable_defects_colab.ipynb in Colab. Select an available GPU, then run the cells in order. The notebook mounts Drive and reads your cable_defects_colab.zip. Upload only the exported dataset with train, val and test folders containing images and labels, plus data.yaml or cable_defects.yaml. Do not upload the original 5 GB archive.

The notebook keeps the original export intact and creates a separate supervised split. All eight classes must be present in train, validation and holdout. The original benchmark has no training positives. Do not report the re-split results as the official MVTec benchmark.

Check MyDrive/PanelGuardAI/cable-defects for the split manifest, run checkpoints and test metrics. Review results on an independent cabinet dataset before deployment. See DEFECT_TRAINING.md for credits and limitations.
