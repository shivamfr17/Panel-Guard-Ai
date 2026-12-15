# Using the Panel Guard AI desktop app

Panel Guard AI uses a focused workspace: each inspection task has its own page. The inspection workspace is divided into **Photos, OCR, Reference, Review, Components, Visual AI and Reports**. You do not need to see every action at once.

## Visual layout and navigation shell

The desktop shell follows a Windows utility-tool layout: a compact icon rail on the left, a top toolbar with Back and Menu controls, the Panel Guard AI identity, and a search field for saved inspections. The rail can expand to show navigation labels. The default layout uses Segoe UI typography, charcoal surfaces, softly rounded grey cards and a blue welcome banner.

The **Overview** welcome area contains project cards:
- **Documentation** opens the repository's documentation folder.
- **GitHub** opens the project repository.
- **Discord** and **Support on Ko-fi** are shown as coming soon until official community/support URLs are published.

The Settings page uses stacked configuration cards for inspection-data backup/restore, system diagnostics and optional local AI components. The diagnostic details remain available below the cards.

## Main navigation

- **Overview** — see saved inspection and photo counts, open a recent inspection or start a new one.
- **New inspection** — work through one task at a time using the numbered pages described below.
- **History** — search, open or rename saved inspections and export their reports.
- **Settings** — check the computer's hardware and local OCR/AI runtime readiness.
- **About** — read the application's purpose and safety limitations.

## Display, scrolling and keyboard behavior

- The desktop window supports a minimum size of 980 × 640 logical pixels. On smaller work areas, use the vertical page scrollbar to reach content below the fold.
- Workspace pages fit the available window width; the main workspace does not use a page-wide horizontal scrollbar.
- Long text wraps inside the result panes. Tables may have their own internal horizontal scrolling when a specific column set cannot fit.
- Normal mouse-wheel scrolling moves the content. Ctrl+mouse-wheel is intentionally ignored so an accidental key combination cannot change the apparent UI scale.
- If any control is clipped, record the screen resolution, Windows display scaling and active page/tab in a bug report.

## The inspection pages

1. **Photos** — create/name the inspection, add photographs and select the image you want to work on. The preview offers Original and Marked result views when an annotation exists.
2. **OCR** — read text from the selected photo, read all photos, or run the complete inspection workflow. OCR extracts visible text; its confidence score is not a probability that a label is correct.
3. **Reference** — choose a CSV/Excel label list and compare the selected photo after OCR. Green means matched, red means OCR text not in the reference, and orange means uncertain OCR.
4. **Review** — run transparent quality-control rules and record whether each prompt was reviewed. These prompts are not confirmed defects.
5. **Components** — run the cabinet-trained YOLO detector first. If its checkpoint or runtime is unavailable, the app tries the optional Grounding DINO proposal model. Every box requires human confirmation. Wire-condition categories include cut wire, damaged insulation, exposed conductor and possible burn marks, but these need their own labelled training data before a cabinet-specific YOLO model can recognize them reliably.
6. **Visual AI** — optionally ask the local Qwen3-VL model to describe visible evidence. This requires Ollama and the exact local `qwen3-vl:2b` model.
7. **Reports** — export the current inspection as a photo-first PDF or detailed JSON. Reports use analyses already saved; exporting does not rerun models.

## Recommended simple workflow

1. Open **Photos**, enter an inspection name and add the panel photographs.
2. Open **OCR** and choose **Process entire inspection**. This runs OCR, optional reference comparison when a reference is configured, and QC across all imported photos.
3. If you have an approved CSV/XLSX list, open **Reference**, choose the file and run comparison after OCR. You can also return to OCR and process the inspection again with the reference selected.
4. Open **Review** and check each prompt against the original photograph. Record reviewer decisions where appropriate.
5. Use **Components** or **Visual AI** only if the optional local model dependencies have been installed and are ready.
6. Open **Reports** and export the PDF or JSON record.

## Resume a saved inspection

1. Open **History** and select the inspection, or double-click it in **Overview → Recent inspections**.
2. Choose **Open inspection**. Panel Guard AI restores photographs and available saved OCR, reference comparison, component suggestions, Qwen3-VL review and QC decisions without rerunning models.
3. Continue from the numbered inspection page you need.

Missing or invalid photographs/results are reported as warnings; other available photographs remain accessible. You can rename a workspace from History or by editing its name in the inspection workspace.

## Results and safety

- OCR extracts visible text and word positions. OCR confidence is an engine score, not a probability.
- Reference comparison is conservative exact-token matching. A missing OCR match is a review prompt, not proof that a wire or component is physically missing.
- Component suggestions are candidate regions, not confirmed detections.
- Visual AI observations are not electrical-safety conclusions.
- QC prompts can be marked reviewed or reopened with optional reviewer notes. A reviewed prompt is not automatically a confirmed defect.
- The PDF is the plain-language, photo-first report. JSON is the detailed technical/audit export.

Panel Guard AI is a visual inspection aid, not electrical safety certification. A photograph or model result cannot establish electrical continuity, terminal torque, a conductor's live/dead state or safe wiring. A qualified person must verify important findings.
