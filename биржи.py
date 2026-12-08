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
    """TTL-кэш (INV-035-v2 8.1): любая команда ≤5 с вместо ~60."""
    сейчас = _время.monotonic()
    if ключ in _КЭШ:
        метка, знач = _КЭШ[ключ]
        if сейчас - метка <= ttl:
            return знач
    знач = fn()
    _КЭШ[ключ] = (сейчас, знач)
    return знач


def _bybit_ticker(символ: str) -> dict | None:
    д = _get_json("https://api.bybit.com/v5/market/tickers?"
                  f"category=spot&symbol={символ}")
    if isinstance(д, dict) and д.get("retCode") == 0 and д.get("result", {}).get("list"):
        return д["result"]["list"][0]
    return None


def тикер_24ч(символ: str) -> dict:
    """-> {цена, изменение_%, объём_usd} по Bybit 24h ticker (кэш 30 с)."""
    def _запрос():
        т = _bybit_ticker(символ) or {}
        try:
            return {"цена": float(т["lastPrice"]) if т.get("lastPrice") else None,
                    "изменение_%": float(т["price24hPcnt"]) * 100
                    if т.get("price24hPcnt") else None,
                    "объём_usd": float(т["turnover24h"])
                    if т.get("turnover24h") else None}
        except (KeyError, TypeError, ValueError):
            return {"цена": None, "изменение_%": None, "объём_usd": None}
    return _из_кэша(f"тикер:{символ}", _запрос)


def свечи_24ч(символ: str) -> list[float]:
    """24 закрытия часовых свечей — для sparkline (кэш 30 с)."""
    def _запрос():
        д = _get_json("https://api.bybit.com/v5/market/kline?"
                      f"category=spot&symbol={символ}&interval=60&limit=24")
        if isinstance(д, dict) and д.get("retCode") == 0:
            ряд = д.get("result", {}).get("list") or []
            # Bybit отдаёт от новых к старым — разворачиваем
            return [float(с[4]) for с in reversed(ряд)]
        return []
    return _из_кэша(f"свечи:{символ}", _запрос)


def строка_монеты_живая(монета: str) -> str:
    """Готовая строка списка: «BTC $46,707 $1.25B 📉-0.65%» + sparkline SVG."""
    import визуал
    с = f"{монета}USDT"
    т = тикер_24ч(с)
    ряд = свечи_24ч(с)
    стр = визуал.строка_монеты(монета, т["цена"], т["изменение_%"],
                               т["объём_usd"])
    return стр + (" " + визуал.спарклайн_svg(ряд) if ряд else "")
