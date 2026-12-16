# Panel Guard AI — Industrial Desktop UI Design System

This document is the implementation reference for the PySide6 desktop application. The intent is a precision inspection workbench for engineering and shop-floor use: high-contrast, compact, evidence-led and predictable. The supplied photo-first PDF defines the New inspection information architecture; the result is one long workspace rather than separate feature pages.

## 1. Design principles

- **Evidence first:** photographs, measurements, extracted labels and inspection status take priority over decoration.
- **One continuous workflow:** the New inspection screen keeps upload, OCR, defect availability, reference materials, supporting checks, results and reporting in one scrollable evidence-led workspace.
- **Local and inspectable:** show which local engine is ready and where an analysis came from.
- **Conservative status language:** a machine suggestion is a prompt for human review, not an electrical-safety conclusion.
- **Dense but readable:** fit useful information into a desktop viewport without excessive cards, oversized hero text or long explanatory paragraphs.

## 2. Colour tokens

| Token | Value | Use |
| --- | --- | --- |
| `sidebar` | `#0F172A` | Navigation rail |
| `canvas` | `#F1F5F9` | Main workspace background |
| `surface` | `#FFFFFF` | Cards, tables, dialogs and image workspaces |
| `border` | `#CBD5E1` | Card outlines, table rules and control borders |
| `text-primary` | `#111827` | Main labels and values |
| `text-secondary` | `#64748B` | Hints, timestamps and secondary information |
| `industrial-teal` | `#0D9488` | Primary action only |
| `ready` | `#166534` / `#DCFCE7` | Ready, pass or complete status |
| `warning` | `#92400E` / `#FEF3C7` | In progress, needs review or unavailable optional model |
| `error` | `#991B1B` / `#FEE2E2` | Failed check or confirmed software error |
| `neutral` | `#475569` / `#F1F5F9` | Not checked, optional or informational |

Use status colours only on status badges and relevant diagnostics. Do not use green, amber or red as general decoration. Teal is reserved for the primary action in a given screen; secondary actions are white with a slate border.

## 3. Typography

| Content | Typography |
| --- | --- |
| Page title | Segoe UI Variable / Segoe UI, 19 pt, semibold/bold |
| Panel heading | Segoe UI, 10.5–11 pt, bold |
| Body / control labels | Segoe UI, 9.5–10 pt |
| Hints | Segoe UI, 8.5–9 pt, secondary text |
| IDs, timestamps, coordinates, OCR confidence, hardware details | Cascadia Mono / Consolas, 8.5–9 pt |

Keep inspection identifiers and numeric evidence aligned consistently. Do not use monospace for paragraph text.

## 4. Spacing, borders and controls

- Base spacing: 4 px increments; common layout gaps are 6, 8, 10 and 12 px.
- Cards: white fill, 1 px `#CBD5E1` outline, 4–6 px radius, no heavy shadow.
- Inputs: white fill, 1 px border, 4 px radius, 28–32 px minimum height.
- Main toolbar buttons: 32–36 px high; one teal primary action, remaining actions outlined.
- Tables: fixed-height compact header, subtle row separators, alternating white / `#F8FAFC` rows, selected row pale teal.
- Status pills: small uppercase labels, 4 px radius, semantic foreground/background pair; never use colour alone without status text.
- Images: preserve the original file. Draw overlays on derived copies only. Keep image zoom independent from the text/table pane.
- Resizing: use splitters and scroll areas; avoid page-wide horizontal scrolling at the 980 × 640 minimum window.

## 5. Global shell

```text
┌───────────────┬────────────────────────────────────────────────────────────────┐
│ NAVIGATION    │ PG  Panel Guard AI    WORKSPACE / CURRENT PAGE    [Search…]     │
│               ├────────────────────────────────────────────────────────────────┤
│ Dashboard     │                                                                │
│ New inspection│                         CURRENT PAGE                           │
│ History       │                                                                │
│ Settings      │                                                                │
│               │                                                                │
├───────────────┴────────────────────────────────────────────────────────────────┤
│ ENGINE · READY   CPU · n CORES   GPU · DETECTED / CPU FALLBACK   LOCAL DB · OK │
└────────────────────────────────────────────────────────────────────────────────┘
```

