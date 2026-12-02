#!/usr/bin/env python3
"""Localized Google SERP positions via the UULE cookie. No proxies, no paid APIs.

The UULE cookie tells Google the searcher's location. Google returns the same
localized SERP a user at those coordinates would see. Requires a real browser
(Google no longer serves results to plain HTTP clients).
"""

import argparse
import base64
import json
import os
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "google-serp-uule"
GEO_CACHE = CACHE_DIR / "geocode.json"
DEFAULT_PROFILE = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "google-serp-uule" / "profile"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

CAPTCHA_RE = re.compile(
    r"unusual traffic|подозрительный трафик|/sorry/|detected unusual|"
    r"автоматизированные запросы|not a robot",
    re.I,
)

EXTRACT_JS = r"""
() => {
  const body = document.body.innerText || '';
  let label = '';
  const mm = body.match(/([^\n]+)\n\s*∙\s*(?:Изменить регион|Update location|Change location|Aggiorna posizione)/);
  if (mm) label = mm[1].trim();
  if (!label) {
    const clone = document.body.cloneNode(true);
    clone.querySelectorAll('script,style,noscript,template').forEach(e => e.remove());
    const flat = (clone.textContent || '').replace(/\s+/g, ' ');
    const marker = flat.search(/(?:From your device|Based on your device|According to your device|Dal tuo dispositivo|In base al tuo dispositivo|Secondo il tuo dispositivo|Dalla tua posizione|По вашему IP-адресу|С вашего устройства|От вашего устройства)/i);
    if (marker > 0) {
      let w = flat.slice(Math.max(0, marker - 140), marker);
      w = w.replace(/.*(?:Footer links|Link piè di pagina|Результаты поиска|Italia\s*\|)\s*/i, '');
      label = w.split('|').pop().replace(/[\s\-–—]+$/, '').trim();
      label = label.replace(/([a-zа-яё])([A-ZА-ЯЁ0-9])/g, '$1 $2').replace(/^Italia\s*/i, '').trim();
    }
  }
  const captcha = /unusual traffic|подозрительный трафик|automated queries|not a robot/i.test(body)
                  || location.pathname.startsWith('/sorry');
  const results = [];
  const root = document.querySelector('#rso');
  if (root) {
    const seen = new Set();
    for (const a of root.querySelectorAll('a[jsname="UWckNb"], a.zReHs')) {
      if (a.closest('.ULSxyf')) continue;                      // AI overview / PAA
      const h3 = a.querySelector('h3');
      if (!h3) continue;                                       // skip sitelinks
      let blk = a;
      while (blk && blk !== root) {
        if (blk.querySelectorAll('h3').length === 1 && blk.querySelector('cite')) break;
        blk = blk.parentElement;
      }
      if (!blk || blk === root) continue;
      const citeEl = blk.querySelector('cite');
      const cite = (citeEl.innerText || '').trim();
      const hm = cite.match(/^(?:https?:\/\/)?([^\/\s›]+)/);
      if (!hm) continue;
      const rawDomain = hm[1].toLowerCase().replace(/^www\./, '');
      const domain = (/^[a-z0-9.-]+\.[a-z]{2,}$/i.test(rawDomain) && rawDomain !== 'google.com' && !rawDomain.endsWith('.google.com')) ? rawDomain : null;
      const title = h3.innerText.split('\n')[0].trim();
      const key = (domain || cite || title) + '|' + title;
      if (seen.has(key)) continue;
      seen.add(key);
      results.push({
        position: results.length + 1,
        domain,
        title,
        cite,
        href: a.getAttribute('href') || ''
      });
    }
  }
  const ads = [];
  for (const blk of document.querySelectorAll('#tads > div, #tads div[data-text-ad]')) {
    const citeEl = blk.querySelector('cite');
    const a = blk.querySelector('a[jsname="UWckNb"], a.zReHs, a[href^="http"]');
    if (!citeEl || !a) continue;
    const hm = (citeEl.innerText || '').trim().match(/^(?:https?:\/\/)?([^\/\s›]+)/);
    if (!hm) continue;
    const domain = hm[1].toLowerCase().replace(/^www\./, '');
    if (ads.some(x => x.domain === domain)) continue;
    ads.push({domain, title: ((blk.querySelector('h3') || a).innerText || '').split('\n')[0].trim()});
  }
  return {label, captcha, results, ads};
}
"""


def uule(lat: float, lon: float, radius: int = 93000) -> str:
    """Valentin-style UULE v2: base64 of the protobuf text form."""
    ts = int(time.time() * 1_000_000)
    text = (
        f"role:1\nproducer:12\nprovenance:6\ntimestamp:{ts}\n"
        f"latlng{{\nlatitude_e7:{round(lat * 1e7)}\nlongitude_e7:{round(lon * 1e7)}\n}}\n"
        f"radius:{radius}\n"
    )
    return "a+" + base64.b64encode(text.encode()).decode()


