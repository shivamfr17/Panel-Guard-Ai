# Local AI model files

This directory can contain locally supplied model weights.

`panel_components.pt` must be an Ultralytics YOLO checkpoint trained for the
canonical taxonomy in `desktop/services/component_catalog.py`. The application
rejects checkpoints whose class map does not match exactly.

Do not copy unverified or non-commercial weights into the installer. The build
bundles a checkpoint only when `PANEL_GUARD_YOLO_MODEL` explicitly points to a
trusted `.pt` file or `models/panel_components.pt` exists. No source code or
automated test may create fake detections.

## Supplied MCB/fuse pilot

`panel_components.pt` is the validated MCB+fuse pilot supplied in
`PanelGuard-MCB-Fuse.zip`. Its SHA-256 and evaluation limits are recorded in
`panel_components.provenance.json`.

The pilot trained only MCB and fuse classes. It reports candidate boxes with
pilot precision/recall only. It is not a safety detector and must not be used
to claim that a component is absent, faulty, disconnected or safe.
