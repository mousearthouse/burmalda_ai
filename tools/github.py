import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


def get_github_repository(owner: str, repository: str) -> dict:
    """Return basic information about a public GitHub repository."""
    if not owner.strip() or not repository.strip():
        raise ValueError("GitHub owner and repository are required")
    if "/" in owner or "/" in repository:
        raise ValueError("Use owner and repository as separate arguments")

    url = (
        "https://api.github.com/repos/"
        f"{quote(owner, safe='')}/{quote(repository, safe='')}"
    )
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "burmalda-ai",
        },
        method="GET",
    )

    try:
        with urlopen(request, timeout=15) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code == 404:
            raise ValueError("GitHub repository was not found") from error
        if error.code == 403:
            raise RuntimeError("GitHub API rate limit exceeded") from error
        raise RuntimeError(f"GitHub API error: HTTP {error.code}") from error
    except URLError as error:
        raise RuntimeError(f"Cannot connect to GitHub: {error.reason}") from error
    except json.JSONDecodeError as error:
        raise RuntimeError("GitHub returned invalid JSON") from error

    return {
        "name": data.get("full_name"),
        "description": data.get("description"),
        "stars": data.get("stargazers_count"),
        "forks": data.get("forks_count"),
        "language": data.get("language"),
        "open_issues": data.get("open_issues_count"),
        "default_branch": data.get("default_branch"),
        "url": data.get("html_url"),
        "updated_at": data.get("updated_at"),
    }
