# Panel Guard AI · Offline label demonstration

Three illustrations use the same six-position [reference CSV](reference.csv). Run **Scan labels** after selecting each board.

| Board | Matched | What to check |
| --- | ---: | --- |
| [Wrong label](terminal-board.png) | 5 of 6 | W109 appears where W105 was expected. |
| [Swapped labels](swapped.png) | 4 of 6 | The text is complete, but W102 and W105 are in each other's positions. |
| [All aligned](aligned.png) | 6 of 6 | Every label center falls within its assigned region. |

Use **Swapped labels** for the live comparison. In **Edit list**, turn off **Check label positions** and apply. The six text matches remain. Turn the option back on to see the two positions that need review. This compares the saved readings without running OCR again.

Both the desktop workflow and the browser demo run Tesseract on image pixels. There are no prefilled OCR readings.

## Demonstrate it in the Windows application

Use a build that includes position checking. Older installers only compare the text and can report all six swapped labels as matched. Use the standalone demo if the desktop build is older.

1. Save [terminal-board.png](terminal-board.png) and [reference.csv](reference.csv). Keep the image at its original size.
2. Open **New inspection**, import the PNG and select **Scan labels**. The six OCR readings become available for review.
3. Open **Choose tool → Reference comparison → Upload CSV or Excel**. Select the CSV and choose **Compare saved scan**.
4. Inspect the marked image. The expected list contains **W105**. The photograph shows **W109**. In the reference image these are at the bottom center. Five other identifiers match. The result needs human review.
5. Open **Export report** and save a PDF. Keep the saved report available if the projector or local machine is slow.

For a phone demonstration use the desktop **Scan with phone** option on a trusted private Wi-Fi network. Choose the PNG from the phone and use **Send and scan**. The desktop processes the upload. Stop the session when finished. A test using localhost exercises the request, OCR, marked preview and response. Physical devices and campus Wi-Fi may behave differently.

## Demonstrate it without installing the desktop application

Open the built **PanelGuard-Position-Demo.html** locally in a recent Chrome or Edge browser. Select **Scan labels** and switch between **Original** and **Marked**. **Edit list** accepts a list of identifiers or a simple CSV. Change W105 to W109 in the demonstration list and apply it to show how an existing scan can be checked against a different reference. **Reset sample** restores the original exercise. Leave real inspection references unchanged.

**Open photo** takes a JPG, PNG or WebP and clears the sample reference. Import the appropriate list for the new photo. The browser tool compares complete individual OCR words. When a CSV supplies the four percentage columns, it checks each word center against its region. The settings dialog lets you disable that check for a differently framed photo. Edited labels without a corresponding region use text alone. Repeated words appear once in the table with their highest score. Marked images and JSON retain all accepted readings. Use **Print / PDF** for a printable copy. Closing the tab clears the working session.

The browser tool covers label review. It does not include desktop history, LAN pairing, YOLO component suggestions or cable defect detection. OCR can miss a label or misread a character. The demonstration cannot establish physical connectivity or electrical safety.

## Reproduce the offline HTML build

The source template requires the build step. No JavaScript packages are fetched at runtime. Run the following from the repository root with Python 3, npm and the English tessdata_fast model. This example uses the system English data path on Debian.

```sh
mkdir -p .datasets/showcase
npm pack tesseract.js@6.0.1 --pack-destination .datasets/showcase
npm pack tesseract.js-core@6.0.0 --pack-destination .datasets/showcase
python showcase/build.py .datasets/showcase /usr/share/tesseract-ocr/5/tessdata/eng.traineddata PanelGuard-Position-Demo.html
python -m pytest -q tests/test_showcase_labels.py -rs
```

The builder checks the two npm archives and the language data by SHA-256. It embeds the worker, WebAssembly runtime, English data, sample, CSV, icon and license notices in a new file. The PNGs are 1440 × 860 browser renders of [terminal-board.svg](terminal-board.svg). For the aligned variant replace W109 with W105. For the swapped variant exchange the two middle labels of that aligned image. Keep the PNGs for reproducible OCR across font installations.

The desktop integration test requires English Tesseract, the desktop Python dependencies and a free localhost port. It creates a temporary inspection database. Without Tesseract the real OCR test is skipped. The browser and desktop use different image processing paths, so confidence scores can differ.

## Check the demonstration before presenting

Disconnect the browser from the network. Run the sample, save the marked PNG and JSON, print to PDF, change the reference, and then reset it. Test the photo picker by importing the same PNG and CSV. The first example should yield five matches, one expected label for review and one extra reading. These counts are a check of a controlled demonstration, not an accuracy estimate for real cabinets.
