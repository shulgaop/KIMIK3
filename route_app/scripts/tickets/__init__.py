#!/usr/bin/env python3
"""tickets — модуль мониторинга цен на авиабилеты для маршрутных гайдов.

Переиспользуемый компонент: читает конфигурацию маршрута
(`routes/<маршрут>/config/tickets.yaml`), собирает цены через сменные
адаптеры источников, считает оптимальные даты отпуска и выпускает
markdown-отчёт. Ничего не знает о конкретном маршруте — вся специфика
(окна дат, пункты вылета, трансферы, праздники) живёт в конфигурации.

Источники цен (подключаются независимо, по наличию credentials в env):
- deeplinks — всегда доступен: генерирует ссылки поиска (Google Flights,
  Aviasales) без парсинга; цены не содержит, только URL;
- travelpayouts — бесплатный партнёрский API Aviasales (токен
  TRAVELPAYOUTS_TOKEN), даёт календарь цен;
- serpapi — платный доступ к Google Flights (SERPAPI_KEY): реализация
  готова, активируется ключом без изменения кода.

Запуск (из route_app/scripts/):
    python -m tickets --route ../../routes/japan vacation
    python -m tickets --route ../../routes/japan check
    python -m tickets --route ../../routes/japan report

История цен хранится в `routes/<маршрут>/data/prices/history.json`.
"""
