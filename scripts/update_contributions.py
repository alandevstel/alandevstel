"""Update Git telemetry atomically, preserving public metrics without PROFILE_TOKEN."""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

import requests

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from generator.templates.stats_card import render

OUTPUT = pathlib.Path("assets/generated/stats-card.svg")
TELEMETRY = pathlib.Path("assets/generated/telemetry.json")
THEME = {
    "nebula": "#0f1623",
    "star_dust": "#1a2332",
    "synapse_cyan": "#00d4ff",
    "dendrite_violet": "#a78bfa",
    "axon_amber": "#ffb020",
    "text_bright": "#f1f5f9",
    "text_dim": "#94a3b8",
    "text_faint": "#94a3b8",
}
METRIC_KEYS = {"contributions", "commits", "prs", "issues", "repos"}


def _post(token: str, query: str, variables: dict | None = None) -> dict:
    response = requests.post(
        "https://api.github.com/graphql",
        json={"query": query, "variables": variables or {}},
        headers={"Authorization": f"bearer {token}"},
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise RuntimeError("GraphQL retornou erros")
    return payload


def _search_commits(token: str) -> int:
    response = requests.get(
        "https://api.github.com/search/commits",
        params={"q": "author:alandevstel"},
        headers={
            "Authorization": f"bearer {token}",
            "Accept": "application/vnd.github+json",
        },
        timeout=30,
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("incomplete_results") is True:
        raise RuntimeError("Busca de commits incompleta")
    return payload["total_count"]


def _validate(stats: dict) -> dict:
    if set(stats) != METRIC_KEYS or not all(
        isinstance(value, int) and not isinstance(value, bool) and value >= 0
        for value in stats.values()
    ):
        raise RuntimeError("Métricas inválidas da API")
    return stats


def fetch(token: str | None = None) -> dict:
    current = json.loads(TELEMETRY.read_text(encoding="utf-8"))
    token = token or os.environ.get("PROFILE_TOKEN")
    if not token:
        query = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{totalContributions}}}}"""
        payload = _post(os.environ.get("GITHUB_TOKEN", ""), query, {"login": "alandevstel"})
        current["contributions"] = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]["totalContributions"]
        return _validate(current)

    query = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{totalContributions}} repositoriesContributedTo(contributionTypes:[COMMIT,PULL_REQUEST,ISSUE]){totalCount} pullRequests{totalCount} issues{totalCount}}}"""
    payload = _post(token, query, {"login": "alandevstel"})
    user = payload["data"]["user"]
    collection = user["contributionsCollection"]
    current.update(
        contributions=collection["contributionCalendar"]["totalContributions"],
        commits=_search_commits(token),
        prs=user["pullRequests"]["totalCount"],
        issues=user["issues"]["totalCount"],
        repos=user["repositoriesContributedTo"]["totalCount"],
    )
    return _validate(current)


def _write_atomic(path: pathlib.Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
            file.write(content)
            temporary = pathlib.Path(file.name)
        temporary.replace(path)
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def main() -> None:
    stats = fetch()
    svg = render(stats, ["contributions", "commits", "prs", "issues", "repos"], THEME)
    telemetry = json.dumps(stats, ensure_ascii=False, indent=2) + "\n"
    _write_atomic(TELEMETRY, telemetry)
    _write_atomic(OUTPUT, svg)


if __name__ == "__main__":
    main()
