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

## Check a saved model without training again

Use a trusted checkpoint with its original provenance file. Run from the repository root. The first command runs the regression tests. The second downloads only the 46 original test photos and 48 negative controls on first use. Omit `--fetch` to use a verified offline cache. The desktop app does not download these files.

```sh
python -m pytest tests/test_component_review.py tests/test_component_preview.py
python -m scripts.evaluate_component_review runs/components/panel_components.pt --fetch --save
python -m scripts.build_component_preview runs/components component-preview.zip
```

The evaluator checks the model digest and input hashes. It reports a nonzero exit status if the new per-class counts differ from the saved desktop results. When component_review.json is present, the preview packager checks the checkpoint digest and counts before including the report.

Each test photo has one marked target. A missed target is attributed to the highest-confidence wrong class with at least 50% box overlap (IoU), to insufficient overlap, or to no prediction. Extra boxes remain in the original precision calculation. The control set consists of 48 normal MVTec AD cable cross-sections from examples/cable_pilot.sha256. These are research inputs for the component model only. The separate cable defect experiment uses its own splits. The control counts stay separate from the 46 test scores. One image can have several false boxes but counts once in the photo alert rate.

### Corrected experiment

[Run 52155275200](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52155275200) corrected 183 generated crop labels without changing any photo split. [Replay results](https://github.com/shivamfr17/Panel-Guard-Ai/blob/training/component-closeups/docs/component_review_52155275200.json) matched its 25 correct detections, 17 extra detections and 21 misses. Among the breaker targets, the model matched 0/3 MCBs, 0/2 RCBOs, 1/2 MCCBs and 2/3 RCDs. The model missed two MCBs entirely and called one an RCBO. It called one RCBO an MCB and the other an RCD.

The model mistook 15 of 48 cable controls for cabinet fans. This narrow control set cannot estimate the false alarm rate in a cabinet. Preserve these controls for evaluation. Use separate data for training and threshold selection. The default detector remains unchanged.

## Breaker and cable background experiment

To reproduce the new experiment, use a fresh checkout and run `python -m scripts.component_pilot --with-breakers`. Omitting the flag retains the corrected baseline. Both runs use the same validation and test partitions, seed and training settings.

The additional manifest, examples/breaker_training.json, is for training only. It contains 15 MCB, 16 MCCB, 15 RCBO and 17 RCD/RCCB photos from the pinned component collection. Four extra boxes bring the total to 67 new breaker annotations. Visual review included comparison with prior breaker images for duplicate or near-duplicate product views. Labels remain provisional. The supplement also uses 24 normal cable cross-sections from MVTec AD, with empty label files. Their source paths and digests must be distinct from the cable pilot manifest, including all 48 control photos. Backgrounds are excluded from crop generation. The combined run uses 268 photos with components and 24 backgrounds plus 48 layouts made from training crops.

The normal cable photographs come from the [pinned MVTec AD cable mirror](https://huggingface.co/datasets/MSherbinii/mvtec-ad-cable/tree/040d3642c73f597083a5ee0a9ff78f8c7dc90dac). Credit the MVTec AD authors and observe the dataset's noncommercial research restrictions. These photos and the control photos show similar cables under similar lighting. Lower false alarms on these controls alone cannot establish generalization to field conditions. No source photos are included in the repository or preview.

The training workflow replays the selected checkpoint on the original 46 targets and 48 cable controls. Compare it with run 52155275200 on the same desktop settings. Treat comparisons on these previously inspected examples as regression checks. Reserve a separate, unseen set of cabinet photographs before deciding whether to ship a model.

## RCBO follow-up

Run the following commands in a fresh checkout with the dependencies above.

```sh
python -m scripts.component_pilot --with-rcbo --epochs 36
python -m scripts.evaluate_component_review runs/components/panel_components.pt --inputs .datasets/component-pilot/inputs --fetch --save
python -m scripts.compare_breakers runs/components/panel_components.pt --fetch --out runs/components/breaker_review.json
```

The RCBO option includes the prior breaker and cable supplement plus 24 additional visually screened, provisionally labeled close-ups from the same source. The training set has 292 labeled photos, 24 backgrounds and 48 layouts. This changes both the training budget and the data, so the comparison cannot isolate the effect of either one. Validation selects the checkpoint. The 46 validation and 46 test photos retain their original assignments.

The last command scores a separate set of 16 breaker photos, four each for MCB, MCCB, RCBO and RCD. These were previously scored against runs 52155275200 and 52230201455. They remain regression checks and must stay outside training and checkpoint selection. The script checks the evaluation manifest digest and rejects reuse by path or content hash. In a populated cache, omit both instances of `--fetch` to repeat the checks offline. Check every prediction manually. Neither these product images nor the cable controls represent a field trial.

## Conflicting breaker labels

Panel YOLO now shows one amber **Check breaker type** region when different MCB, MCCB, RCBO or RCD labels cover almost exactly the same area. The details list each label and its own model score. No combined score is assigned. The saved suggestion uses the existing unknown component category and retains the original candidate boxes and scores in `breaker_candidates`.

This display rule runs after trained-class filtering and same-class suppression. Every pair in a group must have intersection over union of at least 0.80, a conservative heuristic for near-identical boxes. Partial overlaps, other component families and cable defect scans are unaffected. The rule cannot catch a single wrong prediction. Always verify the markings on the original photograph.

The separate breaker replay records `photos_with_conflicts` and per-photo `breaker_conflicts`. It scores all underlying detections before grouping. A correct RCBO and an incorrect RCD on the same target still count as one match and one extra detection. Compare those counts with earlier runs independently of the number of displayed regions.

## Second classifier for breaker crops

[Recorded results](breaker_refinement.json) show a gain of one match on validation and no change on either test set. Leave this experiment out of the desktop app and installer.

The experiment uses the frozen YOLO11n checkpoint from [run 52230201455](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52230201455). It fits a class-balanced ridge classifier on 134 labeled training crops from 130 photos (29 MCB, 26 MCCB, 51 RCBO and 28 RCD). Each crop is padded to 288 pixels square. The classifier uses pooled features from layers 4, 6, 8 and 10. Its margin is the difference between the two highest classifier scores. It is not a probability.

The detector still runs at 352 pixels and 35% confidence. The classifier can only relabel existing breaker boxes. It skips overlapping candidates already flagged for review. On 46 validation photos, allowing all four classes to change at zero margin corrected an MCB but lost an RCD. We then added a rule restricted to MCB and RCBO. It increased validation matches from 25 to 26. The selection uses the most validation matches, keeping the baseline on a tie. These validation results reflect rule selection.

| Evaluation | Baseline matches | Candidate matches | Extra detections in both | Misses in both |
| --- | ---: | ---: | ---: | ---: |
| Original test set | 25/46 | 25/46 | 13 | 21 |
| Separate breaker set | 8/16 | 8/16 | 4 | 8 |

Both versions flagged zero of 48 negative cable controls. On the original test set, 12 misses had no prediction, two had poor overlap and seven had an overlapping wrong label. On the separate set, three MCCBs and one RCBO had no prediction. The remaining four misses had wrong labels. The next detector experiment should address missing boxes, particularly on MCCBs. These previously inspected product images cannot establish field performance.

To reproduce, use the trusted checkpoint and its paired provenance file, the pilot dependencies above and a fresh output directory. Use `--fetch` only to prepare missing, permitted inputs. A verified local cache works offline.

```sh
python -m scripts.train_breaker_refiner path/to/panel_components.pt --inputs .datasets/breaker-refiner --output runs/breaker-refiner --fetch
python -m pytest -q tests/test_breaker_refiner.py tests/test_component_review.py
```

The script writes local research coefficients to `breaker_ridge.npz` and the comparison to `breaker_refinement.json`. The report includes counts before and after relabeling, validation alternatives and baseline miss reasons. Each wrong-label miss is attributed once to the highest-scoring overlapping box at IoU 0.50 or above. No images or trained coefficients are included in the repository.
