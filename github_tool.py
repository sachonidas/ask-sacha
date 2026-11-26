"""Client tool: look up one of Sacha's public GitHub repositories.

Runs on the laptop (not on ElevenLabs' servers). The agent calls it by name,
the SDK invokes `get_github_repo(parameters)` and sends the return value back
to the agent as the tool result.
"""

import re

import requests

GITHUB_USER = "sachonidas"
API = "https://api.github.com"
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "ask-sacha-demo"}
TIMEOUT = 8  # seconds; the agent waits up to response_timeout_secs for us


def _commit_count(r: requests.Response) -> int | None:
    """Total commits on the default branch without paginating.

    With per_page=1, GitHub returns one commit per page, so the page number in
    the `rel="last"` Link header equals the total number of commits.
    """
    if r.status_code != 200:
        return None
    match = re.search(r'[?&]page=(\d+)>; rel="last"', r.headers.get("Link", ""))
    return int(match.group(1)) if match else len(r.json())


def get_github_repo(parameters: dict) -> dict:
    """Handler registered with ClientTools. Never raises: errors become data.

    The docs warn that an uncaught exception's message is sent to the agent,
    which might read it aloud, so every failure path returns a clean dict.
    """
    name = str(parameters.get("name", "")).strip()
    # Only allow plain repo names: the LLM controls this input.
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", name):
        return {"error": f"Invalid repository name: {name!r}"}

    try:
        r = requests.get(f"{API}/repos/{GITHUB_USER}/{name}", headers=HEADERS, timeout=TIMEOUT)
        if r.status_code == 404:
            return {"error": f"No public repository named '{name}' for user {GITHUB_USER}."}
        if r.status_code != 200:
            return {"error": f"GitHub API returned HTTP {r.status_code}."}
        repo = r.json()

        last = requests.get(
            f"{API}/repos/{GITHUB_USER}/{name}/commits",
            params={"per_page": 1},
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        last_commit = None
        if last.status_code == 200 and last.json():
            c = last.json()[0]["commit"]
            last_commit = {"date": c["committer"]["date"], "message": c["message"].splitlines()[0]}

        return {
            "name": repo["name"],
            "description": repo.get("description"),
            "language": repo.get("language"),
            "url": repo["html_url"],
            "last_commit": last_commit,
            "commit_count": _commit_count(last),
        }
    except requests.RequestException as exc:
        return {"error": f"Could not reach GitHub: {type(exc).__name__}"}


if __name__ == "__main__":
    import json
    import sys

    print(json.dumps(get_github_repo({"name": sys.argv[1] if len(sys.argv) > 1 else "llm-task-worker"}), indent=2))
