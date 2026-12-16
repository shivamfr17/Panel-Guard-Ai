# Using the Panel Guard AI desktop app

Panel Guard AI is a local inspection tool for electrical control-panel photographs. Its visible inspection sequence follows the supplied PDF blueprint. Original photographs and inspection records remain on the computer.

## Home

The Home screen uses the PDF's blue-to-charcoal background and large rounded tiles, but the tiles are real Panel Guard AI destinations: **New inspection**, **Inspection history** and **Settings**. Each tile opens its own screen. The unrelated AtlasOS links, Favorites and Profiles content are not copied.

The existing left navigation still provides **Dashboard/Home**, **New inspection**, **History** and **Settings**. History opens saved inspections. Settings shows hardware/runtime readiness and backup/restore tools.

## Inspection sequence

Choose **New inspection** to open the upload screen. Each workflow step is a separate page in the same window; use **Back** and the page action at the bottom to move between screens. The full workflow is not one long scrolling page, and the layout avoids extra metric cards or decorative panels.

1. **Upload image** — choose the local-device tile to select panel photographs. Choose the camera/mobile tile to display a temporary QR code and upload from a phone on the same trusted Wi-Fi network.
2. **Image preview** — the imported photograph appears large. Use the zoom controls to inspect it. Choose **Read text (OCR)** to extract labels for the selected photograph. The paragraph line below the image then displays extracted text. **Compare with reference** opens the reference screen.
3. **Defects** — choose **Suggest components** to run the available local component proposer and inspect its zoomable overlay. These are unverified component candidates, not confirmed defects. A validated wire-damage detector is not installed, so wire-defect scanning remains unavailable.
4. **Defect details** — this area identifies component-model candidates and their image coordinates as unverified suggestions only. The current build does not include a validated wire-defect detector, so it must not claim that a wire is damaged or report a confirmed defect location.
5. **Reference inspection** — upload a reference panel photo for manual visual context and a CSV file containing expected labels. The CSV drives automated OCR-to-reference comparison; the reference photo is not automatically machine-compared.
6. **Processing** — the status and progress appear in one large processing area. Processing is local. CPU fallback is available for the core workflow; GPU acceleration is optional and depends on each model/runtime being installed and validated.
7. **Result** — review the annotated output image. Green boxes mean OCR labels matched the reference, red boxes mean OCR labels were not in the reference, and orange boxes mean uncertain labels need manual review. These colours describe label comparison, not physical wire condition.
8. **All text values** — read the extracted labels and saved inspection findings in the text area.
9. **PDF report** — choose **make a pdf report** to create the photo-first inspection report from saved evidence.

For automated comparison, upload the reference photo and CSV on the **Reference inspection** page, then choose **Compare with reference** at the bottom of that page. The app opens the processing screen and runs OCR and reference matching for the imported photographs.

## Phone photo transfer

1. Choose the camera/mobile upload tile.
2. Connect the phone and computer to the same trusted private Wi-Fi network.
3. Scan the QR code and select the panel photographs in the phone browser.
4. Send the selected photos. They are transferred directly over the local network and saved with the active inspection.
5. Stop the temporary receiver when finished.

The temporary local transfer link is not encrypted. Use a trusted private network and stop the receiver after transferring photographs.

## History and Settings

**History** lets you find and reopen saved inspections, rename them and export saved reports. Reopening a workspace restores saved evidence; it does not silently rerun models.

**Settings** shows the available CPU/GPU, OCR and optional AI runtimes. GPU detection alone does not prove that a model can use the GPU. The page also provides local inspection-data backup and restore.

## Results and safety

OCR, reference matching and optional model suggestions are inspection aids. A photo cannot establish electrical continuity, terminal torque, a conductor's live/dead state or safe wiring. A visual suggestion is not a confirmed defect or electrical-safety certification. A qualified person must verify important findings.
