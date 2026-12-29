(() => {
  "use strict";
  const TOKEN_KEY = "mathos.githubToken";
  const REPOSITORY_KEY = "mathos.repository";
  const SAVED_AT_KEY = "mathos.savedAt";

  function saveConnection(storage, repository, token, savedAt = new Date().toISOString()) {
    const normalizedRepository = repository.trim();
    const normalizedToken = token.trim();
    if (!/^[\w.-]+\/[\w.-]+$/.test(normalizedRepository)) {
      throw new Error("Enter a repository as owner/name.");
    }
    if (!normalizedToken) {
      throw new Error("Enter a GitHub token before saving.");
    }
    storage.setItem(REPOSITORY_KEY, normalizedRepository);
    storage.setItem(TOKEN_KEY, normalizedToken);
    storage.setItem(SAVED_AT_KEY, savedAt);
    return { repository: normalizedRepository, savedAt, tokenSaved: true };
  }

  function clearConnection(storage) {
    storage.removeItem(TOKEN_KEY);
    storage.removeItem(REPOSITORY_KEY);
    storage.removeItem(SAVED_AT_KEY);
  }

  function formatGitHubDiagnostic(status, endpoint, detail = "") {
    const suffix = detail ? ` Details: ${detail}` : "";
    if (status === 401) {
      return `FAIL ${endpoint}: HTTP 401 — invalid, expired, or revoked token. Create a new fine-grained token.${suffix}`;
    }
    if (status === 403) {
      return `FAIL ${endpoint}: HTTP 403 — token may lack Actions read permission to inspect workflows, Actions write permission to dispatch, or access because its resource owner does not match this repository.${suffix}`;
    }
    if (status === 404) {
      return `FAIL ${endpoint}: HTTP 404 — repository owner/name or workflow filename is wrong, or the repository is not visible to this token.${suffix}`;
    }
    if (status === 0) {
      return `FAIL ${endpoint}: network error — check connectivity and browser access to api.github.com.${suffix}`;
    }
    return `FAIL ${endpoint}: HTTP ${status} — GitHub request failed.${suffix}`;
  }

  const helpers = {
    TOKEN_KEY,
    REPOSITORY_KEY,
    SAVED_AT_KEY,
    saveConnection,
    clearConnection,
    formatGitHubDiagnostic
  };
  if (typeof module !== "undefined" && module.exports) module.exports = helpers;
  if (typeof window !== "undefined") window.MathosUIHelpers = helpers;
})();
