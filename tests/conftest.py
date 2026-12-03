import pytest


@pytest.fixture(autouse=True)
def _no_long_term_memory(monkeypatch, request):
    """Tests never touch a real mem0 store or Ollama; test_recall opts back in."""
    if request.module.__name__.endswith("test_recall"):
        return
    from gemma_cli import recall
    monkeypatch.setattr(recall, "enabled", lambda cfg: False)
    monkeypatch.setattr(recall, "offer_install", lambda console: None)
