#!/usr/bin/env python3
"""icons.py — набор иконок точек маршрута в духе Wikiloc, но в палитре гида.

Wikiloc маркирует точки белыми пиктограммами на зелёных скруглённых
плашках; здесь тот же приём «плашка + глиф», но выдержанный в дизайн-
системе «полевого журнала»: плашки из лесной зелени #153b32, ключевые
точки (старт, финиш, вершина, предупреждения) — терракотовые #a64f35,
глифы — бумажные #fffdf8 на единой сетке 24×24 с одним весом штриха.

Иконки вставляются инлайн-SVG в первую колонку таблиц markdown-гидов
(`decorate_markdown`), поэтому работают офлайн и не требуют внешних
ресурсов. Классификация точек — по ключевым словам названия (`classify`);
без категории в данных точек точное покрытие гарантировать нельзя,
поэтому правила намеренно консервативны: сомнительные строки остаются
без иконки. Там же доступны легенда (`decorate_markdown` добавляет её
под заголовком «План по точкам») и favicon (`add_favicon`).

Использование:
    from icons import decorate_markdown, add_favicon
    md_text = decorate_markdown(md_text)
    html = add_favicon(html)
"""
import re
from urllib.parse import quote

# Палитра дизайн-системы (совпадает с CSS движка make_guide_html.py).
ЛЕС = "#153b32"       # базовая плашка
ТЕРРАКОТА = "#a64f35"  # плашка ключевых точек
БУМАГА = "#fffdf8"    # глиф

# Ключевые точки выделяются терракотовой плашкой — так они считываются
# первыми при беглом просмотре таблицы дня.
_АКЦЕНТНЫЕ = {"start", "finish", "summit", "warn"}

# Глифы на сетке 24×24: общий штрих 1.8, круглые окончания — так набор
# выглядит единым семейством при любом сочетании в одной таблице.
_ГЛИФЫ = {
    "start": '<path d="M7 4v16"/><path d="M7 5h9.5L14 8l2.5 3H7z"/>',
    "finish": ('<path d="M7 4v16"/><path d="M7 5h10v6H7z"/>'
               '<path d="M9.5 5H12v3H9.5zM14.5 8H17v3h-2.5z" fill="{fg}" stroke="none"/>'),
    "summit": '<path d="M3.5 18.5 10 7l3 4.6L15.5 8l5 10.5z"/>',
    "torii": ('<path d="M4.5 7.5Q12 5 19.5 7.5"/><path d="M6 10.5h12"/>'
              '<path d="M8.5 10.5V20M15.5 10.5V20"/><path d="M12 6.8v3.7"/>'),
    "hut": ('<path d="M5 12 12 5.5 19 12"/><path d="M7 11v8h10v-8"/>'
            '<path d="M10.5 19v-4h3v4"/>'),
    "viewpoint": ('<path d="M3 12q4.5-6 9-6t9 6q-4.5 6-9 6t-9-6z"/>'
                  '<circle cx="12" cy="12" r="2.6"/>'),
    "water": ('<path d="M12 4.5S6.8 11 6.8 14.6a5.2 5.2 0 0 0 10.4 0'
              'C17.2 11 12 4.5 12 4.5z"/>'),
    "teahouse": ('<path d="M6.5 9.5H15V14a4 4 0 0 1-4 4h-.5a4 4 0 0 1-4-4z"/>'
                 '<path d="M15 10.5h2a2.2 2.2 0 0 1 0 4.4h-2"/><path d="M6 20.5h10"/>'
                 '<path d="M9.5 4c0 1.2 1 1.2 1 2.4M13 4c0 1.2 1 1.2 1 2.4"/>'),
    "station": '<path d="M12 4v17"/><path d="M5.5 6.5h10l3 3-3 3h-10z"/>',
    "bus": ('<rect x="5" y="4.5" width="14" height="11" rx="2"/>'
            '<path d="M5 9.5h14"/><circle cx="9" cy="17.8" r="1.5"/>'
            '<circle cx="15" cy="17.8" r="1.5"/>'),
    "train": ('<rect x="6" y="4" width="12" height="13" rx="2.5"/>'
              '<path d="M6 9h12"/><circle cx="9.5" cy="13.2" r="1"/>'
              '<circle cx="14.5" cy="13.2" r="1"/><path d="M8.5 20.5h7"/>'),
    "warn": ('<path d="M12 4.5 21 19.5H3z"/><path d="M12 10v4.5"/>'
             '<circle cx="12" cy="17" r="0.9" fill="{fg}" stroke="none"/>'),
    "info": ('<circle cx="12" cy="12" r="8.5"/><path d="M12 11v6"/>'
             '<circle cx="12" cy="7.8" r="0.9" fill="{fg}" stroke="none"/>'),
}

