from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlparse

import httpx

from math_explainer.ocr import (
    MAX_IMAGE_BYTES,
    _read_image,
    extract_image_urls,
    strip_image_markup,
)

GITHUB_IMAGE_HOSTS = {
    "github.com",
    "user-images.githubusercontent.com",
    "private-user-images.githubusercontent.com",
    "objects.githubusercontent.com",
    "githubusercontent.com",
    "raw.githubusercontent.com",
}
MAX_REDIRECTS = 4


class IssueInputError(ValueError):
    """A GitHub issue does not contain one safe, supported math input."""


def _validate_github_url(url: str) -> None:
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or parsed.hostname not in GITHUB_IMAGE_HOSTS
        or parsed.username
        or parsed.password
        or parsed.port not in (None, 443)
    ):
        raise IssueInputError("Image URLs must use an allowed HTTPS GitHub attachment host.")


def _download_image(url: str, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    headers = {"Accept": "image/*"}
    current_url = url
    try:
        with httpx.Client(timeout=30, follow_redirects=False, trust_env=False) as client:
            for _ in range(MAX_REDIRECTS + 1):
                _validate_github_url(current_url)
                with client.stream("GET", current_url, headers=headers) as response:
                    if response.is_redirect:
                        location = response.headers.get("location")
                        if not location:
                            raise IssueInputError(
                                "GitHub image redirect did not include a target."
                            )
                        current_url = str(response.url.join(location))
                        continue
                    response.raise_for_status()
                    if not response.headers.get("content-type", "").lower().startswith(
                        "image/"
                    ):
                        raise IssueInputError(
                            "GitHub attachment URL did not return an image."
                        )
                    content_length = response.headers.get("content-length")
                    if content_length:
                        try:
                            if int(content_length) > MAX_IMAGE_BYTES:
                                raise IssueInputError(
                                    "GitHub image attachment exceeds 10 MiB."
                                )
                        except ValueError as exc:
                            raise IssueInputError(
                                "GitHub image attachment has an invalid content length."
                            ) from exc
                    data = bytearray()
                    for chunk in response.iter_bytes():
                        data.extend(chunk)
                        if len(data) > MAX_IMAGE_BYTES:
                            raise IssueInputError(
                                "GitHub image attachment exceeds 10 MiB."
                            )
                destination.write_bytes(data)
                _read_image(destination)
                return destination
    except (httpx.HTTPError, OSError) as exc:
        raise IssueInputError(f"Could not download the GitHub image attachment: {exc}") from exc
    raise IssueInputError("GitHub image attachment redirected too many times.")


def parse_issue_content(title: str, body: str) -> tuple[str | None, str | None]:
    image_urls = extract_image_urls(body)
    if len(image_urls) > 1:
        raise IssueInputError("Attach only one image per issue render.")
    corrected = re.search(
        r"(?ims)^\s*#{1,6}\s*corrected\s+(?:latex|math(?:\s+text)?)\s*$\n(.*?)(?=^\s*#{1,6}\s|\Z)",
        body,
    )
    if corrected:
        problem_text = strip_image_markup(corrected.group(1)).strip()
        problem_text = re.sub(r"\A```[^\n]*\n|\n```\s*\Z", "", problem_text).strip()
        if not problem_text:
            raise IssueInputError("The Corrected LaTeX section is empty.")
        return problem_text, None
    if image_urls:
        return None, image_urls[0]
    problem_text = strip_image_markup(f"{title}\n\n{body}").strip()
    if not problem_text:
        raise IssueInputError("Issue must contain pasted math text or one image attachment.")
    return problem_text, None


def load_issue_input(
    owner: str,
    repo: str,
    issue_number: int,
    token: str | None,
    destination_dir: Path,
) -> tuple[str | None, Path | None]:
    if (
        issue_number <= 0
        or not owner
        or not repo
        or len(owner) > 39
        or len(repo) > 100
        or not re.fullmatch(r"[A-Za-z0-9_.-]+", owner)
        or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo)
    ):
        raise IssueInputError("Invalid repository or issue number.")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    url = f"https://api.github.com/repos/{owner}/{repo}/issues/{issue_number}"
    try:
        response = httpx.get(url, headers=headers, timeout=30, follow_redirects=False)
        response.raise_for_status()
        issue = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise IssueInputError(f"Could not read GitHub issue #{issue_number}: {exc}") from exc
    if not isinstance(issue, dict):
        raise IssueInputError("GitHub issue response is not a JSON object.")

    body = issue.get("body") or ""
    title = issue.get("title") or ""
    if not isinstance(body, str) or not isinstance(title, str):
        raise IssueInputError("GitHub issue title and body must be text.")
    problem_text, image_url = parse_issue_content(title, body)
    if image_url:
        image_path = _download_image(
            image_url,
            destination_dir / "issue-problem-image",
        )
        return None, image_path
    return problem_text, None
