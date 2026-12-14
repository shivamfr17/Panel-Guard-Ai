# Using the Panel Guard AI desktop app

The desktop app is arranged around one simple workflow. You do not need to open every technical tool to complete a basic inspection.

## Main navigation

- **Overview** — see how many inspections and photographs are saved, begin a new inspection and check recent activity.
- **New inspection** — follow the three steps on screen: add photographs, read labels and review the results.
- **History** — search saved inspection workspaces by name, status or date.
- **Settings** — view hardware, PyTorch/CUDA, OCR and optional model readiness. A diagnostic status is not a model-accuracy score.
- **About** — read the application's purpose and safety boundary.

The unused mobile-scanner placeholder is not shown in the main navigation. Mobile capture and transfer are still planned work, not a working feature.

## Complete an inspection

1. Open **New inspection** and select **Add cabinet photos**. You can import more than one JPG, PNG, BMP or WEBP photograph.
2. Select a photograph in the list. It appears in the large preview area.
3. Select **Read text (OCR)** to extract visible text from that photograph. The results appear under **Text read**.
4. To compare with a reference, select **Choose CSV / Excel file**, then choose **Compare labels**. The results appear under **Reference check**.
5. Optionally select **Suggest components**. This needs the separate Grounding DINO installation, configuration and checkpoint. It is not required for OCR or reference comparison.
6. Review each result against the original photograph. A missing OCR match or missing model suggestion is not proof that a wire or component is physically missing.

## Understand the three result tabs

- **Text read** shows lines extracted by OCR and the OCR engine's reading score. The score is not the probability that text is correct.
- **Reference check** shows whether a reference label was found in the extracted OCR text. “Not found” means the text did not match; check the photograph before drawing any conclusion.
- **Component suggestions** shows candidate regions from the optional vision model. Suggestions are not confirmed component detections.

## Settings and troubleshooting

Open **Settings** to inspect your CPU, RAM, graphics adapter, PyTorch/CUDA readiness, Tesseract OCR and optional model files. CUDA is optional; CPU remains the fallback. The diagnostics page does not benchmark model speed or guarantee model accuracy.

If OCR is not ready, check that the separate Tesseract application and English language data named eng are installed. See [Tesseract troubleshooting](TESSERACT_TROUBLESHOOTING.md).

## Where data is stored

Imported original photographs, inspection folders and the SQLite inspection database are stored in the current user's application-data folder. The app preserves original photographs and writes review annotations separately.

## Safety boundary

Panel Guard AI is a visual inspection aid, not electrical safety certification. A photograph or model result cannot establish electrical continuity, terminal torque, a conductor's live/dead state or safe wiring. A qualified person must verify every important finding.
