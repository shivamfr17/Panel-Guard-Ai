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

Open **Components** and select **Detect components**, or use **Wire findings** and select **Scan for visible damage**. Both save the same review, including component boxes and possible cut wires, damaged insulation, exposed conductors and burn marks. Grounding DINO is the default. It searches separately for damage. Empty results do not establish safety.

The private runtime includes Ultralytics. To select **Panel YOLO**, supply a trusted trained checkpoint at `models/panel_components.pt` under the app or project folder, or set `PANEL_GUARD_YOLO_MODEL` to its absolute path before launching. Only use trusted checkpoints because loading a .pt file can execute code. The detector checks the 51-class order before prediction. No trained panel checkpoint or validated defect dataset is included.

## Reviewing model output

Grounding DINO phrases use the full catalog description when available. For example, a PLC I/O module keeps its module label. A phrase that names multiple independent classes, such as MCB or RCBO, goes to manual identification.

For a custom YOLO file such as breakers.pt, place breakers.provenance.json beside it. This file takes priority over the legacy panel_components.provenance.json in the same directory. The app checks the trained_classes list against the catalog and compares the weights with the recorded SHA-256 when present. If the metadata is malformed or the digest differs, restore the matching model and metadata before scanning. The bundled checkpoint covers fuse candidates only. Correct label mapping does not establish field accuracy.
