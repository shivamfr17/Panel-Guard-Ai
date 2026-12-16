# Using the Panel Guard AI desktop app

Panel Guard AI is a local engineering inspection workbench. The New inspection screen follows one continuous, scrollable, photo-first workflow: upload evidence, read labels, review wire-condition availability, attach reference materials, inspect results and export a report. It uses a dark navy navigation rail, a light workspace canvas, white evidence panels and teal primary actions.

## Visual layout and navigation shell

- The left navigation rail is dark slate and opens at 202 px with labelled Dashboard, New inspection, History and Settings destinations. It can collapse to a 58 px icon rail.
- The workspace background is light grey (`#F1F5F9`); cards, tables and photo workspaces use white surfaces and subtle slate borders.
- Teal (`#0D9488`) is reserved for primary actions. Green, amber and red are used only for clearly labelled status states.
- The top bar shows the current workspace breadcrumb and a global search field for inspection IDs, names and dates.
- The bottom telemetry strip shows local engine, CPU, GPU and database state. Hardware detection does not, by itself, mean a particular AI model is ready.
- Typography uses Segoe UI for interface text and a monospace face for inspection IDs, timestamps, coordinates and hardware diagnostics.

The Dashboard is an operations overview: saved inspections, photographs, work needing review, local processing status and a recent-inspection table with explicit Open actions. Its workflow guide is collapsed by default.

The Settings page uses compact hardware/runtime status cards for CPU, GPU, Tesseract OCR and optional AI models. Detailed diagnostics are available separately, alongside safe backup and restore controls.

## Main navigation

- **Dashboard** — see saved inspection and photo counts, open a recent inspection or start a new one.
- **New inspection** — add photographs and use the workflow actions.
- **History** — search, open or rename saved inspections and export their reports.
- **Settings** — check hardware, local OCR/AI runtime readiness and backup/restore.

## Display, scrolling and keyboard behavior

- The desktop window supports a minimum size of 980 × 640 logical pixels. On smaller work areas, use the vertical page scrollbar to reach content below the fold.
- Workspace pages fit the available window width; the main workspace does not use a page-wide horizontal scrollbar.
- Long text wraps inside the result panes. Tables may have their own internal horizontal scrolling when a specific column set cannot fit.
- Normal mouse-wheel scrolling moves the content. Ctrl+mouse-wheel is intentionally ignored so an accidental key combination cannot change the apparent UI scale.
- If any control is clipped, record the screen resolution, Windows display scaling and active page/tab in a bug report.

## The single-page inspection workflow

The New inspection screen keeps the following sections together in one vertical workspace. Use the action row at the top to jump to a section; you can also scroll through the whole sequence.

1. **Upload panel photographs** — enter an inspection name, choose **Upload from this device**, or choose **Send from a phone camera**. The phone action opens a temporary QR code for transfers over the same trusted Wi-Fi. Original photos are preserved. Select an image in the list and use **− / +**, **Rotate** and **Fit** to inspect it; larger views can be panned with the scrollbars.
2. **Read all visible text** — run OCR on the selected image, all images or the full available inspection. Extracted text and confidence appear in the OCR result panel. Confidence is an OCR engine score, not a probability that a label is correct.
3. **Scan for defects** — inspect the wire-condition status and the candidate table. Candidate wire regions, when returned by a configured local detector, include the suggested class, score and image coordinates. The current repository does not contain a validated electrical-panel wire checkpoint or labelled training dataset, so the dedicated wire scan remains unavailable. No defect is fabricated when the model is missing.
4. **Reference inspection** — upload a reference panel photograph for manual visual context, then upload a CSV / Excel label reference for automated text matching. The reference photograph is stored with the inspection; it is not automatically compared by a vision model. The CSV/XLSX reference is copied and integrity-checked.
5. **Supporting checks** — use Quality review for transparent QC prompts, Component suggestions for local candidate boxes, and Visual AI for optional Ollama/Qwen observations. These features remain review aids, not automatic defect declarations.
6. **Results** — review the annotated output image, match counts, all extracted text, findings and available coordinates. Green means matched, red means not in the reference and orange means uncertain / manual check. These colours describe OCR-to-reference text matching, not electrical safety or confirmed physical defects.
7. **Inspection report** — choose **Make PDF report** for the photo-first report or **Export JSON report** for the detailed technical record. Reports use analyses already saved; exporting does not rerun models.

The Results section includes a processing status and progress bar. CPU fallback is available for the core local workflow; GPU acceleration is optional and depends on the installed runtime and model. A detected GPU does not prove that a particular model is ready.

## Send photographs from a phone

1. Open **New inspection** and choose **Upload from a phone camera**. A temporary receiver starts and displays a QR code.
2. Connect the phone and PC to the same trusted private Wi-Fi network. Scan the QR code with the phone camera, or copy the displayed link into the phone browser.
3. Select one or more JPG, JPEG, PNG, WEBP or BMP photographs on the phone and tap **Send selected photos**.
4. Successfully received photographs appear in the desktop photo list and are saved in the current inspection. You can send more while the connection window remains open.
5. Choose **Stop connection** or close the window when finished. The receiver and its temporary token are stopped.

Transfers happen directly between the phone and desktop on the local network; photos are not sent to a cloud service. Each photo is limited to 40 MB and is validated as an image before import. Use only a trusted private Wi-Fi network: the temporary local link is not encrypted, and anyone who obtains the link while the receiver is running could upload into that inspection. Windows may ask to allow Panel Guard AI through the private-network firewall; allow private networks only. The phone and PC must be on the same reachable network, not an isolated guest Wi-Fi.

## Recommended simple workflow

1. Open **New inspection**, enter an inspection name and upload the panel photographs.
2. Read the visible labels with OCR.
3. Upload a reference panel photograph and an approved CSV/XLSX label list, then compare.
4. Review wire-scan availability and the QC prompts; do not treat an unavailable model as a clean defect scan.
5. Use optional component suggestions or local visual AI only when their local runtimes and models are ready.
6. Review the annotated result image, the colour legend, extracted text and coordinates.
7. Choose **Make PDF report** or export the JSON record.

## Resume a saved inspection

1. Open **History** and select the inspection, or double-click it in **Dashboard → Recent inspections**.
2. Choose **Open inspection**. Panel Guard AI restores photographs and available saved OCR, reference comparison, component suggestions, Qwen3-VL review and QC decisions without rerunning models.
3. Use the workflow bar to return to the task you need.

Missing or invalid photographs/results are reported as warnings; other available photographs remain accessible. You can rename a workspace from History or by editing its name in the inspection workspace.

## Results and safety

- OCR extracts visible text and word positions. OCR confidence is an engine score, not a probability.
- Reference comparison is conservative exact-token matching. A missing OCR match is a review prompt, not proof that a wire or component is physically missing.
- Component suggestions are candidate regions, not confirmed detections.
- Visual AI observations are not electrical-safety conclusions.
- QC prompts can be marked reviewed or reopened with optional reviewer notes. A reviewed prompt is not automatically a confirmed defect.
- The PDF is the plain-language, photo-first report. JSON is the detailed technical/audit export.

Panel Guard AI is a visual inspection aid, not electrical safety certification. A photograph or model result cannot establish electrical continuity, terminal torque, a conductor's live/dead state or safe wiring. A qualified person must verify important findings.
