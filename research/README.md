# Cable defect preview

[Download PanelGuard-Cable-Preview-640.zip](https://github.com/shivamfr17/Panel-Guard-Ai/raw/refs/heads/development/showcase-ready/research/PanelGuard-Cable-Preview-640.zip)

This experimental YOLO11n model is for noncommercial research on close-up cable photographs. It cannot verify a cabinet or establish electrical safety. The regular installer does not load this pilot automatically.

## Open on Windows

1. Close Panel Guard AI. Use a recent installation with the embedded cable worker.
2. Extract the complete ZIP. Keep `cable_pilot.pt` beside `Start cable preview.cmd`.
3. Open `Start cable preview.cmd`. It verifies the model checksum and starts one preview session.
4. Choose a close-up photograph and open **Defect detection**. Review every suggestion against the original image. An empty result can still mean missed damage.

Only load trusted checkpoints. The regular Panel Guard shortcut keeps its original configuration.

## Desktop comparison

Both checkpoints were evaluated at 640 px and 35% confidence. A match required the correct class and a one-to-one overlap of at least 0.50 IoU.

| Training | Correct regions | Extra regions | Missed regions | Normal photos flagged |
| --- | ---: | ---: | ---: | ---: |
| 24 epochs at 320 px | 3 | 44 | 22 | 2 of 7 |
| 24 more epochs at 640 px | 7 | 7 | 18 | 1 of 7 |

The 23 test photos contain 25 labelled regions and only two positive photos per category. The holdout was examined twice. These results are exploratory. The ZIP contains both evaluation reports, the split manifest and the refined checkpoint. No source photographs or masks are included. The separate component model remains a fuse-only pilot.

See [training steps and data credits](../docs/DEFECT_TRAINING.md), [fine-tuning run](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52068680922) and [desktop evaluation](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52069347457). The ZIP here includes the corrected launcher tested in [Windows CI](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52069654920).

## SHA-256

- ZIP `9020c170deea0bb2bc59f7c9ae43b03aebb7352ebf850d34fc0cb4c2a054c92c`
- Model `c78ed7f7618fa9c3680d049828de899bf28a45f30ae6d1f302037a50e7076225`