- Navigation rail: dark slate, fixed 200 px expanded width; may collapse to a 58 px icon rail.
- Top bar: brand, breadcrumb and global inspection search. Inside New inspection, extend the breadcrumb to the selected feature (for example, `WORKSPACE / NEW INSPECTION / OCR WORKBENCH`). Avoid duplicate page titles or promotional content.
- Bottom telemetry strip: engine state, processor summary, graphics summary and local database state. Use small monospace labels.
- The telemetry strip reports detected hardware/runtime state only. A detected GPU is not proof that a particular AI model can use it.

## 6. New inspection — photo-first continuous workflow

The inspection area is one continuous vertical canvas with these sections in order:

1. **Upload panel photographs:** two side-by-side source cards for local file selection and phone-camera QR transfer, followed by the imported photo list and a large zoomable original-image preview.
2. **Read all visible text:** OCR actions and a readable extracted-text panel.
3. **Scan for defects:** explicit wire-model availability, a candidate wire-region table and coordinates. If no validated local checkpoint is installed, keep scan unavailable and show no fabricated predictions.
4. **Reference inspection:** reference panel photo upload and preview for manual visual context, plus CSV/XLSX upload for the actual automated label comparison.
5. **Supporting checks:** QC review, optional component suggestions and optional local visual AI.
6. **Results:** a zoomable annotated image, counts, a three-colour legend and all text/finding details with available image coordinates.
7. **Inspection report:** a prominent **Make PDF report** action and a JSON export.

Top action buttons scroll to their corresponding sections. The photo list, original images, OCR, reference comparison, QC and export services remain the existing local implementation. The reference photo is stored for manual visual context; it is not described as automatically machine-compared. The results legend uses green for OCR/reference matches, red for OCR lines not in the reference and orange for uncertain readings that need human checking.

An inline processing panel reports current task progress, CPU fallback availability and optional GPU acceleration. Do not claim model readiness based solely on a detected GPU. Wire-condition detection stays unavailable unless the project has a validated local wire-defect model and representative labelled validation data.

## 6. Dashboard — Inspection overview

```text
Inspection overview                                      [Inspection history] [New inspection]

┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐
│ SAVED INSPECTIONS│ │ PHOTOGRAPHS      │ │ NEEDS REVIEW     │ │ PROCESSING       │
│ 08               │ │ 09               │ │ 02               │ │ LOCAL            │
└──────────────────┘ └──────────────────┘ └──────────────────┘ └──────────────────┘

┌────────────────────────────────────────────────────────┐ ┌────────────────────────┐
│ RECENT INSPECTIONS                                      │ │ INSPECTION WORKFLOW    │
│ Inspection       ID       Photos  Status      Updated    Open  │ │ [Workflow guide  ▾]    │
│ MCC Panel A      04       IN PROGRESS  10:25      [Open] │ │ 01 Import photographs │
│ DB Panel B       02       COMPLETE     09:10      [Open] │ │ 02 Read labels (OCR)  │
│ Pump MCC         03       NEEDS REVIEW 08:45      [Open] │ │ 03 Compare reference  │
└────────────────────────────────────────────────────────┘ │ 04 Review and report  │
                                                           └────────────────────────┘
```

Metrics should navigate to the relevant work area (review work to History, local runtime to Settings). The recent-inspections table has a compact explicit Open action and double-click-to-open. The four workflow steps are collapsed by default.

## 7. OCR — Split-pane workbench

```text
OCR WORKBENCH                                     [← Back to photos]

[ Run OCR ] [ Run All ] [ Full Pipeline ]                       TESSERACT · LOCAL

┌─────────────────────────────────────────────────────────┬────────────────────────────┐
│ PANEL IMAGE                                              │ EXTRACTED TEXT             │
│ panel-01.jpg                         ZOOM [100% ▾]       │ [Save edits] [Copy] [CSV]   │
│                                                         │                            │
│       ┌───────────────────────────────┐                 │ TEXT       CONF.   X   Y    │
│       │  image + OCR word rectangles │                 │ MCB-01     98.4%  120  44   │
│       │  scroll / pan at zoom > fit  │                 │ K1         91.2%  225  78   │
│       │                               │                 │ 24V DC     74.0%  311  92   │
│       └───────────────────────────────┘                 │                            │
│                                                         │ W   H                      │
│ PHOTO STRIP                                             │ 52  18                     │
│ [01] [02] [03] [04] [05]                                │                            │
└─────────────────────────────────────────────────────────┴────────────────────────────┘
```

