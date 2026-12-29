const test = require("node:test");
const assert = require("node:assert/strict");
const {
  TOKEN_KEY,
  REPOSITORY_KEY,
  SAVED_AT_KEY,
  saveConnection,
  clearConnection,
  formatGitHubDiagnostic
} = require("../docs/ui-helpers.js");

function memoryStorage() {
  const values = new Map();
  return {
    values,
    setItem(key, value) { values.set(key, String(value)); },
    getItem(key) { return values.get(key) ?? null; },
    removeItem(key) { values.delete(key); }
  };
}

test("saving trims and persists repository, token, and timestamp", () => {
  const storage = memoryStorage();
  const saved = saveConnection(storage, " singheedarsh/mathos ", " token-value\n", "2026-12-29T00:00:00.000Z");
  assert.deepEqual(saved, {
    repository: "singheedarsh/mathos",
    savedAt: "2026-12-29T00:00:00.000Z",
    tokenSaved: true
  });
  assert.equal(storage.getItem(REPOSITORY_KEY), "singheedarsh/mathos");
  assert.equal(storage.getItem(TOKEN_KEY), "token-value");
  assert.equal(storage.getItem(SAVED_AT_KEY), "2026-12-29T00:00:00.000Z");
});

test("clearing credentials removes all saved connection state", () => {
  const storage = memoryStorage();
  saveConnection(storage, "owner/repo", "token", "2026-12-29T00:00:00.000Z");
  clearConnection(storage);
  assert.equal(storage.getItem(TOKEN_KEY), null);
  assert.equal(storage.getItem(REPOSITORY_KEY), null);
  assert.equal(storage.getItem(SAVED_AT_KEY), null);
});

test("credential save rejects incomplete values without persisting", () => {
  const storage = memoryStorage();
  assert.throws(() => saveConnection(storage, "not-a-repo", "token"), /owner\/name/);
  assert.throws(() => saveConnection(storage, "owner/repo", "  "), /GitHub token/);
  assert.equal(storage.values.size, 0);
});

test("GitHub API diagnostics distinguish auth, access, and missing resources", () => {
  assert.match(formatGitHubDiagnostic(401, "GET /repos/o/r"), /HTTP 401.*invalid, expired, or revoked token/);
  assert.match(formatGitHubDiagnostic(403, "POST /actions"), /Actions read permission.*Actions write permission.*resource owner/);
  assert.match(formatGitHubDiagnostic(404, "GET /actions/workflows"), /HTTP 404.*workflow filename/);
  assert.match(formatGitHubDiagnostic(0, "GET /repos/o/r"), /network error/);
});
