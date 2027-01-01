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

## Retrying an empty close-up scan

[Comparison report](empty_retry.json) for the frozen [research checkpoint](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52230201455). The regular desktop app and installer do not run this retry.

The first pass uses 352 pixels, a 35% threshold and the trained class list. If any proposal remains after filtering, leave the entire result alone. Otherwise try a different size, or add a white border of one eighth of the image dimensions on each side at 352 pixels. Keep at most the highest-scoring eligible proposal. This limit is specific to the single-target close-up benchmark. It would be inappropriate for a full cabinet.

On the 46 validation photos, compare no retry with 320, 448, 512, 640 and padded views at 35% and 55%. Choose the highest micro F1, breaking ties by fewer extra detections and then preferring no retry. The 448-pixel retry at 35% increased validation matches from 25 to 28 while extra detections stayed at 11. Only that choice ran on the regression sets.

| Check | Empty first scans | Second-pass matches | Second-pass extras | Final matches | Final extras |
| --- | ---: | ---: | ---: | ---: | ---: |
| 46 component photos | 12 | 1 | 3 | 26 | 16 |
| 16 additional breaker photos | 4 | 1 | 1 | 9 | 5 |
| 48 negative cable controls | 48 | 0 | 0 | 0 | 0 |

The extra matches were an HMI and an MCCB. The incorrect suggestions were a thermal overload relay for a contactor, MCB for an RCBO, PLC for a drive and power supply for an MCCB. Four of the six new suggestions were wrong. Keep the retry experimental. These small, previously inspected checks cannot establish field performance.

To repeat the experiment with the checkpoint and paired provenance file, use the pilot dependencies and run the following commands from the project root. Omit `--fetch` when the verified inputs are cached. Use fresh output paths.

```sh
python -m pytest -q tests/test_empty_retry.py
python -m scripts.evaluate_empty_retry path/to/panel_components.pt --inputs .datasets/component-review/inputs --fetch --out runs/empty_retry.json --review-dir runs/private-retry
```

The optional review directory contains local side-by-side PNGs for added suggestions. The left panel shows the reference in purple or an unmarked negative. The right panel shows the retry in amber. Keep those images private and out of source control. Omit `--review-dir` to write only the JSON report.

## Checking whether a second view confirms a retry

[Recorded comparison](retry_agreement.json) uses the same frozen checkpoint and 35% confidence threshold. The original 352-pixel scan is unchanged. Only an empty scan can trigger a 448-pixel retry. Only when that retry returns a proposal does the script check another view. The top labels must agree and the boxes must overlap at IoU 0.55 or higher. This measures consistency within the same model. Both predictions can be wrong.

On the 46 validation photos, a 512-pixel view retained all three extra matches and had the best micro F1 among the confirmation options. The script locks this choice before testing. It checks the original scan and single retry against the previous report, including the identities and labels of added suggestions. The frozen settings also run on the original files with the same orientation and RGB conversion as the desktop detector. These repeat observations do not increase the number of independent test photos.

| Prepared photos | Original matches / extras | Retry matches / extras | With confirmation |
| --- | ---: | ---: | ---: |
| 46 component photos | 25 / 13 | 26 / 16 | 26 / 16 |
| 16 separate breakers | 8 / 4 | 9 / 5 | 8 / 4 |

The confirmation kept the HMI match and all three wrong labels on the prepared component photos. It filtered a power supply prediction on an MCCB and also rejected the one extra correct MCCB. The 48 cable controls produced zero alerts with all three settings. The app keeps its existing detector.

| Original files | First scan matches / extras | Retry matches / extras | With confirmation |
| --- | ---: | ---: | ---: |
| 46 component photos | 27 / 12 | 28 / 15 | 28 / 14 |
| 16 separate breakers | 8 / 5 | 8 / 6 | 8 / 5 |

On original files the extra view removed two false suggestions across the two sets. Compared with the first scan, the remaining additions were one correct HMI and two errors. Both sizes mistook a contactor for a thermal overload relay and an RCBO for an MCB. The benefit was too small to recommend automatic retries. These results measure model inference on the original files, without a physical phone or Windows installer test.

