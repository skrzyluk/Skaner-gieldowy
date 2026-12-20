"""Linki do ręcznego sprawdzenia serwisów branżowych (D38): kodowanie nazwy, bez powtórzeń serwisu."""
from zrodla import branzowe


def test_do_sprawdzenia_koduje_nazwe_i_nie_powtarza_serwisu():
    r = branzowe.do_sprawdzenia("Pfizer Inc & Co", ["farmacja i biotechnologia", "farmacja i biotechnologia"])
    assert [x["serwis"] for x in r] == ["Fierce Pharma", "Fierce Biotech"]
    assert "Pfizer+Inc" in r[0]["url"] and "&tbs=qdr:m" in r[0]["url"]
    assert branzowe.do_sprawdzenia("X", ["nieznana branża"]) == []
