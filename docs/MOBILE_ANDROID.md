# Android companion

The Android companion uses the PC as the inference and inspection authority.
The app does not run component, defect or OCR models on the phone.

## Connection

1. Start the Windows app and open **New inspection**.
2. Add or create an inspection.
3. Select **Upload from phone** / **Scan with phone**.
4. Connect the phone and PC to the same trusted private Wi-Fi network.
5. Open the Companion app and scan the displayed QR code.
6. Take a photo or choose an image from the gallery.

The QR link contains a short-lived random session token. Requests require the
same token in the `X-Panel-Token` header. Stop the phone session in the desktop
app when finished. HTTP remains intentionally local-only; do not expose the
temporary receiver to the public internet.

## Processing and synchronization

Photos are uploaded over local HTTP, validated and copied into the inspection.
OCR runs in a desktop background worker. The Android app polls the desktop
for the OCR job status and displays returned text readings and confidence
scores. Desktop results remain the saved source of truth.

## Camera and gallery diagnostics

The app accepts JPG, PNG, WEBP and BMP images up to 40 MB. Camera, storage,
network or PC queue failures are shown in the app. It does not claim that a
result is an electrical defect or that the inspected panel is safe.