def geocode(place: str) -> tuple[float, float]:
    """Resolve a place name through Nominatim, cached on disk."""
    key = place.strip().lower()
    cache = {}
    if GEO_CACHE.exists():
        try:
            cache = json.loads(GEO_CACHE.read_text())
        except ValueError:
            cache = {}
    if key in cache:
        return cache[key]["lat"], cache[key]["lon"]

    query = urllib.parse.urlencode(
        {"q": place, "format": "jsonv2", "limit": 1, "accept-language": "ru"}
    )
    req = urllib.request.Request(
        f"https://nominatim.openstreetmap.org/search?{query}",
        headers={"User-Agent": "google-serp-uule/1.0 (local SEO tool)"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)
    if not data:
        raise SystemExit(f"geocode: no result for {place!r}")
    lat, lon = float(data[0]["lat"]), float(data[0]["lon"])
    cache[key] = {"lat": lat, "lon": lon, "name": data[0].get("display_name", "")}
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    GEO_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=2))
    return lat, lon


def normalize_domain(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"^[a-z]+://", "", value)
    value = value.split("/")[0].split("?")[0]
    return value[4:] if value.startswith("www.") else value


def load_state(path: Path | None) -> list[dict]:
    if not path:
        return []
    if not path.exists():
        raise SystemExit(f"state file not found: {path}")
    data = json.loads(path.read_text())
    return data.get("cookies", [])


def build_url(host: str, query: str, hl: str, gl: str, start: int) -> str:
    params = {"q": query, "hl": hl, "gl": gl, "num": "10", "pws": "0"}
    if start:
        params["start"] = str(start)
    return f"https://{host}/search?" + urllib.parse.urlencode(params)


def wait_for_captcha(page, timeout: int, headless: bool) -> None:
    if headless or timeout <= 0:
        raise SystemExit(
            "Google returned its bot-check page. Re-run headed, solve the check once, "
            "and keep the profile/state: next runs reuse the cookies."
        )
    print("Google bot-check. Solve it in the browser window; waiting...", file=sys.stderr)
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(3)
        try:
            text = page.inner_text("body", timeout=5000)
        except Exception:
            continue
        if not CAPTCHA_RE.search(text) and "/sorry" not in page.url:
            print("Bot-check passed.", file=sys.stderr)
            return
    raise SystemExit("Timed out waiting for the bot-check to be solved.")


def search_page(page, url: str, timeout: int, headless: bool, debug_dir: Path | None, captcha_timeout: int) -> dict:
    page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
    try:
        page.wait_for_selector("#rso, #search", timeout=timeout * 1000)
    except Exception:
        pass
    page.wait_for_timeout(800)

    body = ""
    try:
        body = page.inner_text("body", timeout=5000)
    except Exception:
        pass
    if CAPTCHA_RE.search(body) or "/sorry" in page.url:
        if debug_dir:
            debug_dir.mkdir(parents=True, exist_ok=True)
            (debug_dir / "captcha.html").write_text(page.content(), encoding="utf-8")
            page.screenshot(path=str(debug_dir / "captcha.png"))
        wait_for_captcha(page, captcha_timeout, headless)
        page.goto(url, wait_until="domcontentloaded", timeout=timeout * 1000)
        page.wait_for_timeout(1200)

    return page.evaluate(EXTRACT_JS)