# Подписи для легенды под «Планом по точкам» (порядок = порядок в легенде).
_ЛЕГЕНДА = [
    ("torii", "одзи и святилища"),
    ("summit", "вершины"),
    ("viewpoint", "смотровые"),
    ("water", "родники и водопады"),
    ("teahouse", "чайные и еда"),
    ("hut", "ночёвки"),
    ("station", "станции и входы на тропу"),
]

# Правила классификации по названию точки (нижний регистр, порядок важен:
# более специфичные слова проверяются раньше).
_ПРАВИЛА = [
    ("finish", ("финиш",)),
    ("start", ("старт",)),
    ("summit", ("вершин", "кэнгами")),
    ("warn", ("опасн", "осторожн", "внимани")),
    ("viewpoint", ("смотров", "видовая", "хяккэн")),
    ("water", ("родник", "водопад", "симидзу", "нонака")),
    ("hut", ("хижин", "ночёвк", "ночлег", "минсюку", "гостиниц")),
    ("bus", ("автобус",)),
    ("train", ("экспресс", "поезд", "ж/д")),
    ("station", ("станц", "вход на тропу")),
    ("teahouse", ("дзяя", "чайна", "обед", "кафе", "постоял")),
    ("torii", ("одзи", "додзи", "святилищ", "храм", "тайся", "дзиндзя",
               "дзидзо", "каннуси")),
]

# Ложные срабатывания: «станц» живёт внутри «дистанция/расстояние».
_ИСКЛЮЧЕНИЯ = {"station": ("дистанц", "расстоян")}


def иконка(категория: str, размер: int = 18) -> str:
    """Инлайн-SVG плашки с глифом; декоративная, от читалок скрыта."""
    цвет = ТЕРРАКОТА if категория in _АКЦЕНТНЫЕ else ЛЕС
    глиф = _ГЛИФЫ[категория].format(fg=БУМАГА)
    return (
        f'<svg aria-hidden="true" focusable="false" width="{размер}" height="{размер}" '
        f'viewBox="0 0 24 24" style="vertical-align:-3px;margin-right:5px">'
        f'<rect width="24" height="24" rx="6" fill="{цвет}"/>'
        f'<g fill="none" stroke="{БУМАГА}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">{глиф}</g></svg>')


def classify(текст: str) -> str | None:
    """Категория точки по её названию; None, если правило не сработало."""
    строчные = текст.lower()
    for категория, слова in _ПРАВИЛА:
        if any(слово in строчные for слово in _ИСКЛЮЧЕНИЯ.get(категория, ())):
            continue
        if any(слово in строчные for слово in слова):
            return категория
    return None


def _легенда() -> str:
    """Строка-легенда из живых иконок: не расходится с набором."""
    части = " · ".join(f"{иконка(кат, 16)} {подпись}" for кат, подпись in _ЛЕГЕНДА)
    return (f"\n<small>{части}<br>{иконка('start', 16)} {иконка('finish', 16)} "
            f"{иконка('warn', 16)} терракотой выделены старт, финиш и "
            f"предупреждения дня</small>\n")


def decorate_markdown(md_text: str) -> str:
    """Добавить иконки в первую колонку таблиц и легенду к плану точек.

    Работает на markdown до рендера: python-markdown пропускает инлайн-SVG
    как сырой HTML. Строки заголовков и разделители таблиц не трогаем,
    неклассифицированные строки остаются без иконки.
    """
    строки = []
    for строка in md_text.splitlines():
        if строка.startswith("|"):
            ячейки = строка.split("|")
            # ячейки[0] — пустая до первого '|', ячейки[1] — первая колонка
            if len(ячейки) > 2:
                первая = ячейки[1].strip()
                if первая and not set(первая) <= set("-: ") and первая not in (
                        "Точка", "Параметр", "№", "Позиция", "Статья"):
                    категория = classify(первая)
                    if категория and "<svg" not in ячейки[1]:
                        ячейки[1] = f" {иконка(категория)} {первая} "
                        строка = "|".join(ячейки)
        строки.append(строка)
    текст = "\n".join(строки)
    # Легенда — только там, где есть план точек; повторно не добавляем.
    if "План по точкам" in текст and "терракотой выделены" not in текст:
        текст = re.sub(r"(^## План по точкам\s*$)",
                       r"\1\n" + _легенда(), текст, count=1, flags=re.M)
    return текст


