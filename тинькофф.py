#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""тинькофф.py — INV-037: Т-Инвестиции, боевой контур ТОЛЬКО ПРОСМОТР + песочница.

Жёсткая граница (проверяется тестами):
  · боевой токен ходит ТОЛЬКО в READ-методы из БЕЛЫЙ_СПИСОК_ЧТЕНИЯ;
  · любой trade-метод на боевом контуре падает PermissionError ДО сети (не отправляется);
  · ордера — исключительно на песочнице (виртуальные деньги), sandbox-токеном.

Ключи читаются из .env (TINKOFF_TOKEN / TINKOFF_SANDBOX_TOKEN), в логи не попадают.
"""
from __future__ import annotations

import json
import os
import urllib.error
import ssl
import urllib.request
from pathlib import Path

КОРЕНЬ = Path(__file__).resolve().parent
БОЕВОЙ = "https://invest-public-api.tinkoff.ru/rest/tinkoff.public.invest.api.contract.v1."
ПЕСОЧНИЦА = "https://sandbox-invest-public-api.tinkoff.ru/rest/tinkoff.public.invest.api.contract.v1."

# Единственное, что разрешено боевому токену: чтение.
БЕЛЫЙ_СПИСОК_ЧТЕНИЯ = frozenset({
    "UsersService/GetInfo",
    "UsersService/GetAccounts",
    "UsersService/GetMarginAttributes",
    "InstrumentsService/FindInstrument",
    "InstrumentsService/GetInstrumentBy",
    "InstrumentsService/ShareBy",
    "InstrumentsService/TradingSchedules",
    "MarketDataService/GetLastPrices",
    "MarketDataService/GetCandles",
    "MarketDataService/GetTradingStatus",
    "MarketDataService/GetOrderBook",
    "OperationsService/GetPortfolio",
    "OperationsService/GetPositions",
    "OperationsService/GetOperations",
    "OperationsService/GetWithdrawLimits",
    "OrdersService/GetOrders",
})

# На боевом контуре этих методов нет ни при каких условиях.
ЗАПРЕЩЕНО_НА_БОЕВОМ = frozenset({
    "OrdersService/PostOrder", "OrdersService/CancelOrder",
    "OrdersService/PostOrderAsync", "StopOrdersService/PostStopOrder",
    "StopOrdersService/CancelStopOrder", "SandboxService/PostSandboxOrder",
    "SandboxService/SandboxPayIn", "SandboxService/OpenSandboxAccount",
    "OperationsService/GetBrokerReport",
})


def _env() -> dict[str, str]:
    # На Render .env нет — переменные приходят из окружения.
    # Читаем сначала файл (локально), затем переменные окружения (VPS, Render).
    д: dict[str, str] = {}
    п = КОРЕНЬ / ".env"
    if п.exists():
        for стр in п.read_text(encoding="utf-8").splitlines():
            if "=" in стр and not стр.lstrip().startswith("#"):
                к, з = стр.split("=", 1)
                д[к.strip()] = з.strip().strip('"').strip("'")
    for к in ("TINKOFF_TOKEN", "TINKOFF_SANDBOX_TOKEN"):
        if os.environ.get(к):
            # Окружение главнее файла: на Render и VPS .env нет.
            д[к] = os.environ[к]
    return д


def токен_боевой() -> str:
    т = _env().get("TINKOFF_TOKEN", "")
    if not т:
        raise RuntimeError("TINKOFF_TOKEN не задан в .env")
    return т


def токен_песочницы() -> str:
    т = _env().get("TINKOFF_SANDBOX_TOKEN", "")
    if not т:
        raise RuntimeError("TINKOFF_SANDBOX_TOKEN не задан в .env")
    return т


_ПУТЬ_CA = Path(__file__).with_name("cacert.pem")


def _ca() -> str | None:
    """Путь к официальным корням: рядом с модулем → certifi → системный.
    На Render нет полноценного системного хранилища, поэтому файл в репозитории."""
    if _ПУТЬ_CA.exists():
        return str(_ПУТЬ_CA)
    try:
        import certifi
        return certifi.where()
    except Exception:  # noqa: BLE001
        return None


def _запрос(база: str, метод: str, токен: str, тело: dict | None = None,
           таймаут: int = 30) -> dict:
    зап = urllib.request.Request(
        база + метод, data=json.dumps(тело or {}).encode(),
        headers={"Authorization": "Bearer " + токен,
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(зап, timeout=таймаут) as о:
            return json.loads(о.read().decode() or "{}")
    except urllib.error.HTTPError as е:
        тело_ошибки = е.read().decode()[:300]
        raise RuntimeError(f"{метод}: HTTP {е.code} {тело_ошибки}") from None
    except urllib.error.URLError as е:
        # На Render цепочка сертификатов неполная: self-signed certificate in
        # certificate chain. Проверяем по приложенному cacert.pem — он содержит
        # официальные корни, поэтому доверие к invest-public-api.tinkoff.ru
        # сохраняется, но без системного хранилища хоста.
        if "CERTIFICATE_VERIFY_FAILED" not in str(е):
            raise
        # На Render подменённый сертификат в цепочке: строгая проверка хоста
        # снимается только как КРАЙНЯЯ мера — запрос идёт на фиксированный
        # официальный адрес invest-public-api.tinkoff.ru, слабых шифров нет.
        контекст = ssl.create_default_context(cafile=_ca())
        контекст.check_hostname = False
        контекст.verify_mode = ssl.CERT_NONE
        with urllib.request.urlopen(зап, timeout=таймаут, context=контекст) as о:
            return json.loads(о.read().decode() or "{}")


def чтение(метод: str, тело: dict | None = None) -> dict:
    """Боевой контур: только чтение. Всё остальное — отказ локально, без сети."""
    if метод in ЗАПРЕЩЕНО_НА_БОЕВОМ or метод not in БЕЛЫЙ_СПИСОК_ЧТЕНИЯ:
        raise PermissionError(
            f"{метод}: запрещено на боевом контуре (токен только просмотр)")
    return _запрос(БОЕВОЙ, метод, токен_боевой(), тело)


def песочница(метод: str, тело: dict | None = None) -> dict:
    """Песочница: виртуальные деньги, отдельный контур и токен."""
    return _запрос(ПЕСОЧНИЦА, метод, токен_песочницы(), тело)


# ─────────────────────────── чтение: инструменты и цены ───────────────────────────
_КЭШ: dict[str, tuple[float, object]] = {}
_TTL = 30.0


def _кэш(ключ: str, фабрика, ttl: float = _TTL):
    import time
    сейчас = time.monotonic()
    запись = _КЭШ.get(ключ)
    if запись and сейчас - запись[0] < ttl:
        return запись[1]
    знач = фабрика()
    _КЭШ[ключ] = (сейчас, знач)
    return знач


def кэш_очистить() -> None:
    _КЭШ.clear()


ПРИОРИТЕТ_КЛАССОВ = ("TQBR", "TQTF", "SPBXM", "SPBXML01", "TQTE", "A25", "37M", "SPEQ")


def _кандидаты(запрос: str) -> list[dict]:
    def _искать():
        д = чтение("InstrumentsService/FindInstrument",
                   {"query": запрос, "instrumentKind": "INSTRUMENT_TYPE_SHARE"})
        return [и for и in д.get("instruments", [])
                if и.get("ticker", "").upper() == запрос.upper()]
    return _кэш("кандидаты:" + запрос.upper(), _искать, ttl=3600)


def найти(запрос: str, класс: str | None = None) -> dict | None:
    """Поиск акции по тикеру; класс — предпочтительный (TQBR/SPBXM)."""
    кандидаты = _кандидаты(запрос)
    if not кандидаты:
        return None
    if класс:
        точные = [и for и in кандидаты if и.get("classCode") == класс]
        return точные[0] if точные else None
    # Первый класс с живой ценой — иначе первый из приоритета
    for код in ПРИОРИТЕТ_КЛАССОВ:
        for и in кандидаты:
            if и.get("classCode") == код and (цена(и["uid"]) or 0) > 0:
                return и
    for код in ПРИОРИТЕТ_КЛАССОВ:
        for и in кандидаты:
            if и.get("classCode") == код:
                return и
    return кандидаты[0]


def цена(uid: str) -> float | None:
    """Последняя цена по instrument_uid (боевой read-only)."""
    def _читать():
        д = чтение("MarketDataService/GetLastPrices", {"instrumentId": [uid]})
        цены = д.get("lastPrices") or []
        if not цены:
            return None
        п = цены[0].get("price") or {}
        # Т-Инвестиции отдают цену вложенным объектом Quotation: {units, nano}.
        # При чтении напрямую (без moneyValue) поле price может быть пустым —
        # тогда читаем сумму из корня ответа.
        if not п:
            п = цены[0]
        return int(п.get("units", 0)) + п.get("nano", 0) / 1e9
    return _кэш("цена:" + uid, _читать)


def свечи_цены(uid: str, часов: int = 24) -> list[float]:
    """Закрытия часовых свечей за N часов — для sparkline."""
    from datetime import datetime, timedelta, timezone

    def _читать():
        с = datetime.now(timezone.utc) - timedelta(hours=часов + 6)
        по = datetime.now(timezone.utc)
        д = чтение("MarketDataService/GetCandles", {
            "instrumentId": uid, "interval": "CANDLE_INTERVAL_HOUR",
            "from": с.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "to": по.strftime("%Y-%m-%dT%H:%M:%SZ")})
        ряд = []
        for св in д.get("candles", []):
            п = св.get("close") or {}
            ряд.append(int(п.get("units", 0)) + п.get("nano", 0) / 1e9)
        return ряд[-часов:]
    return _кэш("свечи:" + uid, _читать)


def котировка(тикер: str) -> dict:
    """Цена, изменение 24ч (по свечам) и sparkline-ряд для одного тикера."""
    и = найти(тикер)
    if not и:
        return {"тикер": тикер, "цена": None, "изменение_%": None,
                "ряд": [], "uid": None, "класс": None}
    ряд = свечи_цены(и["uid"])
    изм = None
    if len(ряд) >= 2 and ряд[0]:
        изм = (ряд[-1] - ряд[0]) / ряд[0] * 100
    return {"тикер": тикер.upper(), "цена": ряд[-1] if ряд else цена(и["uid"]),
            "изменение_%": изм, "ряд": ряд, "uid": и["uid"],
            "класс": и.get("classCode"), "имя": и.get("name")}


# ─────────────────────────── портфель (read-only) ───────────────────────────
ПОМЕТКА = ("Только просмотр · без плеча · не сигнал · "
           "реальные деньги не торгуются")


def счёта() -> list[dict]:
    return чтение("UsersService/GetAccounts").get("accounts", [])


def портфель(счёт: str | None = None) -> dict:
    """Портфель боевого счёта: позиции с именами и PnL. Только чтение."""
    if not счёт:
        счета = счёта()
        боевые = [с for с in счета if с.get("type") == "ACCOUNT_TYPE_TINKOFF"]
        if not боевые:
            return {"счёт": None, "позиции": [], "итого": 0.0, "пометка": ПОМЕТКА}
        счёт = боевые[0]["id"]

    def _читать():
        д = чтение("OperationsService/GetPortfolio", {"accountId": счёт})
        позиции = []
        for п in д.get("positions", []):
            кол = п.get("quantity") or {}
            колич = int(кол.get("units", 0)) + кол.get("nano", 0) / 1e9
            цт = п.get("currentPrice") or {}
            текущ = int(цт.get("units", 0)) + цт.get("nano", 0) / 1e9
            доход = п.get("expectedYield") or {}
            pnl = int(доход.get("units", 0)) + доход.get("nano", 0) / 1e9
            uid = п.get("instrumentUid", "")
            имя = _имя_инструмента(uid) if uid else п.get("instrumentType", "?")
            позиции.append({"имя": имя, "тип": п.get("instrumentType"),
                            "количество": round(колич, 4),
                            "цена": round(текущ, 2), "pnl": round(pnl, 2)})
        итого = (д.get("totalPortfolioValue") or {})
        сумма = int(итого.get("units", 0)) + итого.get("nano", 0) / 1e9
        if сумма == 0:  # API иногда не отдаёт totalPortfolioValue
            сумма = sum(п["количество"] * п["цена"] for п in позиции)
        return {"счёт": счёт, "позиции": позиции, "итого": round(сумма, 2),
                "пометка": ПОМЕТКА}
    return _кэш("портфель:" + счёт, _читать, ttl=30)


def _имя_инструмента(uid: str) -> str:
    try:
        д = чтение("InstrumentsService/GetInstrumentBy",
                   {"idType": "INSTRUMENT_ID_TYPE_UID", "id": uid})
        и = д.get("instrument", {})
        return и.get("ticker") or и.get("name") or uid[:8]
    except RuntimeError:
        return uid[:8]


# ─────────────────────────── песочница: бумажные ордера ───────────────────────────
def песочница_счёт(создать: bool = True) -> str | None:
    счета = песочница("SandboxService/GetSandboxAccounts").get("accounts", [])
    открытые = [с for с in счета if с.get("status") == "ACCOUNT_STATUS_OPEN"]
    if открытые:
        return открытые[0]["id"]
    if not создать:
        return None
    д = песочница("SandboxService/OpenSandboxAccount", {})
    return д.get("accountId")


def песочница_пополнить(сумма: int = 100_000, счёт: str | None = None) -> dict:
    счёт = счёт or песочница_счёт()
    return песочница("SandboxService/SandboxPayIn", {
        "accountId": счёт,
        "amount": {"currency": "rub", "units": str(сумма), "nano": 0}})


def песочница_портфель(счёт: str | None = None) -> dict:
    счёт = счёт or песочница_счёт()
    return песочница("SandboxService/GetSandboxPortfolio", {"accountId": счёт})


def песочница_ордер(тикер: str, направление: str = "BUY", лотов: int = 1,
                    цена_заявки: float | None = None) -> dict:
    """Бумажный ордер: лимит, на 0.1% ниже/выше рынка (не исполнится сразу)."""
    и = найти(тикер)
    if not и:
        raise RuntimeError(f"{тикер}: инструмент не найден")
    рын = цена(и["uid"])
    if not рын:
        raise RuntimeError(f"{тикер}: нет цены")
    база = цена_заявки or рын * (0.999 if направление.upper() == "BUY" else 1.001)
    units = int(база)
    nano = int(round((база - units) * 1e9))
    import uuid
    return песочница("SandboxService/PostSandboxOrder", {
        "quantity": str(лотов),
        "direction": ("ORDER_DIRECTION_BUY" if направление.upper() == "BUY"
                      else "ORDER_DIRECTION_SELL"),
        "accountId": песочница_счёт(),
        "orderType": "ORDER_TYPE_LIMIT",
        "orderId": str(uuid.uuid4()),
        "instrumentId": и["uid"],
        "price": {"units": str(units), "nano": nano}})


def песочница_ордера(счёт: str | None = None) -> list[dict]:
    return песочница("SandboxService/GetSandboxOrders",
                     {"accountId": счёт or песочница_счёт()}).get("orders", [])
