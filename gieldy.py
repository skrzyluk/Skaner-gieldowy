"""Giełdy: strefy czasowe i godziny sesji ciągłej. Stan sesji z godzin jest tylko zapasem:
nie zna świąt ani skróconych sesji, więc gdy Yahoo podaje marketState, wygrywa Yahoo."""
from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Gielda:
    id: str
    nazwa: str       # miasto, jak na zegarze
    strefa: str
    otwarcie: time
    zamkniecie: time
    przerwa: tuple[time, time] | None = None  # przerwa obiadowa (giełdy azjatyckie)


GIELDY = {
    "ny": Gielda("ny", "Nowy Jork", "America/New_York", time(9, 30), time(16, 0)),
    "wa": Gielda("wa", "Warszawa", "Europe/Warsaw", time(9, 0), time(17, 0)),
    "pa": Gielda("pa", "Paryż", "Europe/Paris", time(9, 0), time(17, 30)),
    "lo": Gielda("lo", "Londyn", "Europe/London", time(8, 0), time(16, 30)),
    "de": Gielda("de", "Frankfurt", "Europe/Berlin", time(9, 0), time(17, 30)),
    "nl": Gielda("nl", "Amsterdam", "Europe/Amsterdam", time(9, 0), time(17, 30)),
    # D61: godziny ze specyfikacji instrumentów XTB (12.2024) przeliczone na czas lokalny; Praga: sesja ciągła PSE
    "ma": Gielda("ma", "Madryt", "Europe/Madrid", time(9, 0), time(17, 30)),
    "mi": Gielda("mi", "Mediolan", "Europe/Rome", time(9, 0), time(17, 30)),
    "zu": Gielda("zu", "Zurych", "Europe/Zurich", time(9, 0), time(17, 20)),
    "ko": Gielda("ko", "Kopenhaga", "Europe/Copenhagen", time(9, 0), time(16, 55)),
    "st": Gielda("st", "Sztokholm", "Europe/Stockholm", time(9, 0), time(17, 25)),
    "os": Gielda("os", "Oslo", "Europe/Oslo", time(9, 0), time(16, 20)),
    "he": Gielda("he", "Helsinki", "Europe/Helsinki", time(10, 0), time(18, 25)),
    "br": Gielda("br", "Bruksela", "Europe/Brussels", time(9, 0), time(17, 30)),
    "li": Gielda("li", "Lizbona", "Europe/Lisbon", time(8, 0), time(16, 30)),
    "pr": Gielda("pr", "Praga", "Europe/Prague", time(9, 0), time(16, 10)),
    "hk": Gielda("hk", "Hongkong", "Asia/Hong_Kong", time(9, 30), time(16, 0), (time(12, 0), time(13, 0))),
}
ZEGARY = ("ny", "wa", "hk", "lo")  # pasek u góry (D53: Hongkong zamiast Paryża); pozostałe giełdy bez zegara

# przyrostek XTB (tickery.GIELDY) -> giełda
Z_XTB = {"US": "ny", "PL": "wa", "FR": "pa", "UK": "lo", "DE": "de", "NL": "nl", "ES": "ma", "IT": "mi", "CH": "zu",
         "DK": "ko", "SE": "st", "NO": "os", "FI": "he", "BE": "br", "PT": "li", "CZ": "pr"}


def w_sesji_wg_godzin(gielda: Gielda, teraz: datetime) -> bool:
    lokalnie = teraz.astimezone(ZoneInfo(gielda.strefa))
    t = lokalnie.time()
    if gielda.przerwa and gielda.przerwa[0] <= t < gielda.przerwa[1]:
        return False
    return lokalnie.weekday() < 5 and gielda.otwarcie <= t < gielda.zamkniecie


def w_sesji_xtb(przyrostek: str, teraz: datetime) -> bool:
    """Stan z godzin dla przyrostka XTB; D84: kryptowaluty (KR) całą dobę, waluty (FX) od niedzieli 23:00
    do piątku 23:00 czasu polskiego."""
    if przyrostek == "KR":
        return True
    if przyrostek == "FX":
        lokalnie = teraz.astimezone(ZoneInfo("Europe/Warsaw"))
        dzien, godz = lokalnie.weekday(), lokalnie.hour
        return not (dzien == 5 or (dzien == 4 and godz >= 23) or (dzien == 6 and godz < 23))
    g = Z_XTB.get(przyrostek)
    return bool(g) and w_sesji_wg_godzin(GIELDY[g], teraz)


def zegar(gielda: Gielda, teraz: datetime, stan_yahoo: str | None = None) -> dict:
    """Stan do paska zegarów. stan_yahoo: marketState świeżego notowania z tej giełdy (REGULAR, PRE, POST, CLOSED…)."""
    if stan_yahoo:
        sesja, zrodlo = stan_yahoo == "REGULAR", "Yahoo Finance"
    else:
        sesja, zrodlo = w_sesji_wg_godzin(gielda, teraz), "godziny sesji (bez świąt)"
    lokalnie = teraz.astimezone(ZoneInfo(gielda.strefa))
    return {"id": gielda.id, "nazwa": gielda.nazwa, "godzina": lokalnie.strftime("%H:%M"),
            "sesja": sesja, "zrodlo_stanu": zrodlo,
            "godziny": f"{gielda.otwarcie:%H:%M}–{gielda.zamkniecie:%H:%M} czasu lokalnego"
                       + (f", przerwa {gielda.przerwa[0]:%H:%M}–{gielda.przerwa[1]:%H:%M}" if gielda.przerwa else ""),
            # do cienia poza sesją na wykresie (D27): interfejs liczy godziny w strefie giełdy
            "strefa": gielda.strefa, "otwarcie": f"{gielda.otwarcie:%H:%M}", "zamkniecie": f"{gielda.zamkniecie:%H:%M}",
            "przerwa": [f"{x:%H:%M}" for x in gielda.przerwa] if gielda.przerwa else None}
