# Using the Panel Guard AI desktop app

Panel Guard AI is a local engineering inspection workbench with four primary areas: **Dashboard, New inspection, History and General configuration**. It uses a dark navy navigation rail, a light workspace canvas, white evidence panels and compact controls. The full colour, typography and layout specification is in [UI_DESIGN_SYSTEM.md](UI_DESIGN_SYSTEM.md).

## Visual layout and navigation shell

The desktop shell opens with a labelled dark navy navigation rail (collapsible to icons), a white top bar with the Panel Guard AI identity, workspace breadcrumb and global search, and a bottom telemetry strip for engine, CPU, GPU and local database state. Inside New inspection, the breadcrumb extends to show the active feature (for example, **New inspection / OCR workbench**). Industrial teal is reserved for primary actions; status colours are used only for pass/ready, warning/review and failure/error states. Inspection IDs, timestamps, OCR confidence and diagnostics use monospace text.

The **Dashboard** is an actionable inspection overview. It contains:
- Metrics for saved inspections, imported photographs, workspaces needing review and local processing.
- A recent-inspections table with status pills and an explicit **Open** action; double-click also opens a workspace.
- A compact four-step workflow guide, collapsed by default.
- Clickable **Needs review** and **Processing** metrics for History and General configuration.

The **New inspection** landing page starts with an inspection name and photographs. The navigation panel opens each available inspection feature on its own page. Defect detection remains unavailable until a labelled dataset has been used to train and independently validate a suitable model; the interface must not imply that OCR or generic component proposals are defect detection.

The **Photographs** page is a project landing workspace: inspection name, photograph list, large preview and a compact feature navigator. Selecting **Read labels**, **Reference comparison**, **Review findings**, **Component suggestions**, **Visual AI** or **Reports** opens a separate feature page. Each feature page has a **Back to photos** action. The photo list, preview and project-name controls are not kept on screen while working inside a feature page.

The **OCR workbench** has a single-row **Run OCR / Run All / Full Pipeline** toolbar. The left image viewport shows the source or Tesseract's derived OCR overlay, supports zoom and scroll-based pan, and includes a horizontal photo thumbnail strip. The right-hand word table shows editable text, the OCR engine confidence score and bounding-box coordinates. **Save edits** writes corrected text into the OCR result JSON and invalidates stale comparison/QC results. **Copy** copies the current OCR text; **Export CSV** exports text, confidence and coordinates. Confidence is an engine score, not a probability.

**History** includes keyword search, a status filter, coloured status pills, open/rename actions and a single **Export** menu for PDF or JSON.

**General configuration** presents CPU, GPU, Tesseract and optional AI readiness as a 2×2 status grid. YOLO, Grounding DINO and Qwen3-VL have individual readiness badges. Technical details are available in a collapsed diagnostics section; inspection data backup/restore remains available.

The Settings page uses stacked configuration cards for inspection-data backup/restore, system diagnostics and optional local AI components. The diagnostic details remain available below the cards.

## Main navigation

- **Dashboard** — see saved inspection and photo counts, open a recent inspection or start a new one.
- **New inspection** — add photographs, then open OCR, comparison, review, component, visual AI or report pages.
- **History** — search, open or rename saved inspections and export their reports.
- **General configuration** — check CPU, GPU, Tesseract, optional model runtimes and backup/restore.

## Display, scrolling and keyboard behavior

- The desktop window supports a minimum size of 980 × 640 logical pixels. On smaller work areas, use the vertical page scrollbar to reach content below the fold.
- Workspace pages fit the available window width; the main workspace does not use a page-wide horizontal scrollbar.
- Long text wraps inside the result panes. Tables may have their own internal horizontal scrolling when a specific column set cannot fit.
- Normal mouse-wheel scrolling moves the content. Ctrl+mouse-wheel is intentionally ignored so an accidental key combination cannot change the apparent UI scale.
- If any control is clipped, record the screen resolution, Windows display scaling and active page/tab in a bug report.

## The inspection workflow

