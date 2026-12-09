#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""биржи.py — INV-030 ШАГ 6 + INV-032 ШАГ 1: BINGX/OKX публичные цены и deep-links.

- Основной источник цен — Bybit (аналитика.котировки_крипто), здесь только
  резерв/сравнение: BINGX и OKX публичные ticker-эндпоинты без ключей.
- Deep-link: переход на страницу пары на бирже, БЕЗ автооткрытия сделки.
- Тестируемо без сети: URL-построение — чистая функция.
"""
from __future__ import annotations

import json
import urllib.request

БИРЖИ = ("bybit", "bingx", "okx")


# ─────────────────────────── резервные цены ───────────────────────────
def _get_json(url: str, заголовки: dict | None = None) -> dict | list | None:
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0", "Connection": "close",
                          **(заголовки or {})})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read())
    except Exception:
        return None


def цена_bingx(символ: str) -> float | None:
    """BINGX swap ticker: символ с дефисом BTC-USDT."""
    биржевой = символ.replace("USDT", "-USDT") if "USDT" in символ and "-" not in символ else символ
    д = _get_json(f"https://open-api.bingx.com/openApi/swap/v2/quote/ticker?"
                  f"symbol={биржевой}")
    if isinstance(д, dict):
        в = д.get("data")
        if isinstance(в, dict) and в.get("lastPrice") is not None:
            return float(в["lastPrice"])
    return None


def цена_okx(символ: str) -> float | None:
    """OKX swap ticker: https://www.okx.com/api/v5/market/ticker?instId=..."""
    д = _get_json(f"https://www.okx.com/api/v5/market/ticker?instId="
                  f"{символ.replace('USDT', '-USDT-SWAP')}")
    if isinstance(д, dict) and д.get("code") == "0" and д.get("data"):
        return float(д["data"][0]["last"])
    return None


def резервные_цены(символ: str) -> dict:
    """-> {'bingx': float|None, 'okx': float|None} для сравнения с Bybit."""
    return {"bingx": цена_bingx(символ), "okx": цена_okx(символ)}


# ─────────────────────────────── deep-links ───────────────────────────────
def deeplink(биржа: str, символ: str, направление: str = "LONG") -> str:
    """Ссылка на страницу пары. Направление влияет на выбор spot/futures Bybit.

    Deep-link НЕ открывает сделку — только страница пары, кнопку жмёт сам.
    """
    тикер = символ.replace("USDT", "").lower()
    if биржа == "bingx":
        return f"https://bingx.com/trade/{тикер}USDT/"
    if биржа == "okx":
        return f"https://www.okx.com/trade-spot/{тикер}-usdt"
    # bybit по умолчанию; шорт — фьючерсы (spot не шортится), лонг — spot
    if направление == "SHORT":
        return f"https://www.bybit.com/trade/usdt/perpetual/{символ}"
    return f"https://www.bybit.com/trade/spot/{символ}"


def выбор_биржи(ид: int | str, биржа: str) -> str:
    if биржа in БИРЖИ:
        return биржа
    return "bybit"


# ─────────────────────── INV-035-v2: кэш 30с + тикер/свечи ───────────────────────
import time as _время

КЭШ_TTL = 30.0  # секунд: цены/свечи не чаще раза в 30 с
_КЭШ: dict[str, tuple[float, object]] = {}


def кэш_очистить() -> None:
    _КЭШ.clear()


def кэш_размер() -> int:
    return len(_КЭШ)


def _из_кэша(ключ: str, fn, ttl: float = КЭШ_TTL):
    """TTL-кэш (INV-035-v2 8.1): любая команда ≤5 с вместо ~60.

    INV-047: пустой результат НЕ кэшируем. Иначе один сетевой сбой (Bybit
    рвёт соединение) замораживает «нет данных» на весь TTL и тикер выглядит
    мёртвым, хотя следующий запрос вернул бы цену.
    """
    сейчас = _время.monotonic()
    if ключ in _КЭШ:
        метка, знач = _КЭШ[ключ]
        if сейчас - метка <= ttl:
            return знач
    знач = fn()
    if знач:  # пустой словарь/список — не кэшируем, повторим позже
        _КЭШ[ключ] = (сейчас, знач)
    return знач


def _bybit_ticker(символ: str) -> dict | None:
    д = _get_json("https://api.bybit.com/v5/market/tickers?"
                  f"category=spot&symbol={символ}")
    if isinstance(д, dict) and д.get("retCode") == 0 and д.get("result", {}).get("list"):
        return д["result"]["list"][0]
    return None


