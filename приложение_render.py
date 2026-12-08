#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Приложение для Render.com — обёртка вокруг api_мини_апп.py.

Render запускает процесс по команде из render.yaml. Наш API написан на
стандартном http.server (потоковый сервер, без ASGI), поэтому uvicorn тут
не нужен: команда старта — python приложение_render.py --порт $PORT.

Отличия от локального запуска:
  * слушаем 0.0.0.0, а не 127.0.0.1 (Render проксирует снаружи);
  * порт берём из переменной окружения PORT;
  * CORS открыт только для нашего сайта на GitHub Pages;
  * добавлены / (корень) и /health для проверки живости сервисом Render.
"""
from __future__ import annotations

import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import api_мини_апп as api  # noqa: E402

РАЗРЕШЁННЫЕ_ИСТОЧНИКИ = (
    "https://druzhininige-dotcom.github.io",
    "https://druzhininige-dotcom.github.io/hermes-invest-dashboard",
    # локальная разработка
    "http://127.0.0.1:8091",
    "http://localhost:8091",
)


class ОбработчикСайта(api.Обработчик):
    """Тот же API плюс CORS и проверка живости."""

    def _заголовки_корс(self) -> None:
        источник = self.headers.get("Origin", "")
        if источник in РАЗРЕШЁННЫЕ_ИСТОЧНИКИ:
            self.send_header("Access-Control-Allow-Origin", источник)
            self.send_header("Vary", "Origin")
        else:
            self.send_header("Access-Control-Allow-Origin",
                             РАЗРЕШЁННЫЕ_ИСТОЧНИКИ[0])
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def end_headers(self) -> None:
        self._заголовки_корс()
        super().end_headers()

    def do_OPTIONS(self) -> None:  # noqa: N802 — имя задано BaseHTTPRequestHandler
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        путь = self.path.split("?")[0].rstrip("/")
        # Render-проверка живости. Страницу мини-аппа отдаёт api_мини_апп (живёт на GitHub Pages).
        if путь in ("", "/health"):
            тело = b'{"ok": true, "service": "hermes-invest-api"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(тело)))
            self.end_headers()
            self.wfile.write(тело)
            return
        super().do_GET()


def главный() -> int:
    порт = int(os.environ.get("PORT", "8000"))
    хост = "0.0.0.0"
    сервер = ThreadingHTTPServer((хост, порт), ОбработчикСайта)
    print(f"Render API: http://{хост}:{порт}/  "
          f"(маршрутов: {len(api.МАРШРУТЫ) + 2}, CORS для GitHub Pages)",
          flush=True)
    try:
        сервер.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        сервер.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(главный())
