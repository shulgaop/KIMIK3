#!/usr/bin/env python3
"""test_tickets.py — тесты модуля мониторинга билетов (tickets/).

Синтетика без сети: конфиг собирается кодом на датах Японии-2027,
источники цен не дёргаются (deeplinks — генерация строк, не HTTP).
Референсный результат отпуска (7 дней) закреплён здесь же — регрессия
оптимизатора ловится запуском этого файла.

Запуск: python test_tickets.py  (из route_app/scripts/)
"""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tickets import storage, vacation  # noqa: E402
from tickets.adapters import Предложение  # noqa: E402
from tickets.adapters.deeplinks import DeeplinksАдаптер  # noqa: E402
from tickets.config import Дом, Направление, Окно, ПунктВылета, Конфиг  # noqa: E402


def конфиг_японии(tmp=None):
    """Синтетический конфиг с реальными окнами Японии-2027."""
    return Конфиг(
        дом=Дом(город="Минск", iata="MSQ"),
        направление=Направление(город="Токио", iata="TYO",
                                аэропорты=["NRT", "HND"]),
        окно_прилёта=Окно(dt.date(2027, 9, 1), dt.date(2027, 9, 2)),
        окно_возврата=Окно(dt.date(2027, 9, 10), dt.date(2027, 9, 12)),
        перелёт_дней=1,
        вечерний_вылет_возможен=True,
        отгулы_макс_подряд=1,
        праздники={},
        пункты_вылета=[ПунктВылета("MSQ", "Минск", 0, 0),
                       ПунктВылета("VNO", "Вильнюс", 20, 4)],
        порог_хорошей_цены_eur=900,
        источники=["deeplinks"],
        email={},
        корень_маршрута=Path(tmp) if tmp else Path("."),
    )


class TestVacation(unittest.TestCase):
    """Оптимизатор отпуска на референсных окнах Японии-2027."""

    def test_рабочие_дни_без_праздников(self):
        # пн 06.09 — вс 12.09: пять рабочих дней
        self.assertEqual(vacation.рабочие_дни(dt.date(2027, 9, 6),
                                              dt.date(2027, 9, 12), {}), 5)

    def test_рабочие_дни_минус_праздник(self):
        праздники = {dt.date(2027, 9, 7): "условный"}
        self.assertEqual(vacation.рабочие_дни(dt.date(2027, 9, 6),
                                              dt.date(2027, 9, 12), праздники), 4)

    def test_референс_минимум_7_дней(self):
        """Закреплённый 2026-11-29 результат: меньше 7 дней не бывает."""
        варианты = vacation.перебрать(конфиг_японии())
        self.assertTrue(варианты, "варианты должны существовать")
        self.assertEqual(min(в.дней_отпуска for в in варианты), 7)

    def test_вечерний_вылет_даёт_оптимум(self):
        """Вылет 01.09 вечером: отпуск считается со 02.09 → 7 дней."""
        варианты = vacation.перебрать(конфиг_японии())
        лучший = варианты[0]
        self.assertEqual(лучший.дней_отпуска, 7)
        self.assertTrue(лучший.вечерний_вылет)

    def test_поздний_возврат_бонус_не_тратит_отпуск(self):
        """Возврат 12.09 (вс) при том же отпуске — бонус 2 дня, лучший вариант."""
        варианты = vacation.перебрать(конфиг_японии())
        топ = vacation.топ(варианты, сколько=1)[0]
        self.assertEqual(топ.возврат, dt.date(2027, 9, 12))
        self.assertEqual(топ.бонусных_дней_в_поездке, 2)

    def test_отгул_у_дневного_вылета(self):
        """Дневной вылет в рабочий день требует отгул."""
        варианты = vacation.перебрать(конфиг_японии())
        дневной = [в for в in варианты if в.вылет == dt.date(2027, 9, 1)
                   and not в.вечерний_вылет]
        self.assertTrue(дневной and all(в.отгул_нужен for в in дневной))


class TestПересадки(unittest.TestCase):
    """Профили перелётов: парсинг и раздел отчёта."""

    def test_профили_парсятся(self):
        import tempfile as tf
        from tickets.config import загрузить
        yaml_text = """
дом: {город: Минск, iata: MSQ}
направление: {город: Токио, iata: TYO}
окно_прилёта: {от: 2027-09-01, до: 2027-09-02}
окно_возврата: {от: 2027-09-10, до: 2027-09-12}
пункты_вылета:
  - iata: MSQ
    город: Минск
    маршруты:
      - {через: PEK, пересадки: 1, часы_в_пути: 15, пересадка_мин_час: 4,
         багаж_сквозной: true}
      - {через: DXB, пересадки: 1, часы_в_пути: 17, пересадка_мин_час: 1.5,
         багаж_сквозной: false, примечание: "разные билеты"}
"""
        with tf.TemporaryDirectory() as tmp:
            корень = Path(tmp)
            (корень / "config").mkdir()
            (корень / "config" / "tickets.yaml").write_text(yaml_text,
                                                            encoding="utf-8")
            конфиг = загрузить(корень)
        маршруты = конфиг.пункты_вылета[0].маршруты
        self.assertEqual(len(маршруты), 2)
        self.assertEqual(маршруты[0].через, "PEK")
        self.assertFalse(маршруты[1].багаж_сквозной)

    def test_секция_пересадки_в_отчёте(self):
        """Раздел показывает багаж и риск короткой стыковки."""
        from tickets import report
        from tickets.config import ПрофильПерелёта
        конфиг = конфиг_японии()
        конфиг.пункты_вылета[0].маршруты = [
            ПрофильПерелёта(через="PEK", пересадки=1, часы_в_пути=15,
                            пересадка_мин_час=4, багаж_сквозной=True),
            ПрофильПерелёта(через="DXB", пересадки=1, часы_в_пути=17,
                            пересадка_мин_час=1.5, багаж_сквозной=False),
        ]
        текст = report.собрать(конфиг, [], [])
        self.assertIn("## Пересадки и время дверь-в-дверь", текст)
        self.assertIn("забирать в DXB", текст)
        self.assertIn("впритык", текст)


