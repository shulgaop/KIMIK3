#!/usr/bin/env python3
"""__main__.py — командный интерфейс модуля tickets.

Режимы:
    vacation  — только таблица оптимума отпуска (сети не требует);
    check     — опрос источников, снимок в history.json, отчёт, опционально
                email (env GMAIL_USER + GMAIL_APP_PASSWORD);
    report    — пересобрать отчёт из последнего снимка без сети.

Запуск из route_app/scripts/:
    python -m tickets --route ../../../routes/japan vacation
(--route — путь к каталогу routes/<маршрут>/; по умолчанию — текущий.)
"""
import argparse
import os
import smtplib
import sys
from email.mime.text import MIMEText
from pathlib import Path

from . import config as конфиг_модуль
from . import report, storage, vacation
from .adapters import активные


def _загрузить(путь: str):
    """Конфиг маршрута с человеческой диагностикой отсутствия файла."""
    try:
        return конфиг_модуль.загрузить(Path(путь))
    except ValueError as ошибка:
        sys.exit(f"⚠️  {ошибка}")


def cmd_vacation(конфиг) -> int:
    """Таблица оптимума отпуска в консоль (markdown)."""
    варианты = vacation.перебрать(конфиг)
    if not варианты:
        print("⚠️  Допустимых пар дат нет — проверь окна в tickets.yaml")
        return 1
    print("| Вариант | Дней отпуска | Поездка |")
    print("|---|---|---|")
    for в in vacation.топ(варианты, сколько=8):
        пометки = []
        if в.вечерний_вылет:
            пометки.append("вечерний вылет")
        elif в.отгул_нужен:
            пометки.append("отгул")
        if в.бонусных_дней_в_поездке:
            пометки.append(f"+{в.бонусных_дней_в_поездке} бонус")
        хвост = f" ({'; '.join(пометки)})" if пометки else ""
        print(f"| {в.вылет:%d.%m} → {в.возврат:%d.%m}{хвост} "
              f"| {в.дней_отпуска} | {в.длительность_поездки} дн. |")
    return 0


def _собрать_предложения(конфиг) -> list:
    """Опрос всех настроенных адаптеров; сбой одного не роняет остальные."""
    предложения = []
    for адаптер in активные(конфиг.источники):
        if not адаптер.доступен():
            print(f"… пропуск {адаптер.имя} — нет credentials в env",
                  file=sys.stderr)
            continue
        try:
            собрано = адаптер.собрать(конфиг)
            предложения.extend(собрано)
            print(f"✓ {адаптер.имя}: {len(собрано)} предложений",
                  file=sys.stderr)
        except Exception as ошибка:  # сеть/API — лог и продолжаем
            print(f"⚠️  {адаптер.имя} отвалился: {ошибка}", file=sys.stderr)
    return предложения


def _отправить_почту(конфиг, текст: str) -> None:
    """Отправить отчёт на почту из конфига; секреты только env.

    Без GMAIL_USER/GMAIL_APP_PASSWORD молча пропускает — отчёт уже есть
    в файле, почта — опциональное доставление, а не единственный вывод.
    """
    логин = os.environ.get("GMAIL_USER")
    пароль = os.environ.get("GMAIL_APP_PASSWORD")
    кому = конфиг.email.get("кому")
    if not (логин and пароль and кому):
        print("… почта не отправлена: нет GMAIL_USER/GMAIL_APP_PASSWORD "
              "в env", file=sys.stderr)
        return
    письмо = MIMEText(текст, "plain", "utf-8")
    письмо["Subject"] = конфиг.email.get("тема", "Билеты: сводка цен")
    письмо["From"] = логин
    письмо["To"] = кому
    with smtplib.SMTP("smtp.gmail.com", 587) as smtp:
        smtp.starttls()
        smtp.login(логин, пароль)
        smtp.sendmail(логин, [кому], письмо.as_string())
    print(f"✓ письмо ушло на {кому}", file=sys.stderr)


def cmd_check(конфиг) -> int:
    """Полный цикл: опрос → история → отчёт → почта."""
    предложения = _собрать_предложения(конфиг)
    storage.добавить(конфиг.каталог_цен, предложения)
    история = storage.прочитать(конфиг.каталог_цен)
    текст = report.собрать(конфиг, предложения, история)
    путь = report.записать(конфиг, текст)
    print(f"✓ отчёт: {путь}", file=sys.stderr)
    _отправить_почту(конфиг, текст)
    return 0


def cmd_report(конфиг) -> int:
    """Пересобрать отчёт из последнего снимка без сети."""
    история = storage.прочитать(конфиг.каталог_цен)
    предложения = ([п for п in история[-1]["предложения"]]
                   if история else [])
    текст = report.собрать(конфиг, _в_предложения(предложения), история)
    путь = report.записать(конфиг, текст)
    print(f"✓ отчёт: {путь}", file=sys.stderr)
    return 0


def _в_предложения(сырьё: list) -> list:
    """dict'ы из history.json обратно в объекты Предложение для report."""
    from .adapters import Предложение
    import datetime as dt
    итог = []
    for словарь in сырьё:
        копия = dict(словарь)
        for ключ in ("вылет", "возврат"):
            копия[ключ] = dt.date.fromisoformat(копия[ключ])
        итог.append(Предложение(**копия))
    return итог


def main() -> int:
    """Разбор аргументов и диспетчеризация режимов."""
    разбор = argparse.ArgumentParser(prog="tickets",
                                     description=__doc__)
    разбор.add_argument("режим", choices=["vacation", "check", "report"])
    разбор.add_argument("--route", default=".",
                        help="каталог routes/<маршрут>/ (по умолчанию текущий)")
    арг = разбор.parse_args()
    конфиг = _загрузить(арг.route)
    return {"vacation": cmd_vacation, "check": cmd_check,
            "report": cmd_report}[арг.режим](конфиг)


if __name__ == "__main__":
    sys.exit(main())
