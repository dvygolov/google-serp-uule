---
name: google-serp-uule
description: 'Check real Google organic positions in a specific city or country without proxies or paid SERP APIs by setting the UULE location cookie in a real Playwright browser. Use for "проверить позиции сайта в Google", "выдача по гео/городу", "какие сайты в топе в Москве/Владивостоке/Алматы", local SERP comparisons, or extracting top-N domains for a query in a chosen location.'
---

# Google SERP by UULE

Google localizes results by the `UULE` cookie, not by `gl`/ccTLD alone. Setting `UULE` to a place's coordinates returns the SERP a user at that point would see — same mechanism as valentin.app, but automated.

No proxies, no paid APIs. A real Chromium session is required: plain HTTP clients get Google's JS interstitial, and headless/fresh sessions on a flagged IP get the bot-check.

## Requirements

```bash
pip install playwright && playwright install chromium
```

A display is needed: run on a desktop, or on WSL via `xvfb-run -a`. Python 3.10+.

## Run

```bash
# Top-10 organic results in a city
python3 scripts/serp.py --query "доставка воды" --geo "Владивосток"

# Find a site's position
python3 scripts/serp.py --query "доставка воды" --geo "Москва" --domain vodovoz.ru

# Top-30 with country/language and JSON output
python3 scripts/serp.py --query "доставка воды" --geo "Алматы" --gl KZ --hl ru \
  --top 30 --domain example.kz --json --out result.json

# Batch: one query per line
python3 scripts/serp.py --queries queries.txt --geo "Казань" --domain example.ru --top 20

# Exact coordinates instead of geocoding
python3 scripts/serp.py --query "стоматология" --lat 55.7558 --lon 37.6173
```

`--geo` is geocoded with Nominatim and cached in `~/.cache/google-serp-uule/geocode.json`. `gl` is the country code (default `RU`), `hl` the interface language (default `ru`); set both to match the target market.

## Read the output

- `serp_location` is Google's own label from the page (e.g. `United Kingdom WC2N 5DU, London`, `Rione XVIII Castro Pretorio, Roma RM`). If it is empty or does not match `--geo`, UULE was not applied — stop and check cookies/profile.
- `results[].position` counts every organic result with a title, including ones whose `cite` has no domain (X/Reddit/forum posts, e.g. `14.2k+ followers`). Those keep their slot with `"domain": null`; `--domain` matching ignores them. Ads and AI overview are excluded. Page 2 continues at 11.
- `targets` maps each `--domain` to its first organic position (`null` if absent in the fetched top N).
- Each result carries the displayed `cite` and `domain`; click URLs on the page are Google `/goto` redirects and are not decoded.

## Profile, cookies and the bot-check

The script uses a persistent profile (`~/.local/share/google-serp-uule/profile`). Google may show its "подозрительный трафик" check to a new profile or after many queries from one IP.

- Run headed so the window is visible; solve the check once and the cookies persist in the profile.
- On WSL without a desktop, either pass `xvfb-run -a python3 scripts/serp.py ...` and cooldown on the check, or import a warm session: `--state state.json` (Playwright storage state saved from a browser where Google already works). `--save-state state.json` writes it back.
- Keep `--delay` at 3s or more and avoid parallel runs on one IP.
- Google throttles per IP: after roughly 10–20 requests it may challenge every new session. Wait for the cooldown or run from a normal residential connection. There is no proxy fallback by design — a challenge is a stop signal, not something to bypass.

## Fidelity

This is the actual Google SERP, so correctness equals Google's own localization. UULE changes the location signal; IP, device and personalization still exist. Results fluctuate between runs and may include a city district instead of the exact point — record `serp_location` with every check.

Verify a run by comparing two geos: the same query must produce different domains (e.g. Moscow vs Vladivostok water delivery), and `serp_location` must name each city.
