import pytest


@pytest.fixture(autouse=True)
def no_real_visitors(monkeypatch):
    """Tests never open the real visitor database."""
    monkeypatch.setenv("VISITOR_DB", ":memory:")
