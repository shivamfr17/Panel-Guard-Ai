# Android companion

The Android companion uses the PC as the inference and inspection authority.
The app does not run component, defect or OCR models on the phone.

## Connection

1. Start the Windows app and open **New inspection**.
2. Add or create an inspection.
3. Select **Upload from phone** / **Scan with phone**.
4. Connect the phone and PC to the same trusted private Wi-Fi network.
5. Scan the displayed QR code in Companion or open it in a phone browser.
6. Choose **Scan on PC**, then take a photo or choose one from the gallery.
7. Keep the session open while the PC processes the photo. Review the marked image on both devices.

For an installed PC with the update feature, use **Settings → Check for updates → Install update** and restart the app before pairing. The browser gets its controls from the PC. Android Companion 0.2 adds the scan menu in the APK. Older companion or desktop builds use OCR only.

The QR link contains a short-lived random session token. Requests require the
same token in the `X-Panel-Token` header. Stop the phone session in the desktop
app when finished. HTTP remains intentionally local-only; do not expose the
temporary receiver to the public internet.

## Processing and synchronization

Photos are uploaded over local HTTP, validated and copied into the inspection.
The Windows app advertises available scans at pairing time. The QR browser checks again during startup and when you return to the page. Tap **Refresh scans** to update the list without losing selected photos. If a detector becomes unavailable, choose a scan again. Reconnect the Android app after changing models or finishing diagnostics.

- **Read labels (OCR)** uses Tesseract.
- **Components · Grounding DINO** returns general visual suggestions for review.
- **Components · Panel YOLO** uses the installed checkpoint. The bundled pilot covers fuses only.
- **Cable damage · YOLO** requires a separate cable checkpoint. The default installer omits it.

The desktop queues scans per photo and saves the source and results locally. The phone receives a reduced marked preview, labels and scores. In the browser, tap a suggestion to highlight its region. Conflicting breaker labels retain their individual scores. A scan with no suggestions can still miss components or damage.

The Android artifact is a test build using debug signing. The browser option also works if Android cannot upgrade a differently signed test build.

## Camera and gallery diagnostics

The app accepts JPG, PNG, WEBP and BMP images up to 40 MB. Camera, storage,
network or PC queue failures are shown in the app. It does not claim that a
result is an electrical defect or that the inspected panel is safe.
