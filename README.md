# google-serp-uule

**Позиции в Google по конкретному городу или стране — без прокси и платных SERP API.**

Скилл и CLI-скрипт поднимают настоящий Chromium, ставят cookie `UULE` с координатами места и читают ту выдачу, которую Google отдаёт пользователю в этой точке. Это тот же механизм, что использует valentin.app, но с автоматическим разбором органики и проверкой целевых доменов.

📖 **English version: [README.en.md](README.en.md)**

## Что умеет

- город/страна через `--geo` (Nominatim, кешируется) или точные `--lat/--lon`;
- `--gl` / `--hl` для страны и языка интерфейса;
- топ-10, 20, 30… с пагинацией;
- несколько запросов из файла;
- проверка позиции одного или нескольких доменов;
- JSON для пайплайнов и таблица для человека;
- определение фактической локации Google (`serp_location`) для самопроверки;
- работа без прокси и без API-ключей.

## Требования

- Python 3.10+;
- Playwright + Chromium;
- графический дисплей: обычный десктоп или `xvfb-run` на WSL.

```bash
pip install playwright
playwright install chromium
```

## Установка

```bash
git clone https://github.com/dvygolov/google-serp-uule
cd google-serp-uule
```

## Быстрый старт

```bash
# Топ-10 в городе
python3 scripts/serp.py --query "доставка воды" --geo "Владивосток"

# Позиция сайта
python3 scripts/serp.py --query "доставка воды" --geo "Москва" --domain vodovoz.ru

# Страна + язык + JSON
python3 scripts/serp.py --query "доставка воды" --geo "Алматы" --gl KZ --hl ru \
  --top 30 --domain example.kz --json --out result.json

# Пачка запросов
python3 scripts/serp.py --queries queries.txt --geo "Казань" --domain example.ru --top 20

# Точные координаты
python3 scripts/serp.py --query "стоматология" --lat 55.7558 --lon 37.6173
```

## Как это работает

Google локализует выдачу по cookie `UULE`. Скрипт кодирует координаты в UULE v2 (`role:1`, `producer:12`, `provenance:6`, `timestamp`, `latlng`, `radius`), ставит cookie для `google.com` и открывает `/search` в Chromium. Дополнительно передаются `hl`, `gl`, `num` и `pws=0`.

После загрузки скрипт:

1. проверяет, не показал ли Google bot-check;
2. читает `serp_location` из футера и сверяет, что локация применилась;
3. собирает органические результаты: заголовок, домен, `cite`, позицию;
4. отдельно собирает рекламу, если включён `--ads`;
5. ищет целевые домены в полученном топе.

## Вывод

`--json` / `--out` возвращают:

```json
{
  "query": "доставка воды",
  "geo": "Москва",
  "coordinates": {"lat": 55.7558, "lon": 37.6173},
  "serp_location": "Москва, 117587",
  "gl": "RU",
  "hl": "ru",
  "results": [
    {"position": 1, "domain": "vodovoz.ru", "title": "...", "cite": "https://vodovoz.ru", "href": "/goto?url=..."}
  ],
  "targets": {"vodovoz.ru": {"position": 1, "found": true}},
  "ads": []
}
```

- `position` — порядок органических результатов на странице; вторая страница начинается с 11.
- Результаты без домена в `cite` (X, Reddit, форумы) сохраняют позицию с `"domain": null`; проверка `--domain` их игнорирует.
- Ссылки в разметке Google сейчас `/goto`-редиректы; домен берётся из `cite`, а не из `href`.

## Ограничения

- Google режет автоматические запросы по IP: после ~10–20 запросов может включиться «подозрительный трафик». Скрипт использует persistent-профиль и переиспользует cookie; при проверке в headed-режиме её можно решить один раз вручную.
- На WSL без десктопа запускайте через `xvfb-run -a`; решать капчу в невидимом окне нельзя, поэтому лучше импортировать прогретую сессию через `--state`.
- `--headless` чаще ловит bot-check; по умолчанию используется headed-режим.
- Прокси нет и не будет: если Google показывает проверку — это сигнал остановиться, а не обходить.
- Позиции считаются по видимой органике, а не по абсолютным слотам SERP: AI Overview и реклама исключены, app pack и site links могут занимать собственные блоки.

## Установка как скилл агента

Скопируйте или слинкуйте каталог в место, где агент ищет скиллы:

```bash
ln -s "$PWD" ~/.omp/agent/skills/google-serp-uule
```

После перезапуска агент увидит `skill://google-serp-uule`.

## Лицензия

MIT. См. [LICENSE](LICENSE).
