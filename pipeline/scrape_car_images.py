#!/usr/bin/env python3
"""Scrape openly licensed photos of BART cars and keep a record of every source.

Sources: Wikimedia Commons (api.php) and CC-licensed Flickr photos through Openverse.
Accepted licenses: public domain, CC0, CC BY, CC BY-SA. Everything else is skipped and counted.

    uv run --with requests pipeline/scrape_car_images.py scrape
    uv run --with pillow python -I pipeline/scrape_car_images.py sheets   # numbered sheets to classify from
    uv run --with pillow python -I pipeline/scrape_car_images.py final    # one sheet per car type and view

Images go to data/car_images/<car_type>/ (gitignored). docs/car-sources.csv is the record.
Its car_type and view columns are set by hand after looking at the contact sheets, and a
re-run keeps them: it only appends new photos, re-downloads files that are missing, and moves
files into the folder their car_type names. Downloaded files are only ever written to disk and
opened as images.
"""
import csv
import html
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

Session = Any  # requests.Session; requests is only imported by the scrape command
Row = dict[str, Any]

ROOT = Path(__file__).resolve().parent.parent
IMG_DIR = ROOT / "data" / "car_images"
CONTACT_DIR = IMG_DIR / "contact"
MANIFEST = IMG_DIR / "manifest.json"  # title, date and skip counts; not needed to rebuild
SOURCES_CSV = ROOT / "docs" / "car-sources.csv"
COLUMNS = ["file", "car_type", "view", "source_site", "page_url", "image_url", "author", "license", "width", "height"]

USER_AGENT = "rail-map-research/0.1 (personal non-commercial use)"
MAX_IMAGES = 400
MAX_TOTAL_BYTES = 1_500_000_000
MAX_FILE_BYTES = 30_000_000
DELAY_S = 1.5  # between requests; Commons answers 429 to anonymous clients that go faster
# Standard Commons thumbnail widths. Commons answers 429 for bulk fetches of original files and
# asks for these sizes instead, so originals are never downloaded.
THUMB_STEPS = [500, 960, 1280, 1920]
LANDSCAPE_MAX_WIDTH = 1920
PORTRAIT_MAX_WIDTH = 1280  # keeps the long side of a portrait photo near 2000 px

CAR_TYPES = ["fotf", "legacy_a", "other"]  # "other" holds B/C cars, eBART and anything unidentifiable
VIEWS = ["front", "left", "right", "side", "rear", "roof", "underside", "interior", "cab"]
UNCLASSIFIED = "unclassified"

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
# (category, car type it implies or None to guess). Order is download priority.
COMMONS_CATEGORIES = [
    ("Category:BART D and E cars", "fotf"),
    ("Category:BART A cars", "legacy_a"),
    ("Category:BART train interiors", None),
]
COMMONS_LAST_CATEGORIES = [("Category:Unidentified BART rolling stock", None)]  # fills what is left of the cap
COMMONS_SEARCHES = [
    "BART Fleet of the Future", "BART Fleet of the Future cab", "BART new train car",
    "BART train interior", "BART operator cab", "BART train cab console", "BART train roof",
    "BART underside", "BART train truck bogie", "BART Hayward shop", "BART maintenance shop car",
    "BART A car", "BART legacy train",
]
OPENVERSE_API = "https://api.openverse.org/v1/images/"
OPENVERSE_QUERIES = [
    "BART Fleet of the Future", "BART new train car", "BART train cab", "BART train interior",
    "BART train operator", "BART train", "BART legacy train car", "BART maintenance shop",
]
OPENVERSE_PAGES = 3  # 20 results a page for anonymous clients

IS_BART = re.compile(r"\bBART\b|Bay Area Rapid Transit")
OTHER_ROLLING_STOCK = re.compile(r"BART (B|C1 and C2) cars|Stadler GTW|Cable Liner|parade float|track geometry|eBART")
FOTF_HINT = re.compile(r"fleet of the future|new (bart )?(train|car)|BART D and E cars|\b[DE][- ]car", re.I)
FOTF_FIRST_YEAR = 2018


