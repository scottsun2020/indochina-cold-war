"""Fetch free-licensed candidate images from Wikimedia Commons for cues that
lack a good match in the report. Downloads a few candidates per query into
assets/web/<slug>/ and records license/attribution in assets/web/candidates.json.

No API key needed. Review the candidates, then point CUE_IMAGES in
build_video.py at the ones you like (e.g. "web/domino_theory/cand_1.png").

Usage:  .venv/bin/python fetch_images.py
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

IMG_EXT = (".jpg", ".jpeg", ".png", ".svg", ".gif")

API = "https://commons.wikimedia.org/w/api.php"
UA = "ColdWarEduVideo/1.0 (personal educational slideshow; contact via local project)"
OUT = Path("assets/web")

# slug -> Commons search query (mapped to the cues that need a better visual)
QUERIES = {
    "superpowers":  "Cold War United States Soviet Union",       # cue 3: 美苏两大阵营
    "ideology":     "Cold War propaganda poster",                # cue 4: 意识形态对抗
    "blocs_map":    "Cold War world map alliances 1980",         # cue 5/7: 阵营/影响力
    "domino_theory": "domino theory Southeast Asia map",         # cue 14/15: 骨牌理论
    "realignment":  "Cold War Asia 1979 China Vietnam map",      # cue 24/25: 新格局
    "korea_38":     "Korean War 38th parallel division map",     # cue 8: 韩战 38度线
    "vietnam_war":  "Vietnam War American soldiers combat 1968",  # cue 16: 越战/代理战争
    "sino_viet_79": "Sino-Vietnamese War 1979",                   # cue 23: 1979 中越战争
    "little_saigon": "Little Saigon Westminster California",       # cue 26: 小西贡
    "thai_town":    "Thai Town Los Angeles",                      # cue 27: 泰国城/社区
}


def api_get(params):
    params = {**params, "format": "json"}
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def search(query, n=4):
    # over-fetch, then keep only real raster/vector images (skip PDF/DjVu/etc.)
    data = api_get({
        "action": "query", "generator": "search", "gsrsearch": query,
        "gsrnamespace": 6, "gsrlimit": n * 3, "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": 1280,
    })
    pages = data.get("query", {}).get("pages", {})
    items = []
    for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        title = (p.get("title") or "").lower()
        if not title.endswith(IMG_EXT):
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        thumb = ii.get("thumburl") or ii.get("url")
        if not thumb:
            continue
        md = ii.get("extmetadata", {})
        items.append({
            "title": p.get("title"),
            "url": thumb,
            "license": md.get("LicenseShortName", {}).get("value", "?"),
            "artist": md.get("Artist", {}).get("value", "?"),
        })
        if len(items) >= n:
            break
    return items


def download(url, dest, retries=3):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
                f.write(r.read())
            return
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < retries - 1:
                time.sleep(5 * (attempt + 1))   # back off on rate limit
                continue
            raise


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for slug, q in QUERIES.items():
        d = OUT / slug
        d.mkdir(exist_ok=True)
        if any(d.glob("cand_*")):
            print(f"\n[{slug}]  already fetched, skipping")
            continue
        print(f"\n[{slug}]  \"{q}\"")
        try:
            hits = search(q)
        except Exception as e:
            print(f"  search failed: {e}")
            continue
        for i, it in enumerate(hits):
            ext = "." + it["url"].rsplit(".", 1)[-1].split("?")[0].lower()
            if ext not in (".jpg", ".jpeg", ".png"):
                ext = ".jpg"
            dest = d / f"cand_{i}{ext}"
            try:
                download(it["url"], dest)
                index.append({"slug": slug, "file": str(dest), **it})
                print(f"   {dest.name}  [{it['license']}]  {it['title']}")
            except Exception as e:
                print(f"   FAIL {it['url']}: {e}")
            time.sleep(1.5)   # be polite to Wikimedia
        time.sleep(1.0)
    (OUT / "candidates.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n{len(index)} candidates saved under {OUT}/  (see candidates.json for licenses)")


if __name__ == "__main__":
    main()