def _favicon_uri() -> str:
    """Favicon — плашка с тории, миниатюра фирменного знака гида."""
    глиф = _ГЛИФЫ["torii"]
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'>"
           f"<rect width='24' height='24' rx='6' fill='{ЛЕС}'/>"
           f"<g fill='none' stroke='{БУМАГА}' stroke-width='1.8' "
           f"stroke-linecap='round' stroke-linejoin='round'>{глиф}</g></svg>")
    return "data:image/svg+xml," + quote(svg)


FAVICON_LINK = f'<link rel="icon" type="image/svg+xml" href="{_favicon_uri()}">'


def add_favicon(html: str) -> str:
    """Вставить favicon перед </head>; идемпотентно."""
    if 'rel="icon"' in html:
        return html
    return html.replace("</head>", FAVICON_LINK + "\n</head>", 1)


# Озвучка фраз: Web Speech API (speechSynthesis) — без сети и файлов,
# голос ja-JP берётся из системы (на iPhone: Настройки → Специальные
# возможности → Произнесение → Голоса → 日本語). Скрипт ищет секцию
# «Японские фразы дня» и добавляет кнопки; на страницах без секции
# (Билеты, Бронирования…) ничего не делает.
_TTS_JS = """<script>
(() => {
  const h2 = [...document.querySelectorAll('h2')]
    .find(x => x.textContent.includes('Японские фразы дня'));
  if (!h2) return;
  let node = h2.nextElementSibling;
  while (node && node.tagName !== 'TABLE'
         && !(node.querySelector && node.querySelector('table')))
    node = node.nextElementSibling;
  const table = node ? (node.tagName === 'TABLE' ? node
                        : node.querySelector('table')) : null;
  if (!table) return;
  const style = document.createElement('style');
  style.textContent = '.tts-btn{cursor:pointer;border:1px solid var(--line);'
    + 'background:var(--card);border-radius:6px;padding:2px 8px;'
    + 'font-size:.85rem;color:var(--ink)}'
    + '.tts-btn:focus-visible{outline:3px solid #d57a57;outline-offset:2px}'
    + '@media print{.tts-btn{display:none}}';
  document.head.appendChild(style);
  const jaVoice = () => (window.speechSynthesis.getVoices() || [])
    .find(v => v.lang && v.lang.toLowerCase().startsWith('ja'));
  const speak = (text) => {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'ja-JP';
    const v = jaVoice();
    if (v) u.voice = v;
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  };
  if (window.speechSynthesis.onvoiceschanged !== undefined)
    speechSynthesis.onvoiceschanged = () => {};
  for (const row of table.rows) {
    if (row.cells.length < 2 || row.cells[0].tagName === 'TH') continue;
    const cell = row.insertCell(-1);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'tts-btn';
    btn.textContent = '🔊';
    btn.setAttribute('aria-label', 'Озвучить по-японски');
    btn.addEventListener('click', () => speak(row.cells[1].textContent));
    cell.appendChild(btn);
  }
  const all = document.createElement('button');
  all.type = 'button';
  all.className = 'tts-btn';
  all.style.marginLeft = '8px';
  all.textContent = '🔊 Озвучить все';
  const intro = h2.nextElementSibling;
  (intro && intro.tagName === 'P' ? intro : h2).appendChild(all);
  all.addEventListener('click', () => {
    speechSynthesis.cancel();
    for (const row of table.rows) {
      if (row.cells.length < 2 || row.cells[0].tagName === 'TH') continue;
      const u = new SpeechSynthesisUtterance(row.cells[1].textContent);
      u.lang = 'ja-JP';
      const v = jaVoice();
      if (v) u.voice = v;
      speechSynthesis.speak(u);
    }
  });
})();
</script>"""


def add_tts(html: str) -> str:
    """Добавить кнопки озвучки к таблице фраз; идемпотентно."""
    if "tts-btn" in html:
        return html
    return html.replace("</body>", _TTS_JS + "\n</body>", 1)
