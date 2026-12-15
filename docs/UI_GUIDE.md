# Using the Panel Guard AI desktop app

Panel Guard AI uses a compact desktop control-center layout. The left sidebar switches between the main work areas; the large center area contains the selected page and its boxed tools.

## Main navigation

- **Overview** — see inspection and photo counts, recent saved inspections and quick actions. Double-click a recent inspection row to resume it.
- **New inspection** — add photos, preview the selected image, run OCR, compare a CSV/Excel reference, optionally suggest components and run local Qwen3-VL visual review.
- **History** — search saved inspection workspaces by name, status or date. Select a row and choose **Open inspection** to resume it, **Rename selected** to change its name, or export a PDF/JSON report.
- **Settings** — check CPU, memory, graphics adapter, CUDA/PyTorch, Tesseract and optional model readiness.
- **About** — read what the application does and its safety limits.

## Complete an inspection

1. Open **New inspection** and enter a clear name in **Inspection name** (for example, “Main MCC Panel - Plant 1”). The name is saved with the workspace when you first add a photograph. If you leave it blank, the app creates a default inspection name.
2. In the **Photographs** panel, select **Add photos** and choose JPG, PNG, BMP or WEBP files.
3. Select a photo in the list. It appears in the large **Preview** panel.
4. Choose **CSV / Excel** if you have an approved wire/component list. The app validates the file and copies it into the inspection workspace (including when selected before the first photo). The saved reference is limited to 20 MB and is recorded with a SHA-256 integrity digest and label count; the original source file is not modified.
5. Choose **Process entire inspection** to run OCR, reference comparison (when a reference is selected), and deterministic QC across every imported photograph. It runs in the background, continues after individual photo or stage failures, and saves a batch summary in the inspection results folder. A live status line shows the current photo and processing stage. Review the completion summary and any listed stage errors. If you only need text extraction, use **Read all photos (OCR)**; for a single photo, use **Read text (OCR)**.
6. To run one reference check manually, select a photo and choose **Compare labels**. To run QC on one photo, choose **Run QC review**. It checks low OCR engine scores, repeated OCR lines and (when a reference comparison exists) expected labels not found and unmatched OCR lines. Review prompts are saved with the photo and appear in the **QC review** tab. Select a finding in the table, optionally enter a reviewer name and note, then choose **Mark as reviewed**. Use **Reopen finding** to return a reviewed prompt to the open queue. Decisions are saved locally and remain available after restarting the app.
7. **Suggest components** is an optional AI action. It requires the separate Grounding DINO package, config and checkpoint. It is not required for OCR or reference comparison.
8. **Review photo with Qwen3-VL** is an optional second visual layer. It requires the exact local `qwen3-vl:2b` tag and a running Ollama service. For useful text cross-checks, run OCR and the reference comparison first. The result appears in **Visual AI review**; it includes visible-evidence descriptions and exact-match checks against saved OCR/reference labels.
9. After **Compare labels** or **Process entire inspection**, the Photo review panel provides **Original photo** and **Colour-coded result** buttons. Switch between the untouched photograph and the annotated copy. Green boxes mark OCR lines containing a matched reference label; red boxes mark OCR lines not in the reference; orange boxes mark low-confidence readings that need checking. The original photograph is never changed. Review every output against the original: a missing OCR match does not prove that a wire or component is physically missing.

## Resume a saved inspection

1. Open **History** and select the inspection you want to continue, or double-click it in **Overview → Recent inspections**.
2. Choose **Open inspection**. Panel Guard AI restores the workspace's saved photographs and any available OCR, reference comparison, component suggestions, Qwen3-VL review and QC review decisions. The approved saved reference is integrity-checked before it is made available again.
3. Select a photograph to inspect its restored results, or add more photographs to the same workspace and continue processing.

Missing or invalid photographs/results are reported as warnings; the other available photographs remain accessible. Reopening a workspace does not rerun OCR or AI models.

You can also rename the current workspace by editing the **Inspection name** field and moving focus away from it. Renaming changes only the workspace title; it does not move or delete its photographs or results.

## Export reports

Use **Export PDF report** or **Export JSON report** in the New inspection tools panel to export the current workspace. You can also select any saved workspace in **History** and use **Export PDF** or **Export JSON**. Reports include every imported photograph, the saved reference filename/label count/SHA-256 digest when available, available OCR text, reference-label outcomes, saved Qwen3-VL visual observations, saved QC prompts and their OPEN/REVIEWED states, reviewer names and notes, component suggestions, summary counts, report warnings and safety limitations. QC findings are not confirmed defects; empty findings do not prove a panel is correct or safe. The PDF embeds available original and colour-coded comparison photographs, with a quick-result summary and a colour legend. JSON is suitable for further processing and does not include private absolute file paths. Analyses that have not been run are marked as unavailable rather than invented.

Component suggestions are saved locally after the scan so they remain available in later exports. Exporting a report does not rerun OCR or AI models.

## Results

- **Text read** shows lines extracted by OCR and the OCR engine's reading score. The score is not the probability that text is correct.
- **Reference check** starts with a plain-language summary, then lists expected labels and next steps. The preview shows green (matched OCR text), red (extra OCR text not in the reference) and orange (uncertain OCR) boxes. An expected label that OCR did not find is shown as a review prompt; because no box location exists, it is not drawn as a red box.
- **Component suggestions** shows candidate regions from the optional Grounding DINO model. Suggestions are not confirmed component detections.
- **Visual AI review** shows observations from local Qwen3-VL, including visible evidence and text-label cross-checks. “Not found” is a prompt to inspect the photo, not proof of a discrepancy. It does not make electrical-safety conclusions.
- **QC review** shows rule-generated review prompts from saved OCR and optional reference results. The default low-score threshold is 60; this is an OCR engine score, not a probability. Repeated labels may be intentional, and all prompts require human verification. Each prompt can be marked reviewed or reopened with a reviewer note. Review decisions are linked to the underlying evidence; if OCR/reference changes the finding evidence, the previous decision will not be applied to the changed finding.

## Settings

Open **Settings** and select **Refresh system check**. The report includes system details and local runtime status. CUDA is optional; CPU remains the fallback. A ready runtime does not mean a model is trained or accurate.

If OCR is unavailable, install the separate Tesseract application and its English language data named eng. See [Tesseract troubleshooting](TESSERACT_TROUBLESHOOTING.md).

## Local data

Imported original photographs, inspection folders and the SQLite inspection database are stored in the current user's application-data folder. The app preserves original photographs and writes review annotations separately.

## Safety boundary

Panel Guard AI is a visual inspection aid, not electrical safety certification. A photograph or model result cannot establish electrical continuity, terminal torque, a conductor's live/dead state or safe wiring. A qualified person must verify every important finding.
