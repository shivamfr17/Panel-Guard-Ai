const releaseStatus = document.querySelector("#release-status");
const releaseDetails = document.querySelector("#release-details");
const releasesUrl = "https://api.github.com/repos/shivamfr17/Panel-Guard-Ai/releases?per_page=100";
const releaseHistoryUrl = "https://github.com/shivamfr17/Panel-Guard-Ai/releases";
const releasePagePattern = /^\/shivamfr17\/Panel-Guard-Ai\/releases\/tag\/[^/]+$/;
const releaseAssetPattern = /^\/shivamfr17\/Panel-Guard-Ai\/releases\/download\/[^/]+\/[^/]+$/;

function setStatus(message, state = "info") {
  releaseStatus.textContent = message;
  releaseStatus.dataset.state = state;
}

function isGitHubReleaseUrl(value, pathPattern) {
  try {
    const url = new URL(value);
    return url.origin === "https://github.com"
      && !url.username
      && !url.password
      && pathPattern.test(url.pathname);
  } catch {
    return false;
  }
}

function formatSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "Size unavailable";
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${bytes} bytes`;
}

function isWindowsInstallerAsset(asset) {
  return typeof asset?.name === "string"
    && /^PanelGuardAI-Setup-[\w.-]+(?:\.exe|\.bin|\.exe\.sha256)$/i.test(asset.name);
}

function createAssetLink(asset) {
  if (!isWindowsInstallerAsset(asset) || !isGitHubReleaseUrl(asset.browser_download_url, releaseAssetPattern)) {
    return null;
  }

  const item = document.createElement("li");
  const link = document.createElement("a");
  link.href = asset.browser_download_url;
  link.textContent = asset.name;
  link.target = "_blank";
  link.rel = "noopener noreferrer";

  const size = document.createElement("span");
  size.className = "asset-size";
  size.textContent = formatSize(asset.size);
  item.append(link, size);
  return item;
}

async function loadLatestRelease() {
  try {
    const response = await fetch(releasesUrl, {
      headers: { Accept: "application/vnd.github+json" },
    });
    if (!response.ok) {
      throw new Error(`GitHub Releases returned HTTP ${response.status}.`);
    }

    const releases = await response.json();
    if (!Array.isArray(releases)) {
      throw new Error("The GitHub Releases response was not a release list.");
    }
    const release = releases
      .filter((entry) => entry && entry.draft !== true && entry.prerelease !== true)
      .map((entry) => ({ entry, publishedAt: Date.parse(entry.published_at) }))
      .filter(({ publishedAt }) => Number.isFinite(publishedAt))
      .sort((left, right) => right.publishedAt - left.publishedAt)[0]?.entry;
    if (!release) {
      setStatus("No public release has been published yet. Installer artifacts from Actions are temporary testing downloads, not stable product releases.");
      return;
    }
    if (typeof release.tag_name !== "string" || !isGitHubReleaseUrl(release.html_url, releasePagePattern)) {
      throw new Error("The latest release response did not contain valid release details.");
    }

    const assets = Array.isArray(release.assets)
      ? release.assets.map(createAssetLink).filter(Boolean)
      : [];
    if (assets.length === 0) {
      setStatus(`Release ${release.tag_name} is published, but it has no Windows installer files.`);
    } else {
      const published = release.published_at
        ? new Date(release.published_at)
        : null;
      const dateText = published && !Number.isNaN(published.valueOf())
        ? `, published ${new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(published)}`
        : "";
      setStatus(`Latest public release: ${release.tag_name}${dateText}.`);

      const heading = document.createElement("h3");
      heading.className = "release-title";
      heading.textContent = "Files attached to this release";
      const list = document.createElement("ul");
      list.className = "asset-list";
      list.append(...assets);
      releaseDetails.append(heading, list);
      releaseDetails.hidden = false;
    }

    if (assets.length === 0) {
      const releaseLink = document.createElement("a");
      releaseLink.href = release.html_url;
      releaseLink.textContent = "Open release details on GitHub";
      releaseLink.target = "_blank";
      releaseLink.rel = "noopener noreferrer";
      releaseDetails.append(releaseLink);
      releaseDetails.hidden = false;
    }
  } catch (error) {
    console.error("Could not check the latest Panel Guard AI release.", error);
    setStatus("Could not check GitHub Releases right now. Use the release history link below to verify downloads.", "error");
  }
}

loadLatestRelease();
