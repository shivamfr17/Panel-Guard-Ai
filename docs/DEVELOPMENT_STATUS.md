# Development continuity status

Snapshot recovered on 2026-12-29. This is the current handover record; use the live branch, pull request, and Actions results linked below for any newer state. `IMPLEMENTATION_STATUS.md` is an older milestone snapshot from 2026-12-15 and should not override newer code or evidence.

## Current development state

- Repository default branch: `main`, whose recovered tip was `2ba1b716ec0104b03dd7311d50aa98fb3598307b`.
- Latest active development line: [`training/component-closeups`](https://github.com/shivamfr17/Panel-Guard-Ai/tree/training/component-closeups), app-code tip `596933bb7fc21de9819445ef8e32087eababb110`, based on [`development/showcase-ready`](https://github.com/shivamfr17/Panel-Guard-Ai/tree/development/showcase-ready) at `ab4d26255ce9ddb043da4ee5165052b99ed950b6`. The branch HEAD is newer because this handover added documentation-only commits; no app/model code changed after the app-code tip.
- [PR #44](https://github.com/shivamfr17/Panel-Guard-Ai/pull/44) is open as a draft. It expands an optional YOLO11n close-up preview to 20 classes and includes recent startup-readiness and QR-browser scan updates. Do not treat the draft as merged.
- [PR #45](https://github.com/shivamfr17/Panel-Guard-Ai/pull/45) is also open as a draft, from `feature/product-download-site` at `771e21028851612a84033a04b99cf8360d55ff5b` to `development/showcase-ready`. It implements the product download site separately from PR #44; it is not merged or deployed.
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
- PR-triggered quality-check runs for later documentation-only commits on PR #44 and the website PR #45 ended as `action_required` with no jobs. A manual `workflow_dispatch` run for the exact website commit is underway; see [run 52496488427](https://github.com/shivamfr17/Panel-Guard-Ai/actions/runs/52496488427) for its eventual result.
- On the website branch, `node --check site/releases.js`, workflow YAML parsing, and `git diff --check` passed. Local Playwright checks confirmed the real no-release message, filtering of a simulated stable release to valid Windows installer assets, no browser-console errors, no horizontal overflow at 320px and 1440px, and visible keyboard focus.

## Remaining work and blockers

1. The product download site is implemented on PR #45, but remains a draft and is not deployed. GitHub Pages is not configured and there are no published GitHub Releases, so there are no public downloads. Current Windows installer outputs are temporary Actions artifacts, not a durable public download.
2. Complete real-device acceptance for clean Windows install/update/uninstall and Android-to-PC QR/LAN transfer. This needs physical devices and is not replaceable by CI.
3. Before further component-model claims or promotion, obtain permission-cleared, independently sourced cabinet photos with legibly marked RCBO and single-pole breaker rows plus hard negatives (for example meters and automation equipment). Group every view/crop of a physical cabinet together and reserve fresh cabinets for final evaluation. No such new dataset was recovered in this session.

## Exact next development task

Review PR #45 and its checks. After it is approved and merged through the normal branch flow, configure GitHub Pages to use GitHub Actions and verify a deployment from `main`; do not claim the site is live before deployment succeeds. It must continue to show no downloads until a stable GitHub Release with valid Windows installer assets is published. Separately, the next model-development task is to acquire and validate the independent cabinet dataset described above; that task is blocked until suitable licensed/permission-cleared images are available. Do not reuse existing holdouts or invent labels.

## Copilot handover changes

This session recovered the active branch/PR and CI state and updated this continuity record for the product download site and PR #45. The site implementation is isolated on `feature/product-download-site`; no application code, datasets, or model weights were changed in this handover.
