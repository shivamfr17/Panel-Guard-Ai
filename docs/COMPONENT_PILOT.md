# Panel Guard component research pilot

This experiment uses YOLO11n and the original Panel Guard class order. Only five classes are trained here. They cover miniature circuit breakers, contactors, control relays, thermal overload relays and push buttons. The separate fuse model is preserved.

## Inputs

The source is [sriom1/electrical-panels-dataset](https://huggingface.co/datasets/sriom1/electrical-panels-dataset) at revision 879cb5726bdb10b8ab6351f55c94dcba3de1d74b. The collection includes web imagery and automated labels of variable quality. The manifest selects individual product views and records visually reviewed categories, normalized corner coordinates and SHA-256 hashes. No source images are committed. These are provisional visual annotations without expert confirmation. The source has no clear blanket license for redistribution. Keep this research model separate from the application and check rights before distributing it. YOLO11n comes from Ultralytics under AGPL-3.0.

## Reproduce

Use Python 3.12 with PyTorch 2.8.0, torchvision 0.23.0, Ultralytics 8.3.228 and pytest. In a fresh checkout run the following from the project root.

```sh
python -m pytest tests/test_component_pilot.py tests/test_cable_scoring.py
python -m scripts.component_pilot
```

The fetch step requires Internet access. The app remains offline. The script rejects exact duplicate photos and validates class coverage across all three partitions. It generates 48 extra four-item layouts using only training crops. It trains at 352 px on CPU with a frozen backbone and selects a checkpoint using validation. Evaluation uses original test photos only. The reports include Ultralytics AP scores and a separate check with the desktop detector at 35% confidence, same-class duplicate suppression and one-to-one matching at IoU 0.50.

The resulting runs/components/panel_components.pt and panel_components.provenance.json belong together. Only allow the five trained labels. Small test sets, possible product-family similarity and lack of independent cabinet photos limit interpretation. A prediction cannot verify electrical identity, ratings, wiring or safety.