def license_ok(name: str) -> bool:
    """True for public domain, CC0, CC BY and CC BY-SA. NC, ND and everything else is refused."""
    s = name.strip().lower().replace("-", " ")
    if re.search(r"\b(nc|nd)\b", s):
        return False
    return bool(re.match(r"(cc0|public domain|pd\b|cc by( sa)?( \d|$))", s))


def self_check() -> None:
    for good in ["CC BY-SA 4.0", "CC BY 2.0", "CC0", "CC0 1.0", "Public domain", "Public Domain Mark 1.0", "PD-USGov", "CC BY-SA 3.0 us"]:
        assert license_ok(good), good
    for bad in ["CC BY-NC 2.0", "CC BY-NC-ND 2.0", "CC BY-ND 2.0", "CC BY-NC-SA 2.0", "GFDL", "Attribution", "", "Copyrighted free use"]:
        assert not license_ok(bad), bad
    assert guess_car_type(None, "", "BART Fleet of the Future at Milpitas", "2021") == "fotf"
    assert guess_car_type(None, "BART A cars", "x", "1995") == "legacy_a"
    assert guess_car_type(None, "BART C1 and C2 cars", "C car", "2010") is None
    assert safe_name("File:A/b ..\\c?.JPG") == "A_b_c"
    assert thumb_width(4000, 3000) == 1920 and thumb_width(3000, 4000) == 1280
    assert thumb_width(1920, 1440) == 1280 and thumb_width(1024, 768) == 960 and thumb_width(500, 400) is None


def guess_car_type(hint: str | None, categories: str, text: str, date: str | None) -> str | None:
    """First guess only. The hand-set car_type column in the CSV is what counts."""
    if hint:
        return hint
    if FOTF_HINT.search(categories + " " + text):
        return "fotf"
    if "BART A cars" in categories:
        return "legacy_a"
    if OTHER_ROLLING_STOCK.search(categories):
        return None
    year = re.search(r"(19|20)\d\d", date or "")
    return "fotf" if year and int(year.group()) >= FOTF_FIRST_YEAR else "legacy_a"


def thumb_width(width: int, height: int) -> int | None:
    """Largest standard thumbnail that is narrower than the original. None when the original is too small."""
    limit = PORTRAIT_MAX_WIDTH if height > width else LANDSCAPE_MAX_WIDTH
    return max((step for step in THUMB_STEPS if step < width and step <= limit), default=None)


def safe_name(title: str) -> str:
    stem = re.sub(r"^File:", "", title).rsplit(".", 1)[0]
    return re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_")[:48]


def plain(markup: str | None) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup or ""))).strip()


def http_get(session: Session, url: str, params: dict | None = None) -> Any:
    """GET with a polite delay. Waits out 429 and 5xx. Returns None when the request cannot succeed."""
    for _ in range(6):
        try:
            r = session.get(url, params=params, timeout=60)
        except OSError as e:  # requests errors subclass OSError
            print(f"  network error {e}, retrying", file=sys.stderr)
            time.sleep(10)
            continue
        if r.status_code == 200:
            time.sleep(DELAY_S)
            return r
        if r.status_code != 429 and r.status_code < 500:
            print(f"  HTTP {r.status_code} for {url}", file=sys.stderr)
            return None
        retry_after = r.headers.get("Retry-After", "")
        wait = min(int(retry_after) if retry_after.isdigit() else 30, 300) + 2
        print(f"  HTTP {r.status_code}, waiting {wait}s", file=sys.stderr)
        time.sleep(wait)
    return None


def commons_pages(session: Session, generator_params: dict) -> Iterator[dict]:
    params = {
        "action": "query", "format": "json", **generator_params,
        "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
        "iiextmetadatafilter": "Artist|LicenseShortName|DateTimeOriginal|Credit|Categories|ImageDescription",
    }
    cont = {}
    while True:
        r = http_get(session, COMMONS_API, {**params, **cont})
        if r is None:
            return
        data = r.json()
        yield from data.get("query", {}).get("pages", {}).values()
        cont = data.get("continue")
        if not cont or generator_params["generator"] == "search":  # one page of results per search
            return


