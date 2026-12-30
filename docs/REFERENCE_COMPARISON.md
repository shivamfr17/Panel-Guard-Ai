# Reference comparison — initial rules

Panel Guard AI can compare Tesseract OCR output against a user-supplied CSV or XLSX reference list.

## Reference file format

Use a header named one of:

- `expected_label`
- `wire_label`
- `label`
- `wire number`
- `wire_number`

Each subsequent non-empty row in that column is treated as an expected label. XLSX reads the active worksheet.

A sample is available at [sample_wire_reference.csv](../examples/sample_wire_reference.csv).

## Matching rules

- An expected label can match as a complete token within an OCR line, even when other text appears beside it.
- Matching requires token boundaries; `W101` does not match `W101A` or `W1012`.
- It ignores letter case and whitespace and does **not** silently replace O with 0, I with 1, or make fuzzy guesses.
- Duplicate identifiers with identical reference regions are collapsed after normalization. Conflicting locations for the same identifier are rejected.

## Optional location checks

Add columns `left_pct`, `top_pct`, `right_pct` and `bottom_pct` to the CSV or Excel reference. The [sample list](../showcase/reference.csv) uses percentages of the full, upright image, measured from its upper left. Supply all four edges as numbers from 0 to 100, or leave all four blank to compare that identifier by text only.

The center of each OCR box for the identifier must be inside the expected rectangle, including its edges. The app checks an individual word's own box even if several labels share a line. A label spanning an entire line of words uses their enclosing rectangle. If the same identifier appears twice, every occurrence must be in the expected region. A recognized label outside its region does not count as an extra or as an unread label.

Use a reference made for the same view. Resizing the image preserves percentage coordinates. Cropping, changing camera angle or moving a panel within the frame can create position alerts. The check does not align blueprints automatically. Older scans may lack upright dimensions. Rescan the original photo before relying on a position check. Previously saved comparisons are historical and require a new comparison to use this feature.

## Status meanings

- `MATCHED` means the text matched and any supplied location passed.
- `POSITION_REVIEW` means the text was read, but a box was outside its region or coordinates were unavailable. The `position` field distinguishes `outside` from `unverified`. Amber marks a reading for review. Purple outlines the expected region.
- `position_review_count` is included in the summary's `review_count`.
- `NOT_FOUND_IN_OCR_REVIEW`: no exact OCR line match; this is not proof that a wire or component is missing.
- OCR lines not matching any expected label are listed separately for review.
- Each comparison JSON records the SHA-256 digest of the exact reference file used, so individual photo results can be traced to their input.

This is deliberately conservative. A label split across multiple OCR lines can be missed. Additional unrelated OCR text on a line is not itself treated as a mismatch when an expected label is present on that line. A matching label does not prove physical identity, wiring connectivity, continuity, or electrical safety. Do not use these results as an electrical safety certification.

## Python usage

```python
from desktop.services.reference_compare import compare_ocr_to_reference, save_comparison_report

report = compare_ocr_to_reference(
    "path/to/ocr_result.json",
    "path/to/wire_reference.csv",
)
save_comparison_report(report, "path/to/inspection/results")
```

## Saved reference documents

When a CSV/XLSX file is selected in **New inspection**, the app validates the label column and at least one usable label. Files larger than 20 MB, empty files, unsupported formats and invalid workbooks are rejected. Once an inspection workspace exists, a copy is stored under `references/` with a `reference_document.json` manifest containing the original filename, stored filename, format, byte size, unique-label count, UTC import time and SHA-256 digest. If the reference is selected before the first photograph, the validated source is copied into the workspace as soon as that workspace is created.

The manifest contains no absolute source path. The loader checks that the stored filename stays inside the references folder, verifies the SHA-256 digest and revalidates the label count before using the saved copy. Reports include the original filename, label count and digest so the approved input can be identified later. If the saved file is missing or modified, the report records a warning rather than treating it as trusted input.

This improves traceability but does not make reference content authoritative: the user remains responsible for selecting the approved drawing/list revision, and OCR matches still require visual verification.
