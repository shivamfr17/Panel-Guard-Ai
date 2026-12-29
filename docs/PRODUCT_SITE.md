# Product download website

The static website is in `site/`. It is independent of the browser-only interface mock in `preview/`. The deployment workflow publishes the `site/` directory to GitHub Pages when it changes on `main`; the repository's Pages source must be set to **GitHub Actions**. The expected project-site URL is `https://shivamfr17.github.io/Panel-Guard-Ai/` after Pages is enabled and a deployment succeeds.

The download panel checks the public GitHub Releases API for the latest published release. If no release exists, it says so and does not present an Actions artifact as a stable download. Release asset links are built only from attached GitHub release assets. The page does not accept uploads, require an account, or send inspection data anywhere.

The site validates release dates and only renders installer links whose HTTPS URLs point to this repository's release-download route. Run the dependency-free website checks with `node --test tests/test_product_site.cjs`; the quality workflow runs them on Linux and Windows.

## Publishing an installer

1. Build and verify the Windows installer with the repository's Windows installer workflow.
2. Publish a GitHub Release only after the release's version, license and redistribution rights are confirmed.
3. Attach every installer file from the workflow artifact, including the setup executable, every `.bin` slice and the SHA-256 file. Inno Setup uses 1.5 GB slices; keep each release asset below GitHub's 2 GiB per-file release-asset limit.
4. Confirm the latest release appears on the site and that all listed downloads point to the published release. A checksum verifies file integrity but does not establish publisher identity.

GitHub Actions installer artifacts expire and are for testing; do not use their temporary URLs as product download links. See [installation instructions](INSTALLATION.md) for installing and verifying the package.
