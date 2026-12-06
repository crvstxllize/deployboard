"""Подать ограниченную нагрузку на локальное приложение без записи в SQLite."""

import time
from urllib.error import HTTPError
from urllib.request import urlopen

if __name__ == "__main__":
    for i in range(150):
        path = "/demo-missing" if i % 5 == 0 else "/"
        try:
            with urlopen("http://127.0.0.1:5001" + path, timeout=3) as response:
                response.read()
        except HTTPError as exc:
            if path != "/demo-missing" or exc.code != 404:
                raise
        time.sleep(0.12)
    print("120 GET /, 30 HTTP 404. Окно rate на графиках — одна минута.")