def _binance_ticker(символ: str) -> dict | None:
    """INV-047: резервный источник цен. Bybit с 09.12.2026 рвёт соединение
    (RemoteDisconnected) — Binance отдаёт те же данные без ключей."""
    д = _get_json(f"https://api.binance.com/api/v3/ticker/24hr?symbol={символ}")
    if isinstance(д, dict) and д.get("lastPrice"):
        return {"lastPrice": д["lastPrice"],
                "price24hPcnt": д.get("priceChangePercent"),
                "turnover24h": д.get("quoteVolume")}
    return None


def _с_повтором(fn, попыток: int = 3, пауза: float = 0.4):
    """INV-047: сеть в РФ рвёт соединение случайно (RemoteDisconnected на любом
    запросе, в т.ч. на 20 свечах). Один обрыв не должен превращаться в «нет
    данных» — повторяем, пока не получим непустой результат."""
    for номер in range(попыток):
        знач = fn()
        if знач:
            return знач
        if номер < попыток - 1:
            _время.sleep(пауза)
    return None


def тикер_24ч(символ: str) -> dict:
    """-> {цена, изменение_%, объём_usd}. Источники по очереди: Bybit → Binance.
    Кто первым отдал реальную цену, того и ответ (кэш 30 с, пустое не кэшируется)."""
    def _запрос():
        for имя, добытчик in (("bybit", lambda: _bybit_ticker(символ)),
                              ("binance", lambda: _binance_ticker(символ))):
            т = _с_повтором(добытчик) or {}
            try:
                цена = float(т["lastPrice"]) if т.get("lastPrice") else None
            except (KeyError, TypeError, ValueError):
                цена = None
            if not цена:
                continue
            try:
                изменение = (float(т["price24hPcnt"]) * 100
                             if имя == "bybit" and т.get("price24hPcnt")
                             else float(т["price24hPcnt"]) if т.get("price24hPcnt") else None)
            except (KeyError, TypeError, ValueError):
                изменение = None
            try:
                объём = float(т["turnover24h"]) if т.get("turnover24h") else None
            except (KeyError, TypeError, ValueError):
                объём = None
            return {"цена": цена, "изменение_%": изменение, "объём_usd": объём,
                    "источник": имя}
        return {"цена": None, "изменение_%": None, "объём_usd": None, "источник": None}
    return _из_кэша(f"тикер:{символ}", _запрос)


# INV-047: таймфрейм мини-аппа → интервал Binance и длина ряда.
# Замер 09.12.2026: Binance в РФ рвёт соединение на ответах >24 свечей
# (RemoteDisconnected / IncompleteRead), поэтому лимит 24 и по горизонту
# подобраны интервалы: 15m→6ч, 1h→24ч, 4h→4сут, 1d→24сут.
# Bybit-коды (60/240/D) оставлены для резерва.
ТАЙМФРЕЙМЫ = {
    "15m": ("15m", 24),   # 6 часов
    "1H": ("1h", 24),     # 24 часа
    "4H": ("4h", 24),     # 4 суток
    "1D": ("1d", 24),     # 24 суток
}
_СВЕЧИ_BYBIT = {"15m": ("15", 24), "1H": ("60", 24), "4H": ("240", 24), "1D": ("D", 24)}


def свечи(символ: str, tf: str = "1H") -> list[float]:
    """Закрытия свечей под таймфрейм. Binance → Bybit резервом. Кэш 30 с."""
    tf = tf if tf in ТАЙМФРЕЙМЫ else "1H"

    def _binance():
        интервал, лимит = ТАЙМФРЕЙМЫ[tf]
        д = _get_json("https://api.binance.com/api/v3/klines?"
                      f"symbol={символ}&interval={интервал}&limit={лимит}")
        if isinstance(д, list) and д:
            return [float(с[4]) for с in д]
        return []

    def _bybit():
        б_инт, б_лим = _СВЕЧИ_BYBIT[tf]
        д = _get_json("https://api.bybit.com/v5/market/kline?"
                      f"category=spot&symbol={символ}&interval={б_инт}&limit={б_лим}")
        if isinstance(д, dict) and д.get("retCode") == 0:
            ряд = д.get("result", {}).get("list") or []
            return [float(с[4]) for с in reversed(ряд)]
        return []

    return _из_кэша(f"свечи:{символ}:{tf}",
                    lambda: _с_повтором(_binance) or _с_повтором(_bybit) or [])


def свечи_24ч(символ: str) -> list[float]:
    """24 закрытия часовых свечей — для sparkline. Оставлено для совместимости."""
    return свечи(символ, "1H")[-24:]


def строка_монеты_живая(монета: str) -> str:
    """Готовая строка списка: «BTC $46,707 $1.25B 📉-0.65%» + sparkline SVG."""
    import визуал
    с = f"{монета}USDT"
    т = тикер_24ч(с)
    ряд = свечи_24ч(с)
    стр = визуал.строка_монеты(монета, т["цена"], т["изменение_%"],
                               т["объём_usd"])
    return стр + (" " + визуал.спарклайн_svg(ряд) if ряд else "")
