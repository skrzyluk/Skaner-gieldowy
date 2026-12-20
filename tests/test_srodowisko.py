"""Etap 0: środowisko ma właściwą wersję Pythona i wszystkie biblioteki z requirements.txt."""
import importlib
import sys

import pytest


def test_python_312():
    assert sys.version_info[:2] == (3, 12)


@pytest.mark.parametrize("modul", ["fastapi", "uvicorn", "httpx", "openpyxl", "yfinance", "feedparser", "webview"])
def test_biblioteka_dostepna(modul):
    importlib.import_module(modul)