def commons_thumbs(session: Session, wanted: dict[str, int]) -> dict[str, tuple[str, int, int]]:
    """Maps file title to (thumbnail url, width, height). wanted maps file title to thumbnail width."""
    thumbs = {}
    for width in sorted(set(wanted.values())):
        titles = [title for title, w in wanted.items() if w == width]
        for i in range(0, len(titles), 25):
            r = http_get(session, COMMONS_API, {"action": "query", "format": "json", "titles": "|".join(titles[i:i + 25]),
                                                "prop": "imageinfo", "iiprop": "url", "iiurlwidth": width})
            for page in (r.json().get("query", {}).get("pages", {}).values() if r else []):
                info = (page.get("imageinfo") or [{}])[0]
                if "/thumb/" in info.get("thumburl", ""):
                    thumbs[page["title"]] = (info["thumburl"], info["thumbwidth"], info["thumbheight"])
    return thumbs


def commons_subcategories(session: Session, category: str, depth: int = 2) -> Iterator[str]:
    yield category
    if depth == 0:
        return
    r = http_get(session, COMMONS_API, {"action": "query", "format": "json", "list": "categorymembers",
                                        "cmtitle": category, "cmtype": "subcat", "cmlimit": 200})
    for sub in (r.json()["query"]["categorymembers"] if r else []):
        yield from commons_subcategories(session, sub["title"], depth - 1)


def commons_candidates(session: Session, skipped: Counter, flickr_ids: set[str],
                       categories: list[tuple[str, str | None]], searches: list[str]) -> Iterator[Row]:
    def from_pages(pages: Iterator[dict], hint: str | None, must_mention_bart: bool) -> Iterator[Row]:
        accepted, wanted = [], {}
        for page in pages:
            info = (page.get("imageinfo") or [{}])[0]
            meta = {k: v.get("value", "") for k, v in info.get("extmetadata", {}).items()}
            categories_text = meta.get("Categories", "")
            text = page.get("title", "") + " " + plain(meta.get("ImageDescription"))
            if info.get("mime") != "image/jpeg":  # photos only; PNG and SVG on Commons are mostly drawings
                continue
            if must_mention_bart and not IS_BART.search(text + " " + categories_text):
                continue
            license_name = plain(meta.get("LicenseShortName"))
            if not license_ok(license_name):
                skipped["license:" + (license_name or "none stated")] += 1
                continue
            car_type = guess_car_type(hint, categories_text, text, meta.get("DateTimeOriginal"))
            if car_type is None:
                skipped["other rolling stock"] += 1
                continue
            width = thumb_width(info["width"], info["height"])
            if width is None:
                skipped[f"original under {THUMB_STEPS[0]} px wide"] += 1
                continue
            flickr_ids.update(re.findall(r"flickr\.com/photos/[^/\"]+/(\d+)", meta.get("Credit", "")))
            wanted[page["title"]] = width
            accepted.append({
                "name": f"commons_{page['pageid']}_{safe_name(page['title'])}.jpg", "car_type": car_type,
                "source_site": "Wikimedia Commons", "page_url": info.get("descriptionurl", ""),
                "author": plain(meta.get("Artist")) or "unknown", "license": license_name,
                "date": plain(meta.get("DateTimeOriginal")), "title": page["title"],
            })
        thumbs = commons_thumbs(session, wanted)
        for c in accepted:
            if c["title"] in thumbs:
                c["image_url"], c["width"], c["height"] = thumbs[c["title"]]
                yield c

    for root, hint in categories:
        for category in commons_subcategories(session, root):
            pages = commons_pages(session, {"generator": "categorymembers", "gcmtitle": category, "gcmtype": "file", "gcmlimit": 50})
            yield from from_pages(pages, hint, must_mention_bart=False)
    for query in searches:
        pages = commons_pages(session, {"generator": "search", "gsrnamespace": 6, "gsrlimit": 50, "gsrsearch": query + " filetype:bitmap"})
        yield from from_pages(pages, None, must_mention_bart=True)


