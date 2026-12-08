# hermes-invest-api

API мини-приложения Hermes Invest. Обслуживает страницу
`https://druzhininige-dotcom.github.io/hermes-invest-dashboard/mini_app.html`.

Развёрнуто на Render.com (free tier, Frankfurt). Точка входа — `приложение_render.py`,
порт берётся из переменной окружения `PORT`.

## Что внутри

| Файл | Назначение |
|---|---|
| `приложение_render.py` | обёртка: слушает 0.0.0.0, отдаёт `/health`, ставит CORS только для GitHub Pages |
| `api_мини_апп.py` | сам API: `/api/market`, `/api/promising`, `/api/candles`, `/api/signal`, `/api/liqmap`, `/api/profile`, `/api/settings` |
| `биржи.py` | данные Bybit (крипта) |
| `тинькофф.py` | данные Т-Инвестиций (акции), токен из переменных окружения |
| `визуал.py` | sparkline для строк рынка |

## Переменные окружения (задаются в панели Render, не в git)

| Ключ | Обязателен | Зачем |
|---|---|---|
| `TINKOFF_TOKEN` | да | боевой токен Т-Инвестиций, только read-only |
| `TINKOFF_SANDBOX_TOKEN` | нет | sandbox-счёт для paper-трейдинга |

## Рамка

Все сигналы — **БУМАГА / ИЗУЧИТЬ**, без плеча. Реальных сигналов нет, пока не набрано
50 форвардных сделок (live-замок `0 < 50`). Реальные деньги не используются.

## Проверка

```
curl https://hermes-invest.onrender.com/health
curl https://hermes-invest.onrender.com/api/market
```

Первый запрос после простоя — до 60 секунд (бесплатный тариф засыпает), дальше меньше секунды.
