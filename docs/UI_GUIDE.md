# Using the Panel Guard AI desktop app

Panel Guard AI is organized as a focused industrial workspace with four primary areas: **Dashboard, New inspection, History and Settings**. The dashboard prioritizes saved work and operational status. The inspection workspace keeps photographs, the selected image preview and common actions together; less frequently used model tools remain under **More tools**.

## Visual layout and navigation shell

The desktop shell uses a compact dark-navy icon rail, a light working area, a white top toolbar with Back and Menu controls, the Panel Guard AI identity, and a search field for saved inspections. The rail expands to show navigation labels. The visual system uses Segoe UI typography, white panels, clear table hierarchy and restrained teal action accents.

The **Dashboard** is an inspection overview rather than a promotional landing page. It contains:
- **New inspection** and **View history** actions at the top.
- Summary metrics for saved inspections, imported photographs and local processing.
- A searchable-workflow entry point through the recent-inspections table; double-click a row to reopen it.
- A **Workspace status** panel describing local processing and the standard inspection workflow.

The **New inspection** landing page starts with an inspection name and photographs. The navigation panel opens each available inspection feature on its own page. Defect detection remains unavailable until a labelled dataset has been used to train and independently validate a suitable model; the interface must not imply that OCR or generic component proposals are defect detection.

The **Photographs** page is arranged as three panes: a list of imported photographs, a large preview of the selected original/marked image, and a compact **Open a feature** panel. Selecting **Read labels**, **Reference comparison**, **Review findings**, **Component suggestions**, **Visual AI** or **Reports** opens a separate feature page. Each feature page has a **Back to photos** action. The photo list, preview and project-name controls are not kept on screen while working inside a feature page.

The Settings page uses stacked configuration cards for inspection-data backup/restore, system diagnostics and optional local AI components. The diagnostic details remain available below the cards.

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

## The inspection workflow

1. **Photos** — enter an inspection name, add photographs from the PC, or choose **Send from phone** to transfer them over the same Wi-Fi network. The original image is preserved; marked results are shown when available.
2. **Read labels** — run OCR on the selected photo, all photos or the full available workflow. OCR extracts visible text; its confidence score is not a probability that a label is correct.
3. **Compare** — choose a CSV/Excel label list and compare the OCR output. Green means matched, red means not in the reference and orange means uncertain.
4. **Review** — run transparent quality-control rules and record whether each prompt was reviewed. These prompts are not confirmed defects.
5. **Report** — export the inspection as a photo-first PDF or detailed JSON. Reports use analyses already saved; exporting does not rerun models.

Use **More tools** for optional component suggestions and local visual AI. Component boxes are candidate regions, not confirmed detections. Local visual AI requires Ollama and the exact local `qwen3-vl:2b` model. These tools always require human review.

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
2. Choose **Read labels** and run OCR or **Process entire inspection**.
3. If you have an approved CSV/XLSX list, choose **Compare**, select the file and run comparison.
4. Choose **Review** and check each prompt against the original photograph. Record reviewer decisions where appropriate.
5. Use **More tools** only if the optional local model dependencies have been installed and are ready.
6. Choose **Report** and export the PDF or JSON record.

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