To reproduce, use the same research checkpoint and paired report as the empty-scan experiment. Use a new output path and add `--fetch` only if the permitted photos are missing from the verified cache.

```sh
python -m pytest -q tests/test_retry_agreement.py tests/test_empty_retry.py
python -m scripts.evaluate_retry_agreement path/to/panel_components.pt --inputs .datasets/component-review/inputs --out runs/retry_agreement.json
```

## Installed breaker evaluation

The [cabinet manifest](../examples/cabinet_holdout.json) reserves seven Wikimedia Commons photos for evaluation only. Each entry records the original page, author, license, download URL and SHA-256. The repository contains annotations and numerical results only. All boxes and view regions are in EXIF-oriented original image pixels, in left, top, right, bottom order. Device labels are provisional visual readings. They have not been verified by an independent inspector.

There are four positive views and four negative views for MCB, RCBO and MCCB only. One source photo contributes two disjoint views. Its two breaker rows supply 29 of 38 targets. Repeated devices on a single rail are correlated examples. The [Schneider DPN N Vigi range](https://www.se.com/in/en/product-range/1082-dpn-n-vigi-rcbo/) supports the RCBO interpretation of the upper row. The lower row includes two partly obscured units. The other three positives show an ABB and Schneider rail and two individual installed MCCBs. The controls show automation modules, switches and indicators, wiring and a meter. Other model classes are reported separately without scoring.

The frozen experimental checkpoint from [run 52230201455](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52230201455) uses the existing 352-pixel input and 0.35 confidence threshold. For each view, compare its single scan with the same predictions plus overlapping square tiles whose side is one quarter of the longer image edge. Tile positions cover both edges with roughly 50% overlap. Drop boxes touching internal tile edges, restore view coordinates, then suppress same-class duplicates at 0.55 IoU. Each prediction can match one unused target of the same class at a minimum IoU of 0.50. The reported best overlap is diagnostic. Scoring uses the original floating-point coordinates.

| Method | MCB | RCBO | MCCB | Extra target-class boxes | Misses | Control views with target-class alerts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single scan | 0/25 | 0/11 | 1/2 | 1 | 37 | 0/4 |
| Single scan plus 294 tiles | 0/25 | 0/11 | 1/2 | 2 | 37 | 0/4 |

The [recorded results](cabinet_holdout_results.json) show that the Fuji MCCB label was correct but the box was oversized (0.4981 IoU). The additional MCB box spanned adjacent breakers and overlapped its best individual target by only 0.2076. The extra processing found no additional individual devices. Keep tiling disabled in the app. Treat these images as regression checks after this first evaluation. Do not train on them or choose thresholds from their results.

For a replay, use the Python environment described above and the frozen checkpoint with its matching provenance JSON. The first command fetches the original photos into a private cache. Omit `--fetch` to use an existing cache offline. If a source limits downloads, wait and reuse the verified files already present. Each cache filename is the original file's SHA-256 without an extension. Use a new report filename for each run.

```sh
python -m scripts.evaluate_cabinet_holdout runs/components/panel_components.pt --fetch --out runs/cabinet-check.json
python -m pytest tests/test_cabinet_holdout.py
```

## Training on rows of adjacent breakers

The row experiment fine-tunes YOLO11n from the frozen [component research checkpoint](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52230201455). It preserves the 51 output indices and evaluates only MCB, MCCB, RCBO and RCD suggestions. The other component classes could regress during this focused training. Keep the specialist private and outside the installed model directory.

The input list contains 130 existing breaker training photos, 24 existing training-only cable backgrounds and 96 generated layouts. Each layout places a mix of individual devices and repeated groups in one to three rows. Every device gets its own bounding box. This produces 1,187 additional training boxes from existing crops. The layouts are synthetic and count as no new real-world photos. None of the seven cabinet photos contributes pixels to training.

The run uses seed 4429, 352-pixel inputs, batch size eight, ten epochs of AdamW and a frozen first ten layers. YOLO selects the checkpoint against the ten breaker photos in the original validation split. Those ten are also part of the 46-image validation review. Neither the test images nor the separate cabinet evaluation select the checkpoint.

Use the same Python environment as the other pilot experiments. Keep the baseline checkpoint and its adjacent provenance JSON together. Start from a new private trial folder. Add `--fetch` only when first preparing missing inputs, subject to the source terms. By default both commands work from the local caches.

```sh
python -m scripts.train_breaker_rows runs/components/panel_components.pt --out runs/rows
python -m scripts.evaluate_breaker_rows runs/components/panel_components.pt runs/rows --out runs/rows-comparison.json
python -m pytest tests/test_breaker_rows.py tests/test_cabinet_holdout.py
```

The training cache and output folder can contain third-party photos, model data and local paths. Exclude them from version control and installer staging. The cable backgrounds are limited to noncommercial research. Use the separate evaluation report to compare scores without redistributing those files.

### Reading the comparison

The close-up test counts predictions for the four breaker labels only. Photos of other equipment act as negatives for these four labels. A wrong breaker type counts as both an extra detection and a miss. Original files and prepared JPEGs cover the same subjects, so keep their results separate. The cabinet comparison retains the original three-class scope, four negative views, fixed grid and overlap rule. It uses the previously recorded baseline. This is a regression check after the earlier evaluation.

### Including the other component classes

The [four-class run](breaker_rows_results.json) improved the prepared component set from seven to nine matched breaker targets out of ten. It also produced 12 extra breaker boxes, compared with four before. Eight of 36 non-breaker test photos received a breaker suggestion. On the separate 16-photo set, the specialist matched seven with eight extras. The frozen model matched eight with four extras. Both installed MCCBs matched during the single scan, but none of the 36 devices on the two crowded panels matched. Tiling the specialist added eight extra target-class boxes.

A second experiment starts again from the same frozen checkpoint. It includes the 162 original training photos of the other 16 component classes to test whether that reduces confusion with other equipment. It uses the same 96 layouts and 24 backgrounds, with 292 real component training photos in total. Checkpoint selection uses all 46 original validation photos in this variant, so the two training curves cover different populations. Compare the models on the same regression sets. The 20-class results are under `all_components` in the comparison report.

```sh
python -m scripts.train_breaker_rows runs/components/panel_components.pt --with-components --out runs/rows-mixed
python -m scripts.evaluate_breaker_rows runs/components/panel_components.pt runs/rows-mixed --out runs/rows-mixed-comparison.json
```

The [20-class comparison](breaker_mixed_results.json) uses the epoch 4 validation checkpoint. All 96 synthetic images and labels were byte-identical between the two training runs. Counting breaker suggestions on other equipment, the mixed model alerted on zero of the 36 prepared non-breaker test photos. The four-class version alerted on eight. This improvement did not carry over to the separate 16-breaker set.

| Evaluation at 0.35 confidence | Frozen pilot matches / extras | Mixed model matches / extras |
| --- | ---: | ---: |
| 46 prepared test photos, all classes | 25 / 13 | 28 / 18 |
| Original files for the same 46 | 27 / 12 | 29 / 19 |
| 16 additional breakers, all classes | 8 / 4 | 5 / 9 |
| Original files for the same 16 | 8 / 5 | 5 / 8 |
| 38 installed devices, single scan, three classes | 1 / 1 | 1 / 1 |
| 38 installed devices, with tiles, three classes | 1 / 2 | 1 / 2 |
| 48 cable controls, all classes | 0 / 0 | 0 / 0 |

### Validation threshold check

Both 20-class models are compared on the same 46 prepared validation photos. For each model, choose the confidence cutoff with the highest micro F1 from 0.35 through 0.80 in increments of 0.05. Ties favour more matches and then a lower cutoff. Freeze both choices before scoring the evaluation images. The sweep filters saved predictions for each photo, which avoids running the model ten times. The original regression sets have already been examined, so this check does not estimate independent field accuracy.

```sh
python -m scripts.calibrate_breaker_rows runs/components/panel_components.pt runs/rows-mixed --out runs/thresholds.json
```

The [confidence sweep](breaker_thresholds.json) chose 0.60 for the frozen checkpoint and retained 0.35 for the mixed model. With the higher cutoff, the frozen model produced six extra boxes instead of 13 on the 46 prepared test photos but lost five matches (25 down to 20). On the 16 additional breaker photos it produced one extra box instead of four and lost two matches (eight down to six). The installed-device results stayed at one of 38. A higher confidence cutoff alone cannot recover missing boxes.

**Decision.** Retain the existing default installation and do not promote either experiment. The next training dataset should include separately labeled real rows of adjacent devices, with single-pole breakers and RCBO markings visible. Keep entire cabinets, including related crops and camera angles, in one split. Reserve new cabinets for an independent final check. The current cabinet photos remain evaluation-only.

### Adding real mounted breaker rows

The [mounted breaker manifest](../examples/mounted_breakers.json) attributes eight more Wikimedia Commons photos and records the oriented pixel coordinates, SHA-256 digests, physical cabinet groups and splits. The original cabinet manifest, pilot splits and checkpoints stay fixed. Only the coordinates and source metadata are included. Follow each source license. Keep the research cache, derived images and weights private.

The four-class experiment adds five training photos to the original specialist run. Four show groups of breakers. The fifth contributes a negative region with copper bars and wiring. Seven non-overlapping regions contain **39 provisional labels** across the five photos. There are 35 MCBs, three MCCBs and one RCCB labeled `rcd`. A common handle linking three poles counts as one device. No new mounted RCBO is labeled in this training set.

Each region contributes the original crop and seven deterministic variations of brightness, contrast and surrounding context. The 56 training inputs share five source photographs. The remaining 250 training inputs and ten validation photos follow the first specialist run. The comparison uses the original 10 epochs, validation checkpoint selection, 352-pixel inference, 0.35 confidence and 0.50 match IoU. The extra inputs increase the number of optimization steps per epoch.

The three new test images stay separate from the 38-device regression set. They show one meter box with four MCBs, a fuse board with residual-current switches and closed metal doors. Only MCB, RCBO and MCCB detections count in these cabinet comparisons. An RCD suggestion on the fuse board is outside that scope. These photos cannot establish field accuracy. Check each new cabinet and its alternate views manually before extending the manifest. The loader rejects existing file digests, cross-split group IDs, reused source pages and two known alternate views of the original holdout.

Run from the project root after preparing the frozen checkpoint and the first four-class experiment described above. The optional `--row-reference` comparison loads the earlier four-class run for the three new test photos only. Use `--fetch` for initial caching and omit it to run offline.

```sh
python -m scripts.train_breaker_rows runs/components/panel_components.pt --mounted --fetch --out runs/rows-mounted
python -m scripts.evaluate_breaker_rows runs/components/panel_components.pt runs/rows-mounted --row-reference runs/rows --fetch --out runs/mounted-comparison.json
```

#### Measured results with real rows

[Recorded scores and cabinet coordinates](mounted_breaker_results.json) use the epoch 4 validation checkpoint. The table counts matching boxes followed by extra boxes. Only the four breaker classes are scored on close-ups. Cabinet rows use the three-class scope described above. Each column uses the same photos.

| Evaluation | Frozen pilot | Specialist with synthetic rows | Specialist with real and synthetic rows |
| --- | ---: | ---: | ---: |
| 10 breaker targets among 46 prepared photos | 7 / 4 | 9 / 12 | 8 / 12 |
| 16 additional breaker photos | 8 / 4 | 7 / 8 | 9 / 6 |
| 38 installed devices, single scan | 1 / 1 | 2 / 0 | 2 / 6 |
| 38 installed devices, with tiles | 1 / 2 | 2 / 8 | 5 / 19 |
| 4 new meter-box devices and two negative views, single scan | 0 / 1 | 0 / 2 | 0 / 3 |
| Same new views with tiles | 0 / 1 | 0 / 3 | 0 / 6 |

Every model missed all four breakers on the new meter box. The new specialist found both MCCBs in a single scan. The three additional MCB matches with tiles were all on the same crowded panel. All 11 installed RCBOs were missed. On the original four negative regions the new specialist alerted on two in a single scan and three with tiles. It also flagged eight of 36 prepared non-breaker photos and none of the 48 cable controls. A higher count of matches on the 16-breaker set does not establish a field improvement.

**Keep this checkpoint private and tiling disabled in the app.** Prioritize independently sourced rows of marked RCBOs, varied single-pole devices and hard negatives such as meters, automation equipment and closed cabinets. Reserve fresh physical cabinets for evaluation. Do not move the new test crops into training or tune thresholds on them.

### Checking a second image size on mounted breakers

[Confirmation results](mounted_confirmation.json) compare the frozen mounted specialist with a second pass on the same crop. The checkpoint, 0.35 confidence and test splits are unchanged. This reuses the 448-pixel pass and 0.55 overlap rule from the earlier retry experiment. Here the second pass runs only when the 352-pixel scan finds a candidate. Each higher-resolution box may support one box of the same class, in descending first-pass confidence order. Confirmations keep the original coordinates. Tile duplicates are suppressed before filtering. Matching against reference labels still requires 0.50 IoU.

| Test | First pass matches / extras | Supported matches / extras |
| --- | ---: | ---: |
| 10 breaker targets in 46 validation photos | 7 / 13 | 7 / 5 |
| 10 breaker targets in 46 test photos | 8 / 12 | 6 / 8 |
| 16 additional breakers | 9 / 6 | 8 / 3 |
| 48 cable controls | 0 / 0 | 0 / 0 |
| 38 installed targets, single scan | 2 / 6 | 1 / 2 |
| Same 38 with tiles | 5 / 19 | 2 / 4 |
| Additional meter box and controls, single scan | 0 / 3 | 0 / 2 |
| Same additional views with tiles | 0 / 6 | 0 / 4 |

The original cabinet comparison needed 37 additional inferences for 302 full views and tiles. The filter lost two MCBs and one MCCB. It retained false detections on both additional negative views with tiling. Agreement across sizes is insufficient to identify a breaker. Leave this filter out of the app and use the overlays to review failures. These previously examined images are regression cases.

With the existing caches, reproduce the comparison using the private mounted checkpoint. To review the saved decisions without loading a model, run only the second command. Use a new output folder and keep generated images private.

```sh
python -m scripts.evaluate_mounted_confirmation runs/rows-mounted/fit/weights/best.pt --out runs/confirmation.json
python -m scripts.review_mounted_confirmation --out runs/confirmation-review
```

Each view gets three aligned images. Purple marks in `reference.png` show provisional labels. Blue marks in `supported.png` and amber marks in `rejected.png` share prediction numbers from [the original comparison](mounted_breaker_results.json). The decision arrays follow that file's prediction order. Use `--mode single` to inspect full-view predictions alone. Do not train on these views.

### Continuing the mounted model with single-pole DIN breakers

This experiment keeps the prior [mounted checkpoint](mounted_breaker_results.json) and all earlier splits fixed. The [DIN manifest](../examples/din_transfer.json) records nine additional Wikimedia Commons originals, their authors, source pages, license links, file hashes and provisional image coordinates. The training and evaluation scripts use oriented images. Preserve attribution and follow each license. Raw photos, cropped layouts and research weights stay private.

Six of the new training photos provide 11 additional MCB annotations. Each linked multipole handle counts as one device. A separate meter-only region provides a negative training example. The companion view of the Acti9 pair is excluded. The two new evaluation images come from other physical installations and other photographers. One shows a row of 13 labeled single-pole devices at an angle, and the other contributes a meter-only negative view. Several devices in one row share visual cues. They cannot establish performance across 13 independent installations.

The new experiment uses the earlier 306 training inputs plus 56 crop and exposure variants from the seven new training sources. Another 72 generated rows arrange narrow breaker crops on two training backgrounds, adding 1,086 synthetic boxes. Repeating a crop does not add an independent observation. The resulting 434 training images contain no new mounted RCBO labels.

The eight-epoch run starts from the previous mounted weights, freezes the first ten layers and selects a checkpoint on the unchanged ten-image product validation split. It uses seed 8039, 352 px, batch 8 and AdamW with an initial learning rate of 0.0005. The held-out comparison uses the same 0.35 confidence and 0.50 match IoU as the previous run. Each truth can match only once. Cabinet metrics cover MCB, RCBO and MCCB. The separate close-up metrics also cover RCD.

The 80% diagnostic requires both precision and recall of at least 0.80 for each of the three cabinet classes, using unrounded counts. A missing class cannot satisfy the diagnostic. Precision is undefined when there are no predictions. Recall is undefined when there are no targets. A small validation set or a single successful diagnostic cannot certify field performance. Single scans and scans combined with tiles are separate comparisons.

#### Offline reproduction

Use the existing private mounted trial and input caches. A first retrieval of the new source files requires `--fetch` on both training and evaluation commands. The optional audit requires the complete source cache from earlier experiments, including the other product classes. It excludes generated variants and counts each original once. It checks the file digest and compares oriented RGB content scaled to fit 896 px. Manually check alternate angles and near duplicates as well.

```sh
python -m scripts.train_din_transfer runs/rows-mounted/fit/weights/best.pt --out runs/din-transfer
python -m scripts.evaluate_din_transfer runs/rows-mounted/fit/weights/best.pt runs/din-transfer --out runs/din-transfer-results.json
python -m scripts.audit_din_sources
```

The source audit found 496 distinct normalized images across the source manifests, with 328 training, 46 validation and 122 test originals. Those counts cover the full lineage, including the original multiclass work. The evaluator reuses the recorded parent predictions for the previously scored sets and runs both checkpoints on the new views.

#### Whole photos and tiled scans

[352 px comparison](din_transfer_results.json) and [640 px whole-photo comparison](din_whole_results.json) record the matching counts, per-class results, negative views and detected coordinates. The 640 px check is an exploratory follow-up after examining the 352 px result. It runs both models on the full image without changing the confidence threshold or applying tiles. To reproduce it, use the evaluation command above with `--whole` and a separate output file. All of these cases are now regression examples. Keep them out of training and threshold selection.

Each pair below lists matches / extra boxes. Only the four breaker labels are scored in the close-up rows. For previous cabinet sets at 352 px the parent results come from the earlier fixed report.

| Test | Parent 352 | Candidate 352 | Parent 640 | Candidate 640 |
| --- | ---: | ---: | ---: | ---: |
| 10 targets among 46 validation photos | 7 / 13 | 7 / 10 | 5 / 23 | 5 / 11 |
| 10 targets among 46 test photos | 8 / 12 | 6 / 27 | 4 / 17 | 1 / 30 |
| 16 additional breaker photos | 9 / 6 | 8 / 8 | 9 / 12 | 6 / 9 |
| 48 cable controls | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| 38 installed targets | 2 / 6 | 4 / 2 | 12 / 4 | 18 / 5 |
| 4 meter-box devices and controls | 0 / 3 | 0 / 5 | 0 / 5 | 0 / 5 |
| 13 oblique devices and meter control | 0 / 1 | 0 / 2 | 0 / 2 | 0 / 2 |
| All 55 installed targets | 2 / 10 | 4 / 9 | 12 / 11 | 18 / 12 |
| MCB | 0 / 2 | 2 / 2 | 11 / 4 | 18 / 4 |
| MCCB | 2 / 7 | 2 / 7 | 1 / 7 | 0 / 8 |
| RCBO | 0 / 1 | 0 / 0 | 0 / 0 | 0 / 0 |
| Cabinet precision | 16.7% | 30.8% | 52.2% | 60.0% |
| Cabinet recall | 3.6% | 7.3% | 21.8% | 32.7% |
| Cabinet negative views with alerts | 4 of 7 | 2 of 7 | 3 of 7 | 4 of 7 |

The 640 px candidate matched 18 of 42 MCBs with four extra MCB boxes (81.8% MCB precision and 42.9% MCB recall). Sixteen matches came from a single view. It missed both MCCBs and all 11 RCBOs. It found none of the devices in the newly reserved oblique row. The 640 px model comparison is exploratory, and the higher resolution also reduced close-up performance. The validation mAP50 of 0.912 on ten close-ups cannot be interpreted as cabinet accuracy.

Tiling at 352 px raised matches on the 55 installed targets from five for the parent to six for the candidate, but extra boxes rose from 33 to 238. One ABB image accounted for 219 of the candidate's false positives. No model or resolution reached the per-class diagnostic. Keep this trial private and keep the default detector and scan settings unchanged.

**Next evaluation.** Prioritize independently sourced, legibly marked RCBO and MCCB rows, oblique cabinets and negative examples of meters and industrial controllers. Reserve new physical cabinets for validation and testing before any further model selection. Compare a training run with fewer repeated crops against the same starting checkpoint to test whether repetition contributes to false positives.

### Real-photo RCBO follow-up · exploratory run

The selected DIN checkpoint, `977cfc55`, was fine-tuned for five epochs at 352 px on 154 original training photos and backgrounds plus 80 variants of 20 real regions from 18 photos. This stage generated no synthetic rows. Twelve new RCBO annotations included ten units from one rack. They represent only a few distinct appearances. Six new training sources and six new test sources brought the normalized source audit to 508 distinct images across all pilots (334 training, 46 validation, 128 test). The validation mAP50 of 0.810 was measured on only ten product images.

The original 55 installed targets and seven negative views were supplemented by 13 installed targets and three negative views on five more photos. One separate new product close-up was excluded from cabinet totals. Both checkpoints used confidence 0.35, same-class matching at IoU 0.50 and no tiles. Dual input uses 352 px for MCCB and 640 px for MCB and RCBO. Mirror confirmation requires one-to-one same-class agreement with the flipped image at IoU 0.55. These exploratory approaches were informed by earlier results on the 55 devices.

| Method on 68 devices | DIN matches / extra / missed | RCBO trial matches / extra / missed |
| --- | ---: | ---: |
| 352 px | 5 / 10 / 63 | 13 / 28 / 55 |
| 640 px | 18 / 12 / 50 | 20 / 15 / 48 |
| Dual input | 20 / 12 / 48 | 20 / 19 / 48 |
| Dual input with mirror confirmation | 16 / 5 / 52 | 15 / 11 / 53 |

At 640 px the trial found two more devices and added three false detections. Precision fell from 60.0% to 57.1% and recall rose from 26.5% to 29.4%. The private experimental checkpoint SHA-256 is `7b2bce5299dc79348bc5f89cd3434ad6f27feb48551a6c7cc59dae7325bb11bd`. Do not install it by default or use the close-up score to describe cabinet performance.

Only the checkpoint, training metadata, validation curve and aggregate console counts survived workspace cleanup. Per-view predictions and the additional source manifest were lost before the independent replay. Treat this entry as an experiment log. Recover and verify the manifest against its recorded digest before reproducing this comparison. Reserve the rack, DPN Vigi station, Rankweil board, mounted Schneider NSX 630, meter and controls from further split changes. Keep the earlier committed DIN evaluation as the reproducible baseline.

### Offline replay of the 55 archived cabinet targets

Run `python -m scripts.replay_breaker_scales` from the repository root. The script reads the two pinned DIN reports, verifies that the rounded whole-view predictions reproduce their original scores and compares the fixed dual input rule described above. It needs no model weights, photographs, downloads or GPU. This is an exploratory replay of the earlier 12 photographs with 13 views. It cannot reconstruct the later 68-target experiment.

| Input | Matches | Extra boxes | Misses | Negative views with alerts |
| --- | ---: | ---: | ---: | ---: |
| 352 px | 4 | 9 | 51 | 2 of 7 |
| 640 px | 18 | 12 | 37 | 4 of 7 |
| 352 px MCCB and 640 px MCB/RCBO | 20 | 11 | 35 | 2 of 7 |

The dual rule yielded 64.5% precision and 36.4% recall. Sixteen matches came from a single two-row view. The oblique view had zero matches across 13 devices. All 11 RCBO targets came from the same view and lacked a predicted breaker box with IoU of at least 0.50 at the recorded confidence threshold. The overlap diagnostic includes competing labels and is separate from one-to-one scoring.

Prioritize independently sourced, labeled oblique rail and installed RCBO training photographs. Keep these evaluation views reserved. The two MCCB matches also came with seven extra MCCB boxes. The default scan mode remains unchanged.
