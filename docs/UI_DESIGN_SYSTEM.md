# Panel Guard AI — PDF Blueprint UI

This document is the implementation reference for the screen layout in the supplied 10-page PDF. The PDF blueprint takes precedence over earlier dashboard and inspection mockups.

## Home

The Home screen uses the page 1 blue upper gradient fading into charcoal, the title "Home" and large rounded tiles. Use only real Panel Guard AI destinations: New inspection, Inspection history and Settings. Do not copy the unrelated AtlasOS documentation/community tiles or the Favorites/Profiles placeholders.

## Inspection appearance

The inspection workspace uses a white background, black text and the muted blue-grey fill `#CBD3DC` for the large upload and image areas. Upload and image areas have rounded corners. Keep the layout open and plain: do not add metric cards, summary cards, extra panels, decorative containers, extra boxes, side-by-side analytics, tabs or feature dashboards to the PDF workflow.

The existing application navigation, History and Settings remain available outside the inspection content. Each inspection step below must be a separate screen in a QStackedWidget, not a continuous vertical canvas. Do not wrap the inspection stack in an outer QScrollArea. Use a compact Back control and a contextual next/action control to move between screens; scrolling is allowed only inside image zoom/pan areas and text viewers when their content needs it.

## Required inspection sequence

1. **Upload image** — two large choices only: upload an image from the local device, or upload a camera/mobile photo using the QR code.
2. **Image preview** — show the uploaded image large and centred, with zoom in/out. Show the paragraph/OCR text below it. Place **Read text (OCR)** and **Compare with reference** below the image. Keep these as simple actions, not extra cards.
3. **Defects** — one large, zoomable image preview with a simple **Suggest components** action. Show that component proposals are unverified candidates and that wire-defect scanning is unavailable until a validated wire-damage model is installed. Draw only genuine candidate overlays and label them accurately.
4. **Defect details** — one text area containing any unverified component-candidate label, model proposal score and image coordinates. State that no validated wire-defect model is available; do not present candidate labels as wire damage or confirmed defects.
5. **Reference inspection** — two upload choices only: upload reference photo and upload CSV file.
6. **Processing** — one large processing area with the processing state and progress. Show the local processing/GPU state here rather than adding extra status cards.
7. **Result** — one large annotated output image. Green boxes indicate OCR labels matched to the reference; red boxes indicate labels not in the reference; orange boxes indicate uncertain labels that need manual review.
8. **All text values** — one large text area containing extracted text and saved inspection findings.
9. **PDF report** — one **make a pdf report** action.

## Behaviour and evidence rules

- Preserve original photographs. Store annotations as derived images; never draw on or overwrite the original.
- Zoom is available independently for the original, defects preview and result image.
- The CSV reference drives automated label matching. The reference photograph is retained for manual visual context; it is not described as automatically compared.
- Green, red and orange describe OCR-to-reference label status only. They do not certify physical component condition or electrical safety.
- Component proposals are not confirmed wire defects. Do not show fabricated red wire-defect boxes if a validated wire-defect model is absent. Label model scores as proposal scores, not defect probability.
- The PDF report is generated from saved inspection evidence and findings.

## Colour and typography

- Home: blue upper gradient and charcoal lower background, as shown on page 1.
- Inspection canvas: white `#FFFFFF`.
- Large upload/image/detail surfaces: blue-grey `#CBD3DC`.
- Primary text: near-black `#111111`.
- Use large bold black section titles, simple body text and no decorative UI chrome.
- Use green `#15803D`, red `#B91C1C` and orange `#B45309` only for the three comparison states.

## Implementation boundary

The redesign changes the visible PySide6 interface while retaining the existing local OCR, reference comparison, report, history, backup and diagnostics services. A GPU being detected is not proof that a particular model is ready. Wire-condition detection remains unavailable unless a validated local wire-defect checkpoint and representative labelled validation data are present.