1. **Photos** — enter an inspection name, add photographs from the PC, or choose **Send from phone** to transfer them over the same Wi-Fi network. The original image is preserved; marked results are shown when available.
2. **Read labels** — run OCR on the selected photo, all photos or the full available workflow. OCR extracts visible text; its confidence score is not a probability that a label is correct.
3. **Compare** — choose a CSV/Excel label list and compare the OCR output. Green means matched, red means not in the reference and orange means uncertain.
4. **Review** — run transparent quality-control rules and record whether each prompt was reviewed. These prompts are not confirmed defects.
5. **Report** — export the inspection as a photo-first PDF or detailed JSON. Reports use analyses already saved; exporting does not rerun models.

Open **Component suggestions** or **Visual AI** from the New inspection landing page. Component boxes are candidate regions, not confirmed detections. Local visual AI requires Ollama and the exact local `qwen3-vl:2b` model. These tools always require human review.

**Wire condition detection is not available yet.** The current project does not have a validated wire-defect model, so the interface marks this mode as planned rather than presenting OCR or general component detection as wire-damage detection.

## Send photographs from a phone

1. Open **New inspection → Photos** on the desktop and choose **Send from phone**. A temporary receiver starts and displays a QR code.
2. Connect the phone and PC to the same trusted private Wi-Fi network. Scan the QR code with the phone camera, or copy the displayed link into the phone browser.
3. Select one or more JPG, JPEG, PNG, WEBP or BMP photographs on the phone and tap **Send selected photos**.
4. Successfully received photographs appear in the desktop photo list and are saved in the current inspection. You can send more while the connection window remains open.
5. Choose **Stop connection** or close the window when finished. The receiver and its temporary token are stopped.

Transfers happen directly between the phone and desktop on the local network; photos are not sent to a cloud service. Each photo is limited to 40 MB and is validated as an image before import. Use only a trusted private Wi-Fi network: the temporary local link is not encrypted, and anyone who obtains the link while the receiver is running could upload into that inspection. Windows may ask to allow Panel Guard AI through the private-network firewall; allow private networks only. The phone and PC must be on the same reachable network, not an isolated guest Wi-Fi.

## Recommended simple workflow

1. Open **New inspection**, enter an inspection name and add the panel photographs.
2. Select **Read labels** in the feature panel. Run OCR on the selected photograph or all photographs.
3. Select **Reference comparison** to choose an approved CSV/XLSX list and compare the extracted labels.
4. Select **Review findings** to inspect prompts and record reviewer decisions.
5. Open **Component suggestions** or **Visual AI** only when their local model dependencies are installed and ready.
6. Select **Reports** to export the PDF or JSON record. Use **Back to photos** to return to the photograph workspace.

## Resume a saved inspection

1. Open **History** and select the inspection, or double-click it in **Dashboard → Recent inspections**.
2. Choose **Open inspection**. Panel Guard AI restores photographs and available saved OCR, reference comparison, component suggestions, Qwen3-VL review and QC decisions without rerunning models.
3. Open the needed feature from the photograph page. Each feature page has a **Back to photos** action.

Missing or invalid photographs/results are reported as warnings; other available photographs remain accessible. You can rename a workspace from History or by editing its name in the inspection workspace.

## Results and safety

- OCR extracts visible text and word positions. OCR confidence is an engine score, not a probability.
- Reference comparison is conservative exact-token matching. A missing OCR match is a review prompt, not proof that a wire or component is physically missing.
- Component suggestions are candidate regions, not confirmed detections.
- Visual AI observations are not electrical-safety conclusions.
- QC prompts can be marked reviewed or reopened with optional reviewer notes. A reviewed prompt is not automatically a confirmed defect.
- The PDF is the plain-language, photo-first report. JSON is the detailed technical/audit export.

Panel Guard AI is a visual inspection aid, not electrical safety certification. A photograph or model result cannot establish electrical continuity, terminal torque, a conductor's live/dead state or safe wiring. A qualified person must verify important findings.
