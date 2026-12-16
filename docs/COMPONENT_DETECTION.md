# Electrical cabinet component detection scope

## Goal

Detect and localize visible components throughout an electrical control cabinet, including devices mounted at different positions on DIN rails, door-mounted controls, wiring and cable-management hardware. Each detection should have a bounding box, class name and model confidence. Findings needing visual confirmation must be marked for review.

## Initial class taxonomy

The canonical machine-readable list is in desktop/services/component_catalog.py.

### Protection and switching
MCB, MCCB, RCBO, RCD/RCCB, isolator/disconnector, fuse holder, fuse, motor-protection circuit breaker, surge-protection device and changeover switch.

### Control and motor equipment
Contactor, thermal overload relay, control relay, interface relay, timer relay, safety relay, soft starter, variable-frequency drive (VFD) and motor starter.

### Automation and power
PLC, PLC I/O module, switch-mode power supply, control transformer and HMI.

### Termination and distribution
Terminal block, PE terminal block, neutral terminal block, distribution block, busbar and DIN rail.

### Wiring and cable management
Wire/conductor, cut or severed wire, damaged insulation, exposed conductor, possible heat/burn mark, wire marker/ferrule label, cable duct, cable gland, cable connector and earth bar.

Wire-condition labels describe visible appearance only. A photograph cannot prove electrical continuity, whether a conductor is electrically disconnected, or whether insulation is safe. They must always be treated as prompts for qualified human inspection.

### Panel controls and indication
Push button, emergency-stop button, selector switch, pilot/indicator lamp, panel meter and current transformer.

### Cabinet accessories
Cabinet fan, thermostat, heater and door interlock.

An unknown_component class is reserved for visible equipment the model cannot confidently identify. It is a request for human identification, not a guessed component name.

## Important distinction: detection versus identification

- A bounding box says where a visible object appears.
- A class label is a model prediction, not proof of the component's electrical function or rating.
- Similar-looking devices may need a close-up photograph, readable front label or reference document.
- A wire crossing another wire does not prove an electrical connection.
- Detecting a terminal block does not prove which conductor is connected to which terminal.
- A photograph cannot verify continuity, torque, internal contacts, live/dead state or electrical safety.

## Dataset required before reliable detection

A class catalog is not a trained detector. The team must collect representative cabinet photographs and annotate every visible instance with a bounding box and one canonical class name. Include:

- Different manufacturers, product families, sizes, colours and mounting orientations.
- Full-cabinet photographs and close-up crops.
- Components at the top, middle and bottom of the cabinet, including crowded DIN-rail rows.
- Occlusion, glare, shadows, blur, low light and partially hidden components.
- Negative/background examples and examples where the correct label is unknown_component.
- Multiple cabinets and sites split between train, validation and test sets; do not put near-duplicate photos of the same cabinet in different splits.

Do not train or report a class as supported if it has too few diverse labelled examples. Report per-class precision, recall and mAP, plus missed-component review on complete cabinet images.

## Annotation rules

1. Draw a tight box around each visible component body. Do not merge adjacent devices into one box.
2. Use a consistent rule for assemblies: label separately only when the component is a separately identifiable physical unit in the image.
3. For a multi-pole breaker, label the complete breaker as one instance, not each pole.
4. For a row of terminal blocks, annotate each distinct block if boundaries are visible; otherwise annotate the visible group and mark it for review until the policy is resolved.
5. Wires are long and overlapping. Use a separate segmentation/line-tracing task later if boxes are not useful; do not claim wire connectivity from bounding boxes.
6. If identity is visually ambiguous, use unknown_component or mark the annotation as difficult. Never guess based on position alone.

## Current implementation status

The canonical 51-class catalog, local Ultralytics inference adapter and desktop YOLO-first scan pipeline are implemented. PyTorch, TorchVision and Ultralytics are now required project dependencies and are installed by the source launcher and bundled by the Windows installer. YOLO class IDs are checked against the canonical class order before inference to prevent incorrectly labelled boxes. However, the repository still does not include the trained `models/panel_components.pt` checkpoint or a labelled cabinet-photo dataset. Therefore installing the required modules fixes the missing-runtime problem but does not by itself enable actual electrical-component or wire-defect detections. A project-trained checkpoint and held-out validation are still required. Grounding DINO remains an optional fallback.


## Recommended first training pilot

Do not try to train all 51 classes at the beginning. Start with the eight-class starter file `examples/panel_components_pilot.yaml`:

- mcb
- mccb
- contactor
- terminal_block
- plc
- wire
- damaged_wire
- exposed_conductor

The trainer accepts any non-empty subset of the supported catalog, validates unique class names and checks that the checkpoint uses the same class-ID order stored in its weights. This makes it possible to expand the model gradually without pretending that untrained classes are supported.

For a first experiment, collect and annotate enough varied examples for each selected class, then split by physical cabinet/site into train and validation sets. Do not treat a tiny dataset as production-ready. Keep cut/damaged/exposed wire predictions marked for qualified human review; a visual model cannot determine electrical continuity or safety.

Example command (after creating the dataset and obtaining a locally licensed pretrained YOLO checkpoint):

```powershell
python scripts/train_component_detector.py --data examples/panel_components_pilot.yaml --model "C:\Models\yolo11n.pt" --epochs 100 --imgsz 640 --batch 2 --device cpu
```

The output checkpoint is `models/panel_components.pt`. The application will detect only the classes included in that trained checkpoint; it must not claim that other catalog classes were checked.
