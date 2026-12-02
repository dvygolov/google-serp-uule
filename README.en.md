# google-serp-uule

**Google organic positions for a specific city or country — no proxies, no paid SERP APIs.**

The skill and CLI launch a real Chromium, set the `UULE` cookie to the target coordinates, and read the SERP Google serves to a user at that location. It is the same mechanism valentin.app uses, but with automatic organic parsing and target-domain checks.

🇷🇺 **Русская версия: [README.md](README.md)**

## Features

- city/country via `--geo` (Nominatim, cached) or exact `--lat/--lon`;
- `--gl` / `--hl` for country and interface language;
- top-10, top-20, top-30… with pagination;
- batch queries from a file;
- target-domain position checks;
- JSON for pipelines and a human-readable table;
- `serp_location` from Google for self-verification;
- no proxies and no API keys.

## Requirements

- Python 3.10+;
- Playwright + Chromium;
- a display: a desktop, or `xvfb-run` on WSL.

```bash
pip install playwright
playwright install chromium
```

## Install

```bash
git clone https://github.com/dvygolov/google-serp-uule
cd google-serp-uule
```

## Quick start

```bash
# Top-10 in a city
python3 scripts/serp.py --query "water delivery" --geo "London"

# Find a site's position
python3 scripts/serp.py --query "water delivery" --geo "London" --domain example.co.uk

# Country + language + JSON
python3 scripts/serp.py --query "water delivery" --geo "Almaty" --gl KZ --hl ru \
  --top 30 --domain example.kz --json --out result.json

# Batch
python3 scripts/serp.py --queries queries.txt --geo "Berlin" --domain example.de --top 20

# Exact coordinates
python3 scripts/serp.py --query "dentist" --lat 51.5074 --lon -0.1278
```

## How it works

Google localizes results by the `UULE` cookie. The script encodes the coordinates as UULE v2 (`role:1`, `producer:12`, `provenance:6`, `timestamp`, `latlng`, `radius`), sets the cookie for `google.com`, and opens `/search` in Chromium with `hl`, `gl`, `num` and `pws=0`.

Then it:

1. detects Google's bot-check page;
2. reads `serp_location` from the footer and verifies the location was applied;
3. extracts organic results: title, domain, `cite`, position;
4. optionally extracts ads;
5. matches target domains against the fetched top N.

## Output

`--json` / `--out` returns:

```json
{
  "query": "water delivery",
  "geo": "London",
  "coordinates": {"lat": 51.5074, "lon": -0.1278},
  "serp_location": "United Kingdom WC2N 5DU, London",
  "gl": "GB",
  "hl": "en",
  "results": [
    {"position": 1, "domain": "example.co.uk", "title": "...", "cite": "https://example.co.uk", "href": "/goto?url=..."}
  ],
  "targets": {"example.co.uk": {"position": 1, "found": true}},
  "ads": []
}
```

- `position` is the organic order; page 2 starts at 11.
- Results without a domain in `cite` (X, Reddit, forums) keep their slot with `"domain": null`; `--domain` ignores them.
- Google currently uses `/goto` redirects, so the domain comes from `cite`, not `href`.

## Limits

- Google throttles automated requests per IP: after ~10–20 queries it may show "unusual traffic". The script uses a persistent profile and reuses cookies; in headed mode you can solve the check once.
- On WSL without a desktop, run under `xvfb-run -a`; solving the check in an invisible window is not possible, so import a warm session with `--state`.
- `--headless` is more likely to trigger the bot-check; headed is the default.
- There is no proxy fallback by design: a challenge is a stop signal.
- Positions reflect visible organic results, not absolute SERP slots: AI Overview and ads are excluded, while app packs and site links may occupy their own blocks.

## Relation to DataForSEO

DataForSEO has been affected by "poisoned SERPs": pages where organic results are replaced with unrelated ones. Their `resolve_poisoned_results: true` option verifies the first page against Google's Web view and repairs organic items, but it returns a Web hybrid — no app pack, no site links, different ordering.

This skill shows the regular SERP a user sees in the city, so it is useful as an independent check of "what is actually in the SERP", not just "what the parser returned".

## Install as an agent skill

Copy or symlink the directory where your agent looks for skills:

```bash
ln -s "$PWD" ~/.omp/agent/skills/google-serp-uule
```

After a restart the agent sees `skill://google-serp-uule`.

## License

MIT. See [LICENSE](LICENSE).
