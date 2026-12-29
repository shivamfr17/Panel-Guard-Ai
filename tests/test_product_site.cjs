const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { test } = require("node:test");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");

const source = readFileSync(join(__dirname, "../site/releases.js"), "utf8");

function makeElement(tagName) {
  return {
    tagName,
    children: [],
    dataset: {},
    hidden: false,
    append(...children) {
      this.children.push(...children);
    },
  };
}

async function renderReleases(releases, response = { ok: true, json: async () => releases }) {
  const status = makeElement("p");
  const details = makeElement("div");
  details.hidden = true;
  const errors = [];
  const document = {
    querySelector(selector) {
      if (selector === "#release-status") return status;
      if (selector === "#release-details") return details;
      throw new Error(`Unexpected selector: ${selector}`);
    },
    createElement: makeElement,
  };
  const fetch = async () => response;

  runInNewContext(source, {
    Date,
    Intl,
    Number,
    URL,
    console: { error: (...args) => errors.push(args) },
    document,
    fetch,
  });
  await new Promise((resolve) => setImmediate(resolve));
  return { status, details, errors };
}

function release(tag, publishedAt, assets = [], options = {}) {
  return {
    tag_name: tag,
    published_at: publishedAt,
    draft: options.draft ?? false,
    prerelease: options.prerelease ?? false,
    html_url: `https://github.com/shivamfr17/Panel-Guard-Ai/releases/tag/${tag}`,
    assets,
  };
}

function asset(name, url, size = 1024) {
  return { name, browser_download_url: url, size };
}

function linksUnder(element) {
  return [
    ...(element.tagName === "a" ? [element] : []),
    ...element.children.flatMap(linksUnder),
  ];
}

test("shows the no-public-release state when there are no stable releases", async () => {
  const result = await renderReleases([
    release("v2.0.0-rc1", "2026-01-03T00:00:00Z", [], { prerelease: true }),
    release("v2.0.0", "2026-01-04T00:00:00Z", [], { draft: true }),
    release("v1.9.0", "not-a-date"),
  ]);

  assert.match(result.status.textContent, /No public release has been published/);
  assert.equal(result.details.hidden, true);
});

test("lists only installer assets from the latest dated stable project release", async () => {
  const result = await renderReleases([
    release("v1.0.0", "2026-01-01T00:00:00Z", [
      asset("PanelGuardAI-Setup-1.0.0.exe", "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/v1.0.0/PanelGuardAI-Setup-1.0.0.exe"),
    ]),
    release("v2.0.0", "not-a-date", [
      asset("PanelGuardAI-Setup-2.0.0.exe", "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/v2.0.0/PanelGuardAI-Setup-2.0.0.exe"),
    ]),
    release("v1.1.0", "2026-01-02T00:00:00Z", [
      asset("PanelGuardAI-Setup-1.1.0.exe", "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/v1.1.0/PanelGuardAI-Setup-1.1.0.exe"),
      asset("PanelGuardAI-Setup-1.1.0-1.bin", "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/v1.1.0/PanelGuardAI-Setup-1.1.0-1.bin"),
      asset("PanelGuardAI-Setup-1.1.0.exe.sha256", "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/v1.1.0/PanelGuardAI-Setup-1.1.0.exe.sha256"),
      asset("app-release.apk", "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/v1.1.0/app-release.apk"),
      asset("PanelGuardAI-Setup-other.exe", "https://github.com/other/project/releases/download/v1.1.0/PanelGuardAI-Setup-other.exe"),
      asset("PanelGuardAI-Setup-remote.exe", "https://example.com/PanelGuardAI-Setup-remote.exe"),
      asset("PanelGuardAI-Setup-port.exe", "https://github.com:8443/shivamfr17/Panel-Guard-Ai/releases/download/v1.1.0/PanelGuardAI-Setup-port.exe"),
    ]),
  ]);

  assert.match(result.status.textContent, /Latest public release: v1\.1\.0/);
  assert.deepEqual(
    linksUnder(result.details).map((link) => link.textContent),
    ["PanelGuardAI-Setup-1.1.0.exe", "PanelGuardAI-Setup-1.1.0-1.bin", "PanelGuardAI-Setup-1.1.0.exe.sha256"],
  );
  assert.equal(result.details.hidden, false);
});

