"""Deezer katalogundan BPM (ucretsiz). Sirayla + hiz sinirli, kota dostu."""
import json, os, sys, time, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0"}
LAST = [0.0]
MIN_GAP = 0.13          # ~7 istek/sn, kota sinirinin altinda

def get(u):
    dt = time.time() - LAST[0]
    if dt < MIN_GAP: time.sleep(MIN_GAP - dt)
    LAST[0] = time.time()
    for i in range(3):
        try:
            d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=15))
        except Exception:
            time.sleep(1.0); continue
        if isinstance(d, dict) and d.get("error"):
            time.sleep(1.5 * (i + 1)); continue
        return d
    return {}

def clean(s):
    for x in ["(feat.", "[feat.", "- Radio Edit", " - Spanish Version", " (Radio Edit)"]:
        s = s.replace(x, "")
    return s.strip()

def match(t):
    q = f'{clean(t["title"])} {t["artist"].split(",")[0]}'
    d = get("https://api.deezer.com/search?limit=5&q=" + urllib.parse.quote(q))
    dur = t["duration_ms"] / 1000.0
    best = next((r for r in d.get("data", []) if abs(r["duration"] - dur) <= 4), None)
    if not best:
        return None
    tr = get(f"https://api.deezer.com/track/{best['id']}")
    if "id" not in tr: return None
    return {"deezer_id": tr["id"], "deezer_title": tr["title"],
            "deezer_bpm": tr.get("bpm") or 0, "deezer_gain": tr.get("gain"),
            "deezer_isrc": tr.get("isrc")}

tracks = json.load(open("cache/tracks.json"))
cache = json.load(open("cache/deezer.json")) if os.path.exists("cache/deezer.json") else {}
todo = [t for t in tracks if t["id"] not in cache]
print(f"{len(tracks)} parca, {len(todo)} yeni sorgu", flush=True)
for i, t in enumerate(todo, 1):
    m = match(t)
    cache[t["id"]] = [m, "ok" if m else "no-match"]
    if i % 20 == 0:
        json.dump(cache, open("cache/deezer.json", "w"), ensure_ascii=False)
        print(f"  {i}/{len(todo)}", flush=True)
json.dump(cache, open("cache/deezer.json", "w"), ensure_ascii=False, indent=1)
print("bpm>0:", sum(1 for m, _ in cache.values() if m and m.get("deezer_bpm", 0) > 0))
