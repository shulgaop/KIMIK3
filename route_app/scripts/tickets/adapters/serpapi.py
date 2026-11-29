#!/usr/bin/env python3
"""serpapi.py — платный доступ к результатам Google Flights через SerpAPI.

Ключ в env SERPAPI_KEY (платный тариф). Реализация полная, но в проекте
не прогонялась против живого ключа — до первого запуска считать
непроверенной: формат ответа SerpAPI менялся исторически, поля цен
стоит сверить по документации при активации.

Включение без кода: прописать "serpapi" в «источники:» конфига и задать
ключ в env — адаптер подхватится автоматически.
"""
import datetime as dt
import json
import os
import urllib.parse
import urllib.request

from . import Адаптер, Предложение

URL = "https://serpapi.com/search"
КЛЮЧ_ENV = "SERPAPI_KEY"


class SerpapiАдаптер(Адаптер):
    """Цены Google Flights через SerpAPI (платный источник)."""

    имя = "serpapi"

    def доступен(self) -> bool:
        """Нужен платный ключ в env."""
        return bool(os.environ.get(КЛЮЧ_ENV))

    def с_ценами(self) -> bool:
        """Даёт реальные цены конкретных дат."""
        return True

    def собрать(self, конфиг) -> list:
        """Запросить цены по каждому пункту и паре дат из окон.

        Делает запрос на каждую валидную пару (конкретные даты — это
        дорого по квоте SerpAPI; окна Японии-2027 дают десятки пар,
        при еженедельном опросе тарифа Developer может не хватить —
        при активации рассмотреть прореживание дат в конфиге).
        """
        предложения = []
        сдвиг = dt.timedelta(days=конфиг.перелёт_дней)
        for пункт in конфиг.пункты_вылета:
            for вылет_токио in конфиг.окно_прилёта.даты():
                вылет = вылет_токио - сдвиг
                for возврат in конфиг.окно_возврата.даты():
                    if возврат < вылет:
                        continue
                    цена = self._цена(пункт.iata, конфиг.направление.iata,
                                      вылет, возврат)
                    if цена is None:
                        continue
                    предложения.append(Предложение(
                        пункт_вылета=пункт.iata,
                        направление=конфиг.направление.iata,
                        вылет=вылет, возврат=возврат,
                        цена_eur=цена, авиакомпания="Google Flights (SerpAPI)",
                        источник=self.имя,
                        ссылка="https://www.google.com/travel/flights"))
        return предложения

    def _цена(self, откуда: str, куда: str, вылет, возврат) -> float | None:
        """Один запрос SerpAPI: минимальная цена найденных рейсов, EUR.

        Возвращает float или None (нет предложений). Ответ парсится по
        ключам best_flights/flights — при расхождении с актуальной схемой
        правится только этот метод.
        """
        параметры = urllib.parse.urlencode({
            "engine": "google_flights",
            "departure_id": откуда, "arrival_id": куда,
            "outbound_date": вылет.isoformat(),
            "return_date": возврат.isoformat(),
            "currency": "EUR", "hl": "ru",
            "api_key": os.environ[КЛЮЧ_ENV],
        })
        запрос = urllib.request.Request(f"{URL}?{параметры}",
                                        headers={"User-Agent": "tickets/1.0"})
        with urllib.request.urlopen(запрос, timeout=30) as ответ:
            данные = json.loads(ответ.read().decode("utf-8"))
        блоки = данные.get("best_flights") or данные.get("flights") or []
        цены = [б["price"] for б in блоки if б.get("price")]
        return round(min(цены), 2) if цены else None
