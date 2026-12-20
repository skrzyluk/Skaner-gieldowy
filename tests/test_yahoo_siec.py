"""Yahoo Finance na żywo: po jednym symbolu z każdej obsługiwanej giełdy (internet)."""
import pytest

from zrodla import yahoo


@pytest.mark.siec
def test_kursy_po_jednym_z_gieldy():
    wyniki = yahoo.kursy(["AMD", "PKO.WA", "KER.PA", "ISF.L", "SAP.DE", "HEIA.AS"])
    for symbol, n in wyniki.items():
        assert isinstance(n, yahoo.Notowanie), f"{symbol}: {n!r}"
        assert n.cena > 0 and n.czas > 1_700_000_000 and n.waluta
    assert wyniki["ISF.L"].waluta == "GBp"
