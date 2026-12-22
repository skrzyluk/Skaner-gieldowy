import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def bez_wikidata(monkeypatch):
    """Otwarcie spółki w teście nie pyta Wikidata o nazwę; test, który tego potrzebuje, podaje własną atrapę."""
    import app
    monkeypatch.setitem(app.utworz.__kwdefaults__, "pobierz_nazwy_lokalne", lambda ticker, nazwa: {})
