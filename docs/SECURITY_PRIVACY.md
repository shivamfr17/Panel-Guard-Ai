# Security and privacy notes

Last reviewed: 2026-12-28

## Data handling

Panel Guard AI is designed as an offline-first desktop application. Imported photographs, reference documents, OCR output, model observations, review decisions, SQLite records and generated reports are stored in the current user's application-data directory.

Typical data locations:

- Windows: `%LOCALAPPDATA%\Panel Guard AI\`
- macOS: `~/Library/Application Support/Panel Guard AI/`
- Linux: `$XDG_DATA_HOME/Panel Guard AI/`, or `~/.local/share/Panel Guard AI/` when XDG_DATA_HOME is unset.

The application does not include an account system, analytics SDK, advertising SDK or automatic cloud upload feature. PDF and JSON reports are created locally; they leave the computer only if the user chooses to share or upload them.

## Local AI boundary

The Qwen3-VL integration sends a resized in-memory copy of the selected photograph and optional saved OCR/reference context to the Ollama service at `127.0.0.1:11434`. It does not call a hosted model API. Ollama and its model must be installed locally by the user. Local software, administrator access, malware or another process on the same computer may still access local data; loopback is not a security boundary against a compromised computer.

The Qwen integration limits source photographs to 40 MB, context files to 4 MB, individual context strings to 240 characters, the assembled prompt to 64 KB, the response to 4 MB and the request timeout to 900 seconds maximum. The default timeout is 240 seconds. Model output is treated as untrusted text and HTML-escaped before display.

## Internet use

The optional source launcher can contact GitHub to fetch updates and can use winget/pip to install Python, Tesseract and project dependencies. Those setup/update operations require internet access. The packaged desktop app's ordinary image import, OCR (with local Tesseract), reference comparison, SQLite history and report generation are local operations. The local Qwen review requires the local Ollama service.

The Windows **Check for updates** button contacts the public GitHub API over HTTPS. Requests include the repository, branch, commit IDs and file IDs. No inspection data, credentials or photos are sent. Normal launches do not check online. The updater checks branch ancestry, the repository's quality workflow and file hashes before staging desktop code under `%LOCALAPPDATA%\PanelGuardAI-Updates`. Stored archives are checked again on launch.

Updates run with your Windows account permissions. This mechanism trusts the GitHub repository, its maintainers and its workflows. Hash checks detect damaged downloads. They do not provide independent publisher signatures or protection against someone who controls that account or repository. Install only changes from a branch you trust.

## Storage and deletion

Application data is stored under the current user's profile. The Windows uninstaller intentionally leaves the user's inspection database, photographs, references and reports intact so uninstalling the program does not silently destroy project records.

To permanently remove local application data, first export anything that must be retained, close Panel Guard AI and delete the entire `Panel Guard AI` folder from the applicable location above. This permanently removes local inspections, original photographs, reference copies, analysis outputs and the SQLite database. This action is separate from uninstalling the application.

## Backup and restore

Use **Settings → Inspection data → Create backup** to save a ZIP containing a consistent SQLite database snapshot and all files under the inspections folder, including photographs, reference copies and saved reports/results. Each archived file has a recorded byte size and SHA-256 checksum. Creating a backup never overwrites an existing file.

Choose **Restore backup** on a new or empty app profile. Restore validates archive paths, file counts and sizes, checks every checksum, verifies the SQLite integrity and foreign-key constraints, and stages the files before installing them. It refuses to restore when the current profile already contains inspections or files; it does not merge or overwrite existing workspaces.

Backup ZIP files are **not encrypted or digitally signed**. SHA-256 checksums help detect damage or changes relative to the manifest, but do not prove who created the backup. Protect backup files and storage media as carefully as the source cabinet photographs and drawings. Keep an additional copy on a separate protected drive.

## Security controls currently implemented

- Image import validates the extension, byte size, decoded image integrity and maximum pixel count.
- Reference files are restricted to CSV/XLSX, size-limited, structurally validated and copied into the workspace with a SHA-256 integrity manifest.
- Saved reference filenames are checked against path traversal; the stored file hash and label count are revalidated before reuse.
- Model-generated text is length-limited, schema-validated and HTML-escaped before it is rendered in the UI.
- Visual review communicates only with the fixed loopback Ollama endpoint; it does not accept a user-supplied remote URL.
- Local visual-review request context and response sizes are bounded.
- SQLite uses parameterized queries and foreign-key enforcement.
- The Windows release builder runs a packaged startup check and exercises silent install, installed startup, uninstall and user-data preservation.

## Known limitations and user responsibilities

- Inspection folders and the SQLite database are not encrypted by Panel Guard AI. Use full-disk encryption and a protected operating-system account on computers containing sensitive cabinet photographs or drawings.
- There is no application password, per-inspection access control, secure erase, signed auto-updater or tamper-proof audit log.
- A local administrator or malware running as the same user may read or alter inspection data.
- SHA-256 manifests detect accidental or unauthorized file changes only when the manifest itself is trusted; they are not digital signatures.
- The update launcher uses Git and package managers. Review source and release provenance before running updates on sensitive systems.
- Security review is not a penetration test or independent certification. Do not use Panel Guard AI as the sole basis for electrical safety decisions.

Report suspected security issues privately to the repository maintainer rather than posting sensitive cabinet images, customer data or credentials in a public issue.