def run_query(page, args, lat: float, lon: float, geo_name: str) -> dict:
    cookie_domain = args.cookie_domain or "." + args.google_host.split(":", 1)[0].removeprefix("www.")
    page.context.add_cookies([{
        "name": "UULE",
        "value": uule(lat, lon, args.radius),
        "domain": cookie_domain,
        "path": "/",
    }])

    merged, label, ads_seen = [], "", []
    for start in range(0, args.top, 10):
        if start:
            time.sleep(args.delay + random.uniform(0, 0.8))
        url = build_url(args.google_host, args.query, args.hl, args.gl, start)
        data = None
        for attempt in range(3):
            data = search_page(
                page,
                url,
                args.timeout,
                args.headless,
                Path(args.debug_dir) if args.debug_dir else None,
                args.captcha_timeout,
            )
            if not data.get("captcha"):
                break
            wait_for_captcha(page, args.captcha_timeout, args.headless)
        if not data or data.get("captcha"):
            raise SystemExit("Google keeps returning the bot-check page; stop and retry later.")
        label = label or data.get("label", "")
        for item in data.get("results", []):
            item["position"] = start + item["position"]
            merged.append(item)
        for ad in data.get("ads", []):
            if ad["domain"] not in [x["domain"] for x in ads_seen]:
                ads_seen.append(ad)

    targets = {}
    for target in args.domain or []:
        t = normalize_domain(target)
        hit = next((r for r in merged if r["domain"] and (r["domain"] == t or
                    (args.subdomains and r["domain"].endswith("." + t)))), None)
        targets[t] = {"position": hit["position"] if hit else None, "found": bool(hit)}

    return {
        "query": args.query,
        "geo": geo_name,
        "coordinates": {"lat": lat, "lon": lon},
        "serp_location": label,
        "gl": args.gl,
        "hl": args.hl,
        "results": merged,
        "targets": targets,
        "ads": ads_seen if args.ads else [],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--query", help="search query")
    src.add_argument("--queries", help="file with one query per line")
    ap.add_argument("--geo", help="place name, e.g. 'Владивосток' or 'Almaty'")
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--gl", default="RU", help="country code for gl (default RU)")
    ap.add_argument("--hl", default="ru", help="interface language (default ru)")
    ap.add_argument("--domain", action="append", help="target domain to locate (repeatable)")
    ap.add_argument("--subdomains", action="store_true", help="count subdomains of --domain")
    ap.add_argument("--top", type=int, default=10, help="how many organic results to fetch")
    ap.add_argument("--radius", type=int, default=93000, help="UULE radius in meters")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between SERP requests")
    ap.add_argument("--timeout", type=int, default=30, help="page timeout in seconds")
    ap.add_argument("--profile", default=str(DEFAULT_PROFILE), help="persistent browser profile")
    ap.add_argument("--state", help="Playwright storage-state JSON with warm Google cookies")
    ap.add_argument("--save-state", help="write cookies back to this state file on exit")
    ap.add_argument("--headless", action="store_true", help="run without a window (not recommended)")
    ap.add_argument("--google-host", default="www.google.com")
    ap.add_argument("--cookie-domain", help="cookie domain (default derived from --google-host)")
    ap.add_argument("--captcha-timeout", type=int, default=180)
    ap.add_argument("--debug-dir", help="save HTML/screenshot when Google blocks")
    ap.add_argument("--ads", action="store_true", help="also extract top ads")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--out", help="write JSON to this file")
    args = ap.parse_args()

    if args.query:
        queries = [args.query]
    else:
        queries = [q.strip() for q in Path(args.queries).read_text(encoding="utf-8").splitlines() if q.strip()]
        if not queries:
            raise SystemExit("--queries file is empty")

    if args.lat is not None and args.lon is not None:
        lat, lon, geo_name = args.lat, args.lon, args.geo or f"{args.lat},{args.lon}"
    elif args.geo:
        lat, lon = geocode(args.geo)
        geo_name = args.geo
    else:
        raise SystemExit("provide --geo or both --lat and --lon")

    from playwright.sync_api import sync_playwright

    state_cookies = load_state(Path(args.state) if args.state else None)
    Path(args.profile).mkdir(parents=True, exist_ok=True)

    reports = []
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            args.profile,
            headless=args.headless,
            locale="ru-RU" if args.hl == "ru" else "en-US",
            viewport={"width": 1366, "height": 900},
            args=["--disable-blink-features=AutomationControlled", f"--lang={args.hl}"],
            ignore_default_args=["--enable-automation"],
        )
        if state_cookies:
            ctx.add_cookies(state_cookies)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()

        # Warm up on google.com so Google hands out its normal cookies first.
        try:
            page.goto(f"https://{args.google_host}/", wait_until="domcontentloaded",
                      timeout=args.timeout * 1000)
            page.wait_for_timeout(1200)
        except Exception:
            pass

        try:
            for i, query in enumerate(queries):
                args.query = query
                if i:
                    time.sleep(args.delay + random.uniform(0, 0.8))
                reports.append(run_query(page, args, lat, lon, geo_name))
        finally:
            if args.save_state:
                ctx.storage_state(path=args.save_state)
            ctx.close()

    payload = reports[0] if len(reports) == 1 else {"geo": geo_name, "reports": reports}
    if args.out:
        Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for rep in reports:
            print(f"\n{rep['query']}  |  {rep['geo']}  |  SERP: {rep['serp_location'] or '?'}")
            for r in rep["results"]:
                print(f"{r['position']:>3}. {(r['domain'] or '?'):<32} {r['title'][:70]}")
            for t, v in rep["targets"].items():
                print(f"  target {t}: " + (f"#{v['position']}" if v["found"] else "not found"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