test("rejects release pages outside the project", async () => {
  const result = await renderReleases([
    {
      ...release("v1.0.0", "2026-01-01T00:00:00Z"),
      html_url: "https://github.com/other/project/releases/tag/v1.0.0",
    },
  ]);

  assert.equal(result.status.dataset.state, "error");
  assert.match(result.status.textContent, /Could not check GitHub Releases/);
  assert.equal(result.details.hidden, true);
  assert.equal(result.errors.length, 1);
});

test("reports a failed Releases API response without rendering downloads", async () => {
  const result = await renderReleases([], { ok: false, status: 503 });

  assert.equal(result.status.dataset.state, "error");
  assert.match(result.status.textContent, /Could not check GitHub Releases/);
  assert.equal(result.details.hidden, true);
});

function windowsRelease(version, day, disks = [1]) {
  const tag = "v" + version;
  const prefix = "PanelGuardAI-Setup-" + version;
  const url = "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/" + tag + "/";
  const names = [prefix + ".exe.sha256", ...disks.map(n => prefix + "-" + n + ".bin"), prefix + ".exe"];
  return release(tag, day, names.map(name => asset(name, url + name)));
}

test("keeps older versions separate, newest first, and sorts numbered disks numerically", async () => {
  const older = windowsRelease("1.0.0", "2026-01-01");
  const newer = windowsRelease("1.1.0", "2026-01-02", [10, 4, 2, 3, 1, 5, 6, 9, 7, 8]);
  const { details } = await renderReleases([older, newer]);
  assert.equal(details.children.length, 2);
  const [first, second] = details.children;
  assert.equal(first.tagName, "details");
  assert.equal(first.open, true);
  assert.equal(second.open, false);
  assert.match(first.children[0].textContent, /v1\.1\.0.*12 files.*12\.0 KiB/);
  assert.match(second.children[0].textContent, /v1\.0\.0/);
  const links = linksUnder(first);
  assert.equal(links.length, 12);
  assert.ok(links.every(link => link.href.includes("/v1.1.0/")));
  assert.match(links[2].textContent, /-2\.bin$/);
  assert.match(links[10].textContent, /-10\.bin$/);
  assert.match(links[11].textContent, /\.exe\.sha256$/);
});

test("latest release with a missing disk does not hide a previous installer", async () => {
  const { status, details } = await renderReleases([
    windowsRelease("2.0.0", "2026-01-02", [1, 3]),
    windowsRelease("1.0.0", "2026-01-01"),
  ]);
  assert.match(status.textContent, /v2\.0\.0.*missing.*Earlier versions/);
  assert.equal(details.children.length, 1);
  assert.equal(details.children[0].open, true);
  assert.equal(linksUnder(details).length, 3);
  assert.ok(linksUnder(details).every(link => link.href.includes("/v1.0.0/")));
});

test("never offers orphaned parts, missing checksums, duplicate or empty assets", async () => {
  for (const change of [
    files => files.pop(), files => files.shift(), files => files.splice(1, 1),
    files => files.push(files[1]), files => { files[1].size = 0; },
    files => { files[1].state = "starter"; },
  ]) {
    const entry = windowsRelease("1.0.0", "2026-01-01");
    change(entry.assets);
    const { status, details } = await renderReleases([entry]);
    assert.match(status.textContent, /missing or inconsistent/);
    assert.equal(details.hidden, true);
    assert.equal(linksUnder(details).length, 0);
  }
});

test("validates tag, project, filename and HTTPS route for the advertised executable", async () => {
  for (const change of [
    url => url.replace("v1.0.0", "v2.0.0"),
    url => url.replace("https:", "http:"),
    url => url.replace("shivamfr17", "other"),
    url => url.replace(".exe", ".zip"),
    url => url + "?target=other",
    url => url.replace(".exe", "%2Ffile.exe"),
  ]) {
    const entry = windowsRelease("1.0.0", "2026-01-01");
    const exe = entry.assets.at(-1);
    exe.browser_download_url = change(exe.browser_download_url);
    const { details } = await renderReleases([entry]);
    assert.equal(linksUnder(details).length, 0);
  }
});
