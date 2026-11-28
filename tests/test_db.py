"""Tests for app/db.py: where settings come from, how problems are reported, and the live checks."""
import pytest

from app import db
from conftest import needs_databricks, needs_mongodb, needs_supabase


def test_environment_variables_fill_missing_settings(monkeypatch):
    monkeypatch.setattr(db, "_from_streamlit", lambda section: {})
    monkeypatch.setattr(db, "_from_file", lambda section: {"host": "file-host"})
    monkeypatch.setenv("SUPABASE_USER", "env-user")
    monkeypatch.setenv("SUPABASE_HOST", "env-host")
    settings = db.get_settings("supabase")
    assert settings["host"] == "file-host"          # the file wins over the environment
    assert settings["user"] == "env-user"           # the environment fills the gap


def test_missing_and_example_values_are_reported(monkeypatch):
    monkeypatch.setattr(db, "get_settings", lambda section: {"host": "h", "user": "postgres.<project-ref>", "password": ""})
    problems = db.settings_problems("supabase")
    assert "'password' is missing" in problems
    assert "'user' still holds the example text" in problems


def test_check_never_raises_when_not_configured(monkeypatch):
    monkeypatch.setattr(db, "get_settings", lambda section: {})
    ok, message, ms = db.check("mongodb")
    assert ok is False and "not configured" in message and ms == 0


@pytest.mark.parametrize("error, words", [
    ("password authentication failed for user", "wrong user or password"),
    ("bad auth : Authentication failed.", "MongoDB Atlas"),
    ("Invalid access token", "Databricks"),
    ("relation \"x\" does not exist", "set-up scripts"),
])
def test_hints_explain_common_errors(error, words):
    assert words in db.hint_for(error)


@pytest.mark.live
@needs_supabase
def test_supabase_is_reachable_and_pgvector_enabled():
    ok, message, _ = db.check("supabase")
    assert ok, message
    assert "pgvector NOT enabled" not in message


@pytest.mark.live
@needs_databricks
def test_databricks_is_reachable():
    ok, message, _ = db.check("databricks")
    assert ok, message


@pytest.mark.live
@needs_mongodb
def test_mongodb_is_reachable():
    ok, message, _ = db.check("mongodb")
    assert ok, message