def openverse_candidates(session: Session, skipped: Counter, flickr_ids: set[str]) -> Iterator[Row]:
    names = {"by": "CC BY", "by-sa": "CC BY-SA", "cc0": "CC0", "pdm": "Public Domain Mark"}
    counted = set()
    for query in OPENVERSE_QUERIES:
        for page in range(1, OPENVERSE_PAGES + 1):
            r = http_get(session, OPENVERSE_API, {"q": query, "source": "flickr", "page_size": 20, "page": page})
            data = r.json() if r else {}
            for item in data.get("results", []):
                tags = " ".join(t.get("name", "") for t in item.get("tags") or [])
                text = f"{item.get('title') or ''} {tags}"
                if not re.search(r"\bbart\b", text, re.I) or item["id"] in counted:
                    continue
                counted.add(item["id"])
                code = item.get("license", "")
                license_name = f"{names.get(code, 'CC ' + code.upper())} {item.get('license_version') or ''}".strip()
                if not license_ok(license_name):
                    skipped["license:" + license_name] += 1
                    continue
                photo_id = item.get("foreign_landing_url", "").rstrip("/").rsplit("/", 1)[-1]
                if not photo_id.isdigit():
                    photo_id = item["id"]
                elif photo_id in flickr_ids:
                    continue  # the same photo is already on Commons
                yield {
                    "name": f"flickr_{safe_name(photo_id)}_{safe_name(item.get('title') or '')}.jpg",
                    "car_type": guess_car_type(None, "", text, ""), "source_site": "Flickr via Openverse",
                    "page_url": item.get("foreign_landing_url", ""), "image_url": item["url"],
                    "author": item.get("creator") or "unknown", "license": license_name,
                    "width": item.get("width") or "", "height": item.get("height") or "",
                    "date": "", "title": item.get("title") or "",
                }
            if page >= data.get("page_count", 0):
                break


def find_file(name: str) -> Path | None:
    return next((IMG_DIR / d / name for d in CAR_TYPES if (IMG_DIR / d / name).exists()), None)


def download(session: Session, url: str, dest: Path) -> int:
    """Returns the bytes written, or 0 when the download was refused or failed."""
    r = http_get(session, url)
    if r is None:
        return 0
    body = r.content
    is_image = body[:3] == b"\xff\xd8\xff" or body[:8] == b"\x89PNG\r\n\x1a\n"
    if not is_image or len(body) > MAX_FILE_BYTES:
        print(f"  refused {url}: not a JPEG/PNG or over {MAX_FILE_BYTES} bytes", file=sys.stderr)
        return 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    tmp.write_bytes(body)
    tmp.rename(dest)
    return len(body)


def load_rows() -> list[Row]:
    if not SOURCES_CSV.exists():
        return []
    with SOURCES_CSV.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_rows(rows: list[Row]) -> None:
    SOURCES_CSV.parent.mkdir(parents=True, exist_ok=True)
    tmp = SOURCES_CSV.with_suffix(".part")  # a stop must not cut short the columns set by hand
    with tmp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(SOURCES_CSV)


def scrape() -> None:
    import requests

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    rows = load_rows()
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"images": {}}
    in_csv = {Path(r["file"]).name for r in rows}
    known = set(in_csv)
    skipped, flickr_ids, failed = Counter(), set(), []
    total_bytes = sum(p.stat().st_size for d in CAR_TYPES for p in (IMG_DIR / d).glob("*") if p.is_file())

    for i, row in enumerate(rows):  # rebuild data/ from the CSV, and put files where car_type says
        name = Path(row["file"]).name
        dest = IMG_DIR / row["car_type"] / name
        here = find_file(name)
        if here is None:
            print(f"[{i + 1}/{len(rows)}] missing, fetching {name}")
            got = download(session, row["image_url"], dest)
            total_bytes += got
            if not got:
                failed.append(name)
        elif here != dest:
            dest.parent.mkdir(parents=True, exist_ok=True)
            here.rename(dest)
        row["file"] = f"{row['car_type']}/{name}"

    def candidates() -> Iterator[Row]:
        yield from commons_candidates(session, skipped, flickr_ids, COMMONS_CATEGORIES, COMMONS_SEARCHES)
        yield from openverse_candidates(session, skipped, flickr_ids)
        yield from commons_candidates(session, skipped, flickr_ids, COMMONS_LAST_CATEGORIES, [])

    for c in candidates():
        name = c["name"]
        if name in known:
            if name in in_csv:
                manifest["images"][name] = {"date": c["date"], "title": c["title"]}
            continue
        known.add(name)
        if len(rows) >= MAX_IMAGES or total_bytes >= MAX_TOTAL_BYTES:
            skipped["over the image or size cap"] += 1
            continue
        got = download(session, c["image_url"], IMG_DIR / c["car_type"] / name)
        if not got:
            failed.append(name)
            continue
        total_bytes += got
        manifest["images"][name] = {"date": c["date"], "title": c["title"]}
        rows.append({**{k: c.get(k, "") for k in COLUMNS}, "file": f"{c['car_type']}/{name}", "view": UNCLASSIFIED})
        in_csv.add(name)
        print(f"[{len(rows)}] {c['car_type']} {name} ({got // 1024} KB)", flush=True)
        save_rows(rows)  # after every file, so an interrupted run loses nothing

    save_rows(rows)
    manifest["skipped_last_run"] = dict(skipped)
    manifest["failed_last_run"] = failed
    MANIFEST.write_text(json.dumps(manifest, indent=1))
    print(f"\n{len(rows)} images in the CSV, {total_bytes / 1e6:.0f} MB on disk")
    print("by car type:", dict(Counter(r["car_type"] for r in rows)))
    print("skipped:", json.dumps(dict(skipped), indent=1))
    print("failed downloads:", failed)


