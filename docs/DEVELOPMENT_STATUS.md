# Development continuity status

Snapshot recovered on 2026-12-29. This is the current handover record; use the live branch, pull request, and Actions results linked below for any newer state. `IMPLEMENTATION_STATUS.md` is an older milestone snapshot from 2026-12-15 and should not override newer code or evidence.

## Current development state

- Repository default branch: `main`, whose recovered tip was `2ba1b716ec0104b03dd7311d50aa98fb3598307b`.
- Latest active product development line: [`training/component-closeups`](https://github.com/shivamfr17/Panel-Guard-Ai/tree/training/component-closeups), app-code tip `596933bb7fc21de9819445ef8e32087eababb110`, based on [`development/showcase-ready`](https://github.com/shivamfr17/Panel-Guard-Ai/tree/development/showcase-ready) at `ab4d26255ce9ddb043da4ee5165052b99ed950b6`. Its current head `c8076cd83364cd1a92c3024eeb8e218a25290a59` contains continuity documentation only; no app/model code changed after the app-code tip.
- Separate model-data research branch: [`research/cc-by-wiring-fault-pilot`](https://github.com/shivamfr17/Panel-Guard-Ai/tree/research/cc-by-wiring-fault-pilot) at `107df33aedf11d658e3aaced3c6c949919edaa3f`. It is not a PR and is not integrated into the product line.
- [PR #44](https://github.com/shivamfr17/Panel-Guard-Ai/pull/44) is open as a draft. It expands an optional YOLO11n close-up preview to 20 classes and includes recent startup-readiness and QR-browser scan updates. Do not treat the draft as merged.
- [PR #45](https://github.com/shivamfr17/Panel-Guard-Ai/pull/45) is also open as a draft, from `feature/product-download-site` at `84526ba4b40196eec110819541ccf814b15dc229` to `development/showcase-ready`. It implements the product download site separately from PR #44; it is not merged or deployed.
- [PR #43](https://github.com/shivamfr17/Panel-Guard-Ai/pull/43) merged to the development line on 2026-12-27 with a separate eight-class cable-defect training pilot. [PR #39](https://github.com/shivamfr17/Panel-Guard-Ai/pull/39) merged to `main` on 2026-12-18 and contains UI/mobile reliability work. PR #42 remains open from `development/showcase-ready` to `main`; it is not the base for PR #44.
- Other open work recovered: PR #40 documents release-readiness evidence and blockers; PR #41 covers the offline inspection showcase; PRs #22 and #23 are older branches based on `main`. PR #40 warns these older code branches diverge; reconcile them against current development before any integration.

## Preserved, verified product work

- Desktop inspection workflow, local image intake, OCR, reference-document comparison, marked images, QC review lifecycle, and local PDF/JSON reports are present in the current development line.
- Optional Ollama/Qwen visual review remains local-first. The Android companion and QR browser support local photo transfer and scan selection; physical phone/LAN acceptance is not established by CI.
- The Windows installer and in-app updater are implemented. CI installer lifecycle checks do not replace acceptance on a clean physical Windows 10/11 machine.
- The installed component detector remains separate from the optional research preview. Cable defects use a separate checkpoint. Do not package experimental component or cable weights or claim field accuracy based on the current research sets.
- The latest component research notes report weak results on installed breakers and explicitly keep automatic tiling and experimental checkpoints out of the installed app. Preserve those limits and the existing evaluation holdouts.
- `preview/index.html` is an existing browser-only interface mock, not the inspection application or a product download site. Preserve it; it does not provide a real download or durable release.

## Latest verified checks

For PR #44 at feature tip `596933bb7fc21de9819445ef8e32087eababb110`:

- [Quality workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52485732068): Linux 355 passed, 3 skipped; Windows 358 passed.
- [Android APK workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52485732018): passed.
- [Windows installer workflow](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52485731888): passed for the app-code tip. Its installer artifact is 4,342,813,911 bytes and expires 2027-01-28; this is a temporary CI artifact, not a permanent public release.
- A local targeted pytest replay was unavailable in this session because `pytest` is not installed. The GitHub CI results above are the verification evidence; no local pass is claimed.
- PR-triggered quality-check runs for later documentation-only commits on PR #44 and the website PR #45 ended as `action_required` with no jobs. A manual `workflow_dispatch` run for the exact website commit passed both Windows and Linux jobs: [run 52496488427](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52496488427).
- The website branch's four dependency-free product-site regression tests passed on Windows and Linux at `84526ba`: [run 52498717466](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52498717466).
- On the website branch, `node --check site/releases.js`, workflow YAML parsing, and `git diff --check` passed. Local Playwright checks confirmed the real no-release message, filtering of a simulated stable release to valid Windows installer assets, no browser-console errors, no horizontal overflow at 320px and 1440px, and visible keyboard focus.
- The research branch's eight Python unit tests, Python compilation, and workflow YAML parsing passed. Its manual CPU-training runs [52500064071](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52500064071) and [52500535297](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52500535297) both stopped before dataset audit/training: the official Mendeley S3 download endpoint returned HTTP 403 `AccessDenied`.

## Remaining work and blockers

1. The product download site is implemented on PR #45, but remains a draft and is not deployed. GitHub Pages is not configured and there are no published GitHub Releases, so there are no public downloads. Current Windows installer outputs are temporary Actions artifacts, not a durable public download.
2. Complete real-device acceptance for clean Windows install/update/uninstall and Android-to-PC QR/LAN transfer. This needs physical devices and is not replaceable by CI.
3. Before further component-model claims or promotion, obtain permission-cleared, independently sourced cabinet photos with legibly marked RCBO and single-pole breaker rows plus hard negatives (for example meters and automation equipment). Group every view/crop of a physical cabinet together and reserve fresh cabinets for final evaluation. No such new dataset was recovered.
4. The separate public wiring-fault YOLO pilot is prepared but untrained. Its CC BY 4.0 source depicts one desktop-computer wiring setup, not electrical cabinets; two cloud attempts failed at download with HTTP 403 before data or model artifacts were produced. Do not treat it as cabinet accuracy or integrate it. Search also found two promising Roboflow Universe component sets: [435 switchgear images](https://universe.roboflow.com/winsheild/switch-gear-vqhoc) and [211 electrical-panel images](https://universe.roboflow.com/bejganas-workspace-atnft/electrical-panel-nby3v), both listed as CC BY 4.0; the latter includes breaker/RCD classes. Roboflow public export requires an API key, and this session's GitHub App cannot inspect repository secrets (HTTP 403), so neither set was downloaded or trained. They are component/state datasets, not defect-annotated data; do not claim defect-detection accuracy from them.

## Exact next development task

Review PR #45 and its checks. After it is approved and merged through the normal branch flow, configure GitHub Pages to use GitHub Actions and verify a deployment from `main`; do not claim the site is live before deployment succeeds. It must continue to show no downloads until a stable GitHub Release with valid Windows installer assets is published. Separately, the next model-development task is to obtain authorized access to a Roboflow key or another openly downloadable, clearly licensed cabinet dataset; use component datasets only for component research, not defect claims. Do not reuse existing holdouts or invent labels.

## Copilot handover changes

This session refreshed the continuity record with PR #45's current head and passing Windows/Linux site tests, and recorded the separate YOLO pilot's two HTTP 403 download failures. The research branch contains an auditable training workflow but no downloaded dataset or trained weights; it is not a PR and has not been integrated into the app. Existing product branches and all PRs remain unmerged.
