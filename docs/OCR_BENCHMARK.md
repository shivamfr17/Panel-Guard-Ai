# OCR benchmark guide

Panel Guard AI includes an offline benchmark harness for comparing Tesseract output with manually transcribed electrical-cabinet photographs. It does not include or invent ground truth.

## 1. Prepare a private dataset

Create a private folder outside the public repository, for example:

    D:\PanelGuardPrivateOCR\
      images\
        cabinet_001.jpg
        cabinet_002.jpg
      ground_truth.jsonl

For each image, add one JSON object on its own line in `ground_truth.jsonl`:

    {"image":"images/cabinet_001.jpg","expected_text":"Q1 MCB  C1 24V W101","expected_labels":["Q1","C1","W101"]}
    {"image":"images/cabinet_002.jpg","expected_text":"K1 CONTACTOR 230V","expected_labels":["K1"]}

Use exact human transcription from the source photo. Preserve the distinction between characters such as O/0 and I/1. Include difficult examples: small labels, angled photos, glare, shadows, blur, multiple manufacturers and different camera devices. Keep photographs from the same physical cabinet in one split if you later compare model versions.

## 2. Run the benchmark

From the project root, with the Panel Guard virtual environment activated and Tesseract installed:

    python scripts/ocr_benchmark.py --manifest "D:\PanelGuardPrivateOCR\ground_truth.jsonl" --output "D:\PanelGuardPrivateOCR\results"

For tags printed sideways, select **Include sideways labels** in the desktop Labels view and run a single-photo scan. This adds two full-photo Tesseract passes and leaves batch scans unchanged. Add `--sideways` to the benchmark command to test the same option. Use separate output folders to compare runs.

The tool uses the same Tesseract OCR service as the desktop app. It writes:

- `ocr_benchmark.json`: machine-readable aggregate and per-image results.
- `ocr_benchmark.csv`: spreadsheet-friendly per-image metrics.

## 3. Interpret the metrics

- **CER**: character edit errors divided by ground-truth character count. Lower is better.
- **WER**: word edit errors divided by ground-truth word count. Lower is better.
- **Reference-label recall**: expected labels found in OCR output divided by expected labels. Higher is better.

Label recall matches normalized whole tokens. For example, K10 and K1:2 do not count as K1. Two expected K1 tags require two readings. Multi-word labels match consecutive tokens. The metric does not check positions or penalize extra readings. Earlier substring-based scores should be recomputed before comparison. Review each per-image result and the actual photo manually.

## 4. Privacy and limits

Keep customer, factory and site photographs private. The harness is local and does not upload the images. Do not add private images, ground-truth manifests or generated reports to the public repository. Use a representative, permission-cleared test set before making performance claims. This benchmark measures text extraction only; it cannot validate wiring, continuity or electrical safety.
