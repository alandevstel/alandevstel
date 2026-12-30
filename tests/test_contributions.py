import importlib.util
import json
from pathlib import Path

import pytest
import requests

spec = importlib.util.spec_from_file_location("update", "scripts/update_contributions.py")
update = importlib.util.module_from_spec(spec)
spec.loader.exec_module(update)


BASE = {"contributions": 10, "commits": 20, "prs": 30, "issues": 40, "repos": 50}


def setup_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(update, "OUTPUT", tmp_path / "card.svg")
    monkeypatch.setattr(update, "TELEMETRY", tmp_path / "telemetry.json")
    update.TELEMETRY.write_text(json.dumps(BASE))
    update.OUTPUT.write_text("old card")


def response(payload):
    return type("Response", (), {"raise_for_status": lambda self: None, "json": lambda self: payload})()


def test_profile_token_updates_all_metrics(monkeypatch, tmp_path):
    setup_paths(monkeypatch, tmp_path)
    graphql = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": 101}}, "repositoriesContributedTo": {"totalCount": 505}, "pullRequests": {"totalCount": 303}, "issues": {"totalCount": 404}}}}
    monkeypatch.setenv("PROFILE_TOKEN", "token")
    monkeypatch.setattr(update.requests, "post", lambda *args, **kwargs: response(graphql))
    monkeypatch.setattr(update.requests, "get", lambda *args, **kwargs: response({"total_count": 202, "incomplete_results": False}))
    update.main()
    assert json.loads(update.TELEMETRY.read_text()) == {"contributions": 101, "commits": 202, "prs": 303, "issues": 404, "repos": 505}


def test_without_profile_token_preserves_four_metrics(monkeypatch, tmp_path):
    setup_paths(monkeypatch, tmp_path)
    monkeypatch.delenv("PROFILE_TOKEN", raising=False)
    monkeypatch.setattr(update.requests, "post", lambda *args, **kwargs: response({"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": 99}}}}}))
    update.main()
    assert json.loads(update.TELEMETRY.read_text()) == {**BASE, "contributions": 99}


def test_http_error_preserves_card_and_json(monkeypatch, tmp_path):
    setup_paths(monkeypatch, tmp_path)
    before = update.TELEMETRY.read_text()
    monkeypatch.setattr(update.requests, "post", lambda *args, **kwargs: (_ for _ in ()).throw(requests.HTTPError()))
    with pytest.raises(requests.HTTPError):
        update.main()
    assert update.OUTPUT.read_text() == "old card"
    assert update.TELEMETRY.read_text() == before


def test_graphql_error_preserves_card_and_json(monkeypatch, tmp_path):
    setup_paths(monkeypatch, tmp_path)
    before = update.TELEMETRY.read_text()
    monkeypatch.setattr(update.requests, "post", lambda *args, **kwargs: response({"errors": [{"message": "x"}]}))
    with pytest.raises(RuntimeError):
        update.main()
    assert update.OUTPUT.read_text() == "old card"
    assert update.TELEMETRY.read_text() == before


def test_invalid_data_preserves_card_and_json(monkeypatch, tmp_path):
    setup_paths(monkeypatch, tmp_path)
    before = update.TELEMETRY.read_text()
    monkeypatch.setattr(update.requests, "post", lambda *args, **kwargs: response({"data": {"user": {"contributionsCollection": {"contributionCalendar": {"totalContributions": True}}}}}))
    with pytest.raises(RuntimeError):
        update.main()
    assert update.OUTPUT.read_text() == "old card"
    assert update.TELEMETRY.read_text() == before
