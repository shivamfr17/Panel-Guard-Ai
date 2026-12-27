# Panel Guard component research pilot

This experiment uses YOLO11n and the original Panel Guard class order. The expanded research model covers 20 of 51 catalog entries. The five original classes are miniature circuit breakers, contactors, control relays, thermal overload relays and push buttons. The original 85 photos and their splits are unchanged.

The expansion includes MCCBs, RCDs (RCCBs), RCBOs, fuses, selector switches, PLCs, HMIs, variable-frequency drives, switch-mode power supplies, current transformers, terminal blocks, busbars, cable connectors (lugs), cable glands and cabinet fans. The bundled fuse detector and the separate cable defect experiment remain unchanged.

The two manifests are examples/component_pilot.json and examples/component_expansion.json. They contain 297 photos in total, with 205 for training, 46 for validation and 46 for testing. A source photo stays in one split. Three current transformer product photos have multiple objects, recorded as additional boxes of the same class. These three photos supply all the current transformer training examples, so results for that class are especially uncertain. No checkpoint is approved for field use.

## Inputs

The source is [sriom1/electrical-panels-dataset](https://huggingface.co/datasets/sriom1/electrical-panels-dataset) at revision 879cb5726bdb10b8ab6351f55c94dcba3de1d74b. The collection includes web imagery and automated labels of variable quality. Each manifest selects equipment photos and records visually reviewed categories, normalized corner coordinates and SHA-256 hashes. No source images are committed. These are provisional visual annotations without expert confirmation. The source has no clear blanket license for redistribution. Keep this research model separate from the application and check rights before distributing it. YOLO11n comes from Ultralytics under AGPL-3.0.

## Reproduce

Use Python 3.12 with PyTorch 2.8.0, torchvision 0.23.0, Ultralytics 8.3.228 and pytest. In a fresh checkout run the following from the project root.

```sh
python -m pytest tests/test_component_pilot.py tests/test_cable_scoring.py
python -m scripts.component_pilot
```

The fetch step requires Internet access. The app remains offline. The script rejects exact duplicate photos and validates class coverage across all three partitions. It generates 48 extra four-item layouts using only training crops. It trains at 352 px on CPU with a frozen backbone and selects a checkpoint using validation. Evaluation uses original test photos only. The reports include Ultralytics AP scores and a separate check with the desktop detector at 35% confidence, same-class duplicate suppression and one-to-one matching at IoU 0.50.

The resulting runs/components/panel_components.pt and panel_components.provenance.json belong together. Only allow labels listed in the paired report. Only two or three test photos per class, possible product-family similarity and lack of independent cabinet photos limit interpretation. A prediction cannot verify electrical identity, ratings, wiring or safety.
