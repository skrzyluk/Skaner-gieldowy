"""P5: tłumaczenie symboli XTB z nowych giełd (D61) na symbole Yahoo.

Próbka symboli ze specyfikacji instrumentów XTB (rynek zorganizowany, publiczny dokument XTB, 12.2024),
nie z portfela. Dla każdego symbolu sprawdza kandydatów: (1) symbol wprost, (2) myślnik przed literą klasy
akcji A/B na końcu (VOLVB -> VOLV-B), (3) bez końcowej cyfry (SAN1 -> SAN). Kandydat jest trafny, gdy Yahoo
podaje kurs i walutę giełdy. Nazwa z Yahoo jest drukowana do kontroli ręcznej.

Użycie:  .venv\\Scripts\\python.exe narzedzia\\p5_gieldy_xtb.py
"""
import re
import sys

import yfinance as yf

# przyrostek XTB -> (przyrostek Yahoo, waluta)
GIELDY = {"ES": (".MC", "EUR"), "IT": (".MI", "EUR"), "CH": (".SW", "CHF"), "DK": (".CO", "DKK"),
          "SE": (".ST", "SEK"), "NO": (".OL", "NOK"), "FI": (".HE", "EUR"), "BE": (".BR", "EUR"),
          "PT": (".LS", "EUR"), "CZ": (".PR", "CZK")}

PROBKA = """SAN1.ES IBE1.ES REP1.ES TEF1.ES ITX.ES BBVA.ES AENA.ES ACS.ES CABK.ES AMS.ES ACX1.ES GRF.ES ELE.ES FER.ES
ENI.IT ENEL.IT ISP.IT UCG.IT RACE.IT G.IT STLAM.IT MONC.IT PRY.IT LDO.IT A2A.IT 1CNHI.IT
NESN.CH NOVN.CH ROG.CH ABBN.CH UBSG.CH ZURN.CH CFR.CH SIK.CH GIVN.CH LONN.CH
NOVOB.DK MAERSKB.DK DSV.DK ORSTED.DK CARLB.DK VWS.DK GMAB.DK COLOB.DK PNDORA.DK DANSKE.DK NDA.DK
VOLVB.SE ERICB.SE HMB.SE ATCOA.SE SEBA.SE SHBA.SE ALFA.SE SAND.SE EVO.SE INVEB.SE ESSITYB.SE ABB.SE AZN.SE NOKIASEK.SE
EQNR.NO DNB.NO MOWI.NO YAR.NO NHY.NO TEL.NO ORK.NO AKERBP.NO KOG.NO SALM.NO
NOKIA.FI KNEBV.FI UPM.FI NESTE.FI SAMPO.FI FORTUM.FI ELISA.FI WRT1V.FI STERV.FI NDA.FI
ABI.BE KBC.BE UCB.BE ARGX.BE SOLB.BE AGS.BE ELI.BE
EDP.PT GALP.PT JMT.PT BCP.PT EDPR.PT NOS.PT""".split()


def kandydaci(symbol: str) -> list[str]:
    k = [symbol]
    if len(symbol) > 3 and symbol[-1] in "AB":
        k.append(symbol[:-1] + "-" + symbol[-1])
    if re.search(r"\D\d$", symbol):
        k.append(symbol[:-1])
    return k


def sprawdz(ys: str, waluta: str):
    try:
        t = yf.Ticker(ys)
        fi = t.fast_info
        if fi.last_price and fi.currency == waluta:
            return (t.info or {}).get("shortName") or "?"
    except Exception:  # noqa: BLE001 – pomiar
        return None
    return None


def main():
    wyniki = {"wprost": 0, "myślnik": 0, "bez cyfry": 0, "brak": 0}
    for xtb in PROBKA:
        symbol, _, g = xtb.rpartition(".")
        przyrostek, waluta = GIELDY[g]
        trafienia = [(k, sprawdz(k + przyrostek, waluta)) for k in kandydaci(symbol)]
        trafienia = [(k, n) for k, n in trafienia if n]
        if not trafienia:
            wyniki["brak"] += 1
            print(f"{xtb:14} BRAK")
            continue
        k, nazwa = trafienia[0]
        rodzaj = "wprost" if k == symbol else ("myślnik" if "-" in k else "bez cyfry")
        wyniki[rodzaj] += 1
        inne = f" (też: {[t[0] for t in trafienia[1:]]})" if len(trafienia) > 1 else ""
        print(f"{xtb:14} {k + przyrostek:14} {rodzaj:10} {nazwa}{inne}")
    print(wyniki, "z", len(PROBKA))


if __name__ == "__main__":
    sys.exit(main())
