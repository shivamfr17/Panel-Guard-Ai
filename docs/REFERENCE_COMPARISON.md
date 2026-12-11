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

- The first implementation compares complete OCR lines to expected labels.
- It ignores letter case and whitespace only.
- It does **not** silently replace O with 0, I with 1, or make fuzzy guesses.
- Duplicate expected labels are collapsed after normalization.

## Status meanings

- `MATCHED`: exact normalized OCR line match found; a person must still verify the reading in the image.
- `NOT_FOUND_IN_OCR_REVIEW`: no exact OCR line match; this is not proof that a wire or component is missing.
- OCR lines not matching any expected label are listed separately for review.

This is deliberately conservative. A label split across multiple OCR lines can be missed. A matching label does not prove physical identity, wiring connectivity, continuity, or electrical safety. Do not use these results as an electrical safety certification.

## Python usage

```python
from desktop.services.reference_compare import compare_ocr_to_reference, save_comparison_report

report = compare_ocr_to_reference(
    "path/to/ocr_result.json",
    "path/to/wire_reference.csv",
)
save_comparison_report(report, "path/to/inspection/results")
```

The comparison module is implemented but not yet connected to the desktop screen or tested on the target Windows laptop.