def contact_sheet(items: list[tuple[str, Path]], path: Path, cols: int, cell: tuple[int, int]) -> None:
    """items is a list of (label, image path). Writes one JPEG grid with the label drawn on each cell."""
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    cell_w, cell_h = cell
    grid_rows = -(-len(items) // cols)
    sheet = Image.new("RGB", (cols * cell_w, grid_rows * cell_h), "white")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=22)
    for i, (label, image_path) in enumerate(items):
        x, y = (i % cols) * cell_w, (i // cols) * cell_h
        try:
            with Image.open(image_path) as im:
                im.draft("RGB", (cell_w * 2, cell_h * 2))
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((cell_w - 4, cell_h - 4))
                sheet.paste(im, (x + (cell_w - im.width) // 2, y + (cell_h - im.height) // 2))
        except Exception as e:  # an unreadable download must not stop the sheet
            draw.text((x + 8, y + cell_h // 2), f"unreadable: {type(e).__name__}", fill="red", font=font)
        box = draw.textbbox((x + 4, y + 2), label, font=font)
        draw.rectangle((box[0] - 4, box[1] - 2, box[2] + 4, box[3] + 4), fill="black")
        draw.text((x + 4, y + 2), label, fill="yellow", font=font)
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, quality=85)
    print(path)


def sheets() -> None:
    """Numbered sheets over every CSV row. The number is the CSV row (1 is the first data row)."""
    numbered = [(str(i + 1), IMG_DIR / r["file"]) for i, r in enumerate(load_rows())]
    for start in range(0, len(numbered), 20):
        contact_sheet(numbered[start:start + 20], CONTACT_DIR / f"classify_{start // 20 + 1:02d}.jpg", cols=5, cell=(400, 320))


def final() -> None:
    """One sheet per car type and view, plus the counts the coverage report is written from."""
    def day(date: str) -> str:  # Commons dates are free text; Openverse gives none
        found = re.search(r"\d{4}-\d{2}-\d{2}", date)
        return found.group() if found else date

    rows = load_rows()
    dates = (json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"images": {}})["images"]
    for car_type in CAR_TYPES[:2]:
        print(f"\n{car_type}: {sum(r['car_type'] == car_type for r in rows)} photos, "
              f"{sum(r['car_type'] == car_type and r['view'] == 'unusable' for r in rows)} unusable")
        for view in VIEWS:
            hits = [r for r in rows if r["car_type"] == car_type and view in r["view"].split("+")]
            authors = {r["author"] for r in hits}
            days = {(r["author"], day(dates.get(Path(r["file"]).name, {}).get("date", ""))) for r in hits}
            print(f"  {view:10} photos={len(hits):3} photographers={len(authors):3} photographer-days={len(days):3}")
            if hits:
                labelled = [(Path(r["file"]).name[:24], IMG_DIR / r["file"]) for r in hits]
                contact_sheet(labelled, CONTACT_DIR / f"final_{car_type}_{view}.jpg", cols=6, cell=(330, 270))


if __name__ == "__main__":
    self_check()
    commands = {"scrape": scrape, "sheets": sheets, "final": final}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