- Toolbar: Run OCR on the selected photograph; Run All for the current inspection; Full Pipeline for OCR, reference comparison (when configured) and QC.
- Splitter: target 60% image evidence / 40% extracted text. The splitter may be moved by the operator.
- Image viewport: source/annotated evidence, independent zoom and scroll-based pan; fit-to-view is the default.
- Thumbnail strip: select a photograph without returning to the project setup page.
- Text table: one word/region per row; text is editable, confidence and bounding-box coordinates are monospace.
- Confidence badge thresholds are display cues only; Tesseract confidence is an engine score, not a probability.
- Save edits writes corrected text into the saved OCR JSON and invalidates stale reference/QC results. It does not change the source photograph.
- Copy places edited OCR text on the clipboard. Export CSV exports text, confidence and box coordinates.

## 8. Inspection history

```text
INSPECTION HISTORY

[Search inspections…] [Status: All statuses ▾] [Open] [Rename] [Export ▾] [Refresh]

┌───────────────────────────────────────────────────────────────────────────────┐
│ INSPECTION NAME   ID        PHOTOS  STATUS             CREATED                  │
│ MCC Panel A       2FD4A91C  04      [IN PROGRESS]      16 Dec 2026 09:10       │
│ DB Panel B        9D20B116  02      [COMPLETE]         15 Dec 2026 18:20       │
│ Pump MCC          A310F42B  03      [NEEDS REVIEW]     15 Dec 2026 17:55       │
└───────────────────────────────────────────────────────────────────────────────┘
```

Status filter values: All statuses, In progress, Complete, Needs review and Failed. Use status pills with visible text. Keep selection actions in the toolbar and group **Export PDF** and **Export JSON** in one Export menu. Inspection IDs and dates use monospace.

## 9. General configuration / Settings

```text
GENERAL CONFIGURATION                                  [Refresh status]

┌────────────────────────────────────┐ ┌────────────────────────────────────┐
│ CPU              [AVAILABLE]      │ │ GPU              [DETECTED]       │
│ 8 logical cores · 12 GB RAM       │ │ NVIDIA / Intel adapter summary     │
└────────────────────────────────────┘ └────────────────────────────────────┘
┌────────────────────────────────────┐ ┌────────────────────────────────────┐
│ TESSERACT OCR    [READY]          │ │ OPTIONAL AI MODELS                 │
│ Version · executable · eng data   │ │ YOLO [NOT READY]  G-DINO [OPTIONAL]│
│                                    │ │ QWEN [NOT RUNNING]                 │
└────────────────────────────────────┘ └────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────────────────────┐
│ INSPECTION DATA      [Create backup] [Restore backup]                         │
└──────────────────────────────────────────────────────────────────────────────┘

[Show technical diagnostics ▾]
```

The four status cards are populated by existing hardware/runtime probes. Keep individual YOLO, Grounding DINO and Qwen3-VL badges. The YOLO badge distinguishes PyTorch/Ultralytics runtime availability from the presence of `models/panel_components.pt`; a found checkpoint is still marked for validation and is not reported as fully ready. Grounding DINO and Qwen3-VL show their own package/local-service and model-file readiness. Do not claim a trained YOLO detector is ready unless the checkpoint class map and inference are validated. Technical diagnostics remain available in a disclosure section.

## 10. Implementation boundaries

- Framework: Python + PySide6. These layouts use existing desktop page classes and existing OCR, reference, QC, report, hardware and runtime services.
- Original images remain immutable; OCR annotations are stored as derived image files.
- OCR correction writes only to the saved OCR JSON. Reference comparison and QC outputs derived from the previous text must be rerun after a correction.
- YOLO, Grounding DINO and Qwen3-VL remain optional, local and separately validated.
- A photo or model suggestion cannot establish continuity, terminal torque, a conductor's live/dead state or electrical safety. Human review by a qualified person remains necessary.
