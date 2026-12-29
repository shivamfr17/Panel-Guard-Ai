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
      asset("app-release.apk", "https://github.com/shivamfr17/Panel-Guard-Ai/releases/download/v1.1.0/app-release.apk"),
      asset("PanelGuardAI-Setup-other.exe", "https://github.com/other/project/releases/download/v1.1.0/PanelGuardAI-Setup-other.exe"),
      asset("PanelGuardAI-Setup-remote.exe", "https://example.com/PanelGuardAI-Setup-remote.exe"),
      asset("PanelGuardAI-Setup-port.exe", "https://github.com:8443/shivamfr17/Panel-Guard-Ai/releases/download/v1.1.0/PanelGuardAI-Setup-port.exe"),
    ]),
  ]);

  assert.match(result.status.textContent, /Latest public release: v1\.1\.0/);
  assert.deepEqual(
    linksUnder(result.details).map((link) => link.textContent),
    ["PanelGuardAI-Setup-1.1.0.exe", "PanelGuardAI-Setup-1.1.0-1.bin"],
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
