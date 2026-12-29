# Public wiring-fault YOLO research pilot

This manually triggered CPU workflow trains a separate research checkpoint from Edman and Babb's *Predictive Maintenance for Electrical Wiring Faults* dataset (Mendeley Data, V1, DOI [10.17632/g6rbmc2ggc.1](https://data.mendeley.com/datasets/g6rbmc2ggc/1)). The upstream Auton Lab dataset record identifies the data license as [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and describes YOLO-format image and label folders. The workflow retains attribution and reports the downloaded archive SHA-256.

The source shows one desktop-computer wiring setup with induced misrouting, cable damage, disconnected plugs and disconnected jacks. It is not a distribution cabinet dataset. The workflow reads the class names from the source YAML, validates every box and split, rejects duplicate image content across splits, then trains and evaluates the source taxonomy as-is. It does not map labels to Panel Guard's cabinet classes or assert that a photograph proves electrical connectivity.

The audit requires a single matching layout. It uses the nearest class mapping in the dataset directory or a containing directory up to the extraction root. Conflicting mappings in that directory stop the run. Unpaired labels, ambiguous file stems, unsupported image inputs, nested image folders and identical decoded pixels also stop the run. Compare different views and recompressed copies manually because a pixel digest only identifies exact matches.

Run the pilot with **Actions → Public wiring-fault YOLO research pilot → Run workflow**. The workflow uses a pinned CPU PyTorch/Ultralytics environment, has no repository write permission, keeps downloaded images outside Git, and uploads only the checkpoint, training metrics, arguments and a dataset audit summary. Outputs are temporary research artifacts, not product releases.

The validation and test metrics apply only to the supplied source split and single computer wiring setup. They do not measure cabinet-component accuracy, establish electrical safety, or justify integration into the desktop application or installer. A separate, permission-cleared and independently collected cabinet dataset remains necessary for those claims.

For local reproduction, install the same CPU training packages used by the workflow and run:

```sh
python -m unittest discover -s tests -p test_public_wiring_fault_pilot.py -v
python scripts/train_public_wiring_faults.py --device cpu --epochs 24 --imgsz 640 --batch 8
```

The script downloads the upstream archive and the SHA-256-verified YOLO11n starting checkpoint. Source images and generated weights stay under `.datasets/` and `runs/`, both excluded from Git.
