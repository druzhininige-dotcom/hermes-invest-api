# hermes-invest-api

Бэкенд мини-приложения Hermes Invest. Обслуживает страницу
`https://druzhininige-dotcom.github.io/hermes-invest-dashboard/mini_app.html`.

Одна страница, два входа: приложение открывается и внутри Telegram по кнопке
«⚡ Открыть приложение», и напрямую в браузере по тому же адресу.

## Как задеплоить на Render (5 минут)

1. Зайти на [render.com](https://render.com) → **New +** → **Web Service**.
2. Подключить GitHub и выбрать репозиторий `hermes-invest-api`.
3. Render сам прочитает `render.yaml`, либо указать вручную:
   - **Runtime:** Python
   - **Build Command:** `pip install --upgrade pip && pip install -r requirements.txt`
   - **Start Command:** `python приложение_render.py`
   - **Plan:** Free
   - **Health Check Path:** `/health`
4. Вкладка **Environment** → добавить секреты (в коде их нет и быть не должно):

| Ключ | Обязателен | Что это |
|---|---|---|
| `TINKOFF_TOKEN` | да | боевой токен Т-Инвестиций, только чтение |
| `TINKOFF_SANDBOX_TOKEN` | нет | токен песочницы для бумажной торговли |

5. Нажать **Deploy**. Адрес будет вида `https://<имя-сервиса>.onrender.com`.

## Проверка после деплоя

```
curl https://<имя-сервиса>.onrender.com/health
curl https://<имя-сервиса>.onrender.com/api/market
```

`/health` должен вернуть `{"ok": true, "service": "hermes-invest-api"}`,
`/api/market` — 17 строк с ценами.

Если ответ `404` с заголовком `x-render-routing: no-server` — сервис не запущен
(build failed, suspended или создан Static Site вместо Web Service).

## Маршруты API

| Маршрут | Что отдаёт |
|---|---|
| `/health` | проверка живости |
| `/api/market` | 17 монет с ценами, изменением и объёмом |
| `/api/promising` | перспективные пары |
| `/api/candles?тикер=BTC&tf=1H` | свечи для графика |
| `/api/signal?тикер=BTC&tf=1H` | сигнал: вход, стоп, цель |
| `/api/liqmap?тикер=BTC` | карта ликвидаций |
| `/api/profile` | профиль пользователя |
| `/api/settings` | настройки |

## CORS

Разрешён только домен мини-аппа:
`https://druzhininige-dotcom.github.io`. Чужие источники доступа не получают.

## Рамка

Все сигналы — **БУМАГА / ИЗУЧИТЬ**, без плеча. Реальных сигналов нет, пока не набрано
50 форвардных сделок (live-замок `0 < 50`). Реальные деньги не используются.

## Ограничение бесплатного тарифа

Сервис засыпает через 15 минут без запросов. Первый запрос после сна — до 60 секунд,
дальше меньше секунды. Платный тариф убирает задержку.
