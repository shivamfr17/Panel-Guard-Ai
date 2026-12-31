# Panel Guard AI desktop guide

Each launch checks your graphics adapters, OpenCV, Tesseract and the two local AI models. The welcome screen lists unavailable tools. Choose **System results** to see each check or **Check again** to retry. **Start** opens Home. The bundled AI models use the CPU even when a graphics adapter is detected.

Use **Ctrl+B** to collapse or expand the sidebar. Home shortcuts open tools in the current inspection without resetting it.

**New inspection** on Home starts a fresh workspace. **Inspection tools** in the sidebar returns to your current workspace. **Saved inspections** reopens earlier work. **Settings** shows local engine checks, backup and restore.

## Work with photos

Drop photos onto the upload page, select them from the computer or use **Scan with phone** on the upload page. The phone and computer need to share a trusted local Wi-Fi network. The imported photo opens in **Photo preview**. Use the photo selector to switch photos and **Add photos** to import more. Long filenames appear as short photo numbers. Hover over the selector entries for the stored names.

### Phone scans

Choose **Scan with phone** and scan the QR code using your phone camera. This opens a mobile web app. Tap **Take photo** or **Choose photos**, then **Send and scan**. Leave the page open. The PC queues the photos and runs Tesseract locally. The phone shows marked previews, readings and confidence scores. The PC opens **Scanned labels** for the newest scan. Use the photo selector to check earlier scans. Use **Scan more** for another upload.

Only use a trusted private network. The link uses HTTP. Anyone with it can submit photos until you choose **Stop phone** in Inspection tools or close the desktop app. Stop the session before switching inspections. Already received photos remain saved on the PC. The phone page shows results for its uploads, without access to saved inspections.

### Photo controls

In Photo preview, use the zoom slider (40–300%) or **Ctrl + mouse wheel** to zoom, drag to pan and double-click to fit. **Ctrl+0** also resets rotation. These controls only change the view.

Use **Choose tool** to open any inspection page. The top-left back arrow returns to your previous page. You can move between tools without completing a sequence.

## Read labels

Select **Scan labels** in Photo preview. **Scanned labels** opens after processing. It pairs each reading with a crop of its source and an OCR confidence score. Search for a label or select **Below 90% confidence** to prioritize readings for review. Switching photos clears both filters. Verify readings against the original. Scores are estimates, and the filter can omit real markings. If no clear labels are found, import a sharper close-up with even lighting. Older saved scans need a fresh scan to use the new filter. Rescanning replaces that photo’s OCR and clears dependent comparisons and reviews.

## Review and export

- **Components** draws candidate boxes. **Wire findings** lists wire-related candidates for human review.
- **Visual AI** provides local observations. **Quality review** lets you review OCR and comparison findings.
- **Reference comparison** checks labels against CSV or Excel data. **Compare saved scan** uses only the selected photo without rerunning OCR. **Scan and compare all** refreshes the entire inspection. If a scan fails, check the warning before using retained results. A reference photo is for manual review.
- **Results** displays the annotated image. **Text values** shows the readings and comparison details.
- **Export report** saves a PDF or JSON report.

Model suggestions and label matches cannot establish electrical safety.

### Find a scanned label

Select a reading to highlight its location, or click a recognized label in the desktop photo to select its row. Drag the divider to resize the photo. Search and confidence filters also control which readings **Copy list** copies.

On the phone, remove unwanted thumbnails before sending. If some uploads fail, **Retry unsent photos** only resends the failed files. You can open **View scans** and tap **Back to photos** without losing your selection. Once all uploads succeed, **Scan more** opens an empty selection. Tap a reading with location data to highlight it on the returned photo. Tap again to clear the highlight.

### Review and save a marked image

After **Detect components**, **Scan for visible damage**, or a reference comparison, the app opens the marked copy. The view selector switches between the original and the available annotated views of that same photo. Zoom to inspect details, use the scroll bars to move around, and choose **Save marked PNG** for a full-resolution copy. **Preview marks** reopens the viewer from Components, Wire findings or Results. A batch comparison opens the selected photo. Select other photos to review their marks.

The inspection's results folder keeps separate component and comparison images. Rescanning refreshes that view's PNG. Export a separate copy before rescanning to keep a particular revision. Older inspections retain their old overlay colors until rescanned.

- Blue boxes identify component candidates. Teal marks wire regions. Red flags possible damage on the detector view. The number matches the suggestion list and the percentage is the model score.
- The reference view uses green for matched text, red for text outside the list, orange for uncertain readings and purple for an unread label's expected position.

For a fixed camera view, see [wire_locations.csv](../examples/wire_locations.csv). Replace its sample values with your own. In CSV or Excel you can add four optional columns named `left_pct`, `top_pct`, `right_pct`, `bottom_pct`. Measure edges from the upper left of the upright photo, as numbers from 0 to 100. For example, a left edge at 250 pixels on a 1000-pixel-wide image is 25. Supply all four values or leave all four blank. Only use these positions for photos with matching framing.

When OCR cannot find a label, a purple box shows where the reference says to look. Without a position, the preview lists the unread label without drawing a box for it. OCR cannot establish whether the physical wire is missing or connected incorrectly. Text-only visual observations have no box coordinates.
