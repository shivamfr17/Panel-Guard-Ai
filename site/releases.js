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
      && !url.search && !url.hash
      && pathPattern.test(url.pathname);
  } catch {
    return false;
  }
}

function formatSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "Size unavailable";
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} GiB`;
  if (bytes >= 1024 ** 2) return `${(bytes / 1024 ** 2).toFixed(1)} MiB`;
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${bytes} bytes`;
}

function matchesRelease(url, pattern, tag, name) {
  if (!isGitHubReleaseUrl(url, pattern) || !tag) return false;
  try {
    const parts = new URL(url).pathname.split("/").map(decodeURIComponent);
    return name ? parts.at(-2) === tag && parts.at(-1) === name : parts.at(-1) === tag;
  } catch {
    return false;
  }
}

// Inno Setup produces one executable, an executable checksum and numbered disks.
// Never combine versions or offer a partial list when a middle disk is missing.
function installerFiles(release) {
  if (!Array.isArray(release.assets)) return [];
  const files = new Map();
  for (const asset of release.assets) {
    if (typeof asset?.name !== "string" || !/^PanelGuardAI-Setup-[\w.-]+(?:\.exe|\.bin|\.exe\.sha256)$/i.test(asset.name)) continue;
    if (!matchesRelease(asset.browser_download_url, releaseAssetPattern, release.tag_name, asset.name)) {
      if (asset.name.endsWith(".bin")) return [];
      continue;
    }
    if (files.has(asset.name) || !Number.isSafeInteger(asset.size) || asset.size <= 0
      || (asset.state && asset.state !== "uploaded")) return [];
    files.set(asset.name, asset);
  }

  const setups = [...files.keys()].filter(name => name.endsWith(".exe"));
  if (setups.length !== 1) return [];
  const setup = setups[0];
  const stem = setup.slice(0, -4);
  const checksum = files.get(setup + ".sha256");
  const version = /^v?(\d+\.\d+\.\d+)$/i.exec(release.tag_name);
  if (!checksum || (version && stem !== "PanelGuardAI-Setup-" + version[1])) return [];

  const parts = [...files.values()].filter(asset =>
    asset.name.startsWith(stem + "-") && asset.name.endsWith(".bin"));
  if (!parts.length) return [];
  const ordered = [files.get(setup)];
  for (let n = 1; n <= parts.length; n++) {
    const part = files.get(stem + "-" + n + ".bin");
    if (!part) return [];
    ordered.push(part);
  }
  return [...ordered, checksum];
}

function createAssetLink(asset) {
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
    const stable = releases
      .filter((entry) => entry && entry.draft !== true && entry.prerelease !== true)
      .map((entry) => ({ entry, publishedAt: Date.parse(entry.published_at) }))
      .filter(({ publishedAt }) => Number.isFinite(publishedAt))
      .sort((left, right) => right.publishedAt - left.publishedAt);
    if (!stable.length) {
      setStatus("No public release has been published yet. Windows downloads will appear here after publication.");
      return;
    }

    const dates = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });
    let listed = 0;
    let latestListed = false;
    for (const { entry, publishedAt } of stable) {
      if (typeof entry.tag_name !== "string"
        || !matchesRelease(entry.html_url, releasePagePattern, entry.tag_name)) continue;
      const files = installerFiles(entry);
      if (!files.length) continue;

      const group = document.createElement("details");
      group.className = "release-version";
      group.open = listed === 0;
      group.name = "windows-versions";
      const summary = document.createElement("summary");
      const total = files.reduce((sum, file) => sum + file.size, 0);
      summary.textContent = [entry.tag_name, dates.format(publishedAt),
        files.length + " files", formatSize(total)].join(" · ");
      const list = document.createElement("ul");
      list.className = "asset-list";
      list.append(...files.map(createAssetLink));
      group.append(summary, list);
      releaseDetails.append(group);
      if (entry === stable[0].entry) latestListed = true;
      listed++;
    }

    const latest = stable[0];
    if (typeof latest.entry.tag_name !== "string"
      || !matchesRelease(latest.entry.html_url, releasePagePattern, latest.entry.tag_name)) {
      if (!listed) throw new Error("Invalid release details.");
      setStatus("Could not verify the newest release. Earlier Windows downloads are listed below.");
    } else {
      const label = "Latest public release: " + latest.entry.tag_name + ", published "
        + dates.format(latest.publishedAt) + ".";
      setStatus(latestListed ? label :
        label + " Windows installer files are missing or inconsistent for this version."
        + (listed ? " Earlier versions are listed below." : ""));
    }
    releaseDetails.hidden = listed === 0;
  } catch (error) {
    console.error("Could not check the latest Panel Guard AI release.", error);
    setStatus("Could not check GitHub Releases right now. Use the release history link below to verify downloads.", "error");
  }
}

loadLatestRelease();
