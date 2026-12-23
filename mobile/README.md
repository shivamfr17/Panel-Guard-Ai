# Panel Guard AI Android companion

Status: design only; no APK yet.

Flutter client, Python desktop service. The phone captures or selects images; the desktop performs inference and returns actual results. No cloud service required. Pair using a short-lived QR credential on a trusted private network. Require authenticated requests, bounded uploads, image decoding and validation, and per-session result access. Never disable the firewall globally. Use authenticated encrypted transport for real inspection data.

## Proposed API (not implemented)

- POST /v1/pair: exchange one-time pairing token for session credential.
- POST /v1/inspections: multipart image upload, returns inspection ID.
- GET /v1/inspections/{id}: queued, processing, complete, or failed; include per-detector availability and errors.
- GET /v1/inspections/{id}/image: annotated image.
- GET /v1/inspections/{id}/report: PDF when available.

Desktop must use the existing inspection pipeline and synchronize its UI with incoming jobs. Missing models must produce an explicit unavailable status, never fabricated detections or a safety pass. Results are advisory only.

## Release acceptance

1. Pair a physical Android phone with an installed Windows application over a private LAN.
2. Capture and upload an image and confirm it appears on the desktop.
3. Run real component and defect inference with validated local models; show unavailable status if prerequisites are missing.
4. Verify both devices display the same annotated result and report.
5. Test disconnect, reconnect, invalid credentials, malformed and oversized images.
6. Build and test a signed Android APK and updated Windows installer before publishing.