class TestDeeplinks(unittest.TestCase):
    """Фолбэк-источник: ссылки без цен, даты по окнам."""

    def test_ссылки_без_цен(self):
        предложения = DeeplinksАдаптер().собрать(конфиг_японии())
        self.assertTrue(предложения)
        self.assertTrue(all(п.цена_eur is None for п in предложения))
        self.assertTrue(all("aviasales.ru/search/" in п.ссылка
                            for п in предложения))

    def test_вылет_сдвинут_на_перелёт(self):
        """Прилёт в окно 01–02.09 → вылет 31.08–01.09."""
        предложения = DeeplinksАдаптер().собрать(конфиг_японии())
        вылеты = {п.вылет for п in предложения}
        self.assertEqual(вылеты, {dt.date(2027, 8, 31), dt.date(2027, 9, 1)})


class TestSchengenFilter(unittest.TestCase):
    """Опция Шенген: без визы пункты ЕС исключаются из конфигурации."""

    YAML = """
дом: {{город: Минск, iata: MSQ}}
направление: {{город: Токио, iata: TYO}}
окно_прилёта: {{от: 2027-09-01, до: 2027-09-02}}
окно_возврата: {{от: 2027-09-10, до: 2027-09-12}}
шенген_допустим: {шенген}
пункты_вылета:
  - {{iata: MSQ, город: Минск}}
  - {{iata: MOW, город: Москва}}
  - {{iata: VNO, город: Вильнюс, шенген: true}}
"""

    def _загрузить(self, шенген: bool):
        from tickets.config import загрузить
        with tempfile.TemporaryDirectory() as tmp:
            корень = Path(tmp)
            (корень / "config").mkdir()
            текст = self.YAML.format(шенген=str(шенген).lower())
            (корень / "config" / "tickets.yaml").write_text(текст,
                                                            encoding="utf-8")
            return загрузить(корень)

    def test_без_визы_шенген_исключён(self):
        конфиг = self._загрузить(шенген=False)
        iata = {п.iata for п in конфиг.пункты_вылета}
        self.assertEqual(iata, {"MSQ", "MOW"})
        self.assertFalse(конфиг.шенген_допустим)

    def test_с_визой_шенген_на_месте(self):
        конфиг = self._загрузить(шенген=True)
        iata = {п.iata for п in конфиг.пункты_вылета}
        self.assertEqual(iata, {"MSQ", "MOW", "VNO"})
        self.assertTrue(конфиг.шенген_допустим)


class TestДинамика(unittest.TestCase):
    """Динамика цен: тренд по снимкам и ссылки покупки."""

    def _снимок(self, дата, цены):
        return {"проверено": дата,
                "предложения": [
                    {"пункт_вылета": п, "цена_eur": ц, "вылет": "2027-09-01",
                     "возврат": "2027-09-10", "направление": "TYO",
                     "источник": "тест", "ссылка": "", "авиакомпания": ""}
                    for п, ц in цены.items()]}

    def test_тренд_дешевеет(self):
        from tickets import report
        история = [self._снимок("2026-11-29T09:00:00", {"MSQ": 400.0}),
                   self._снимок("2026-12-06T09:00:00", {"MSQ": 336.0})]
        текст = "\n".join(report.динамика(история))
        self.assertIn("▼ дешевеет", текст)
        self.assertIn("336 €", текст)

    def test_один_снимок_без_графика(self):
        from tickets import report
        история = [self._снимок("2026-11-29T09:00:00", {"MSQ": 336.0})]
        self.assertEqual(report.динамика(история), [])

    def test_ссылка_покупки_в_отчёте(self):
        from tickets import report
        предложение = Предложение(
            пункт_вылета="MSQ", направление="TYO",
            вылет=dt.date(2027, 9, 1), возврат=dt.date(2027, 9, 10),
            цена_eur=336.0, авиакомпания="тест", источник="тест",
            ссылка="")
        текст = report.собрать(конфиг_японии(), [предложение],
                               [self._снимок("2026-11-29T09:00:00",
                                             {"MSQ": 336.0})])
        self.assertIn("[купить](https://www.aviasales.ru/search/"
                      "MSQ010927TYO100927)", текст)
        self.assertIn("⭐", текст)


class TestStorage(unittest.TestCase):
    """История цен: запись, чтение, минимумы."""

    def test_круг_записи(self):
        с_предложениями = [Предложение(
            пункт_вылета="MSQ", направление="TYO",
            вылет=dt.date(2027, 9, 1), возврат=dt.date(2027, 9, 10),
            цена_eur=650.0, авиакомпания="тест", источник="тест",
            ссылка="http://example")]
        with tempfile.TemporaryDirectory() as tmp:
            storage.добавить(Path(tmp), с_предложениями)
            история = storage.прочитать(Path(tmp))
            self.assertEqual(len(история), 1)
            мины = storage.минимумы(история)
            self.assertEqual(мины["MSQ"][0], 650.0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
