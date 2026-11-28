import json, os, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
from spotify_api import preview_from_embed

tracks = json.load(open("cache/tracks.json"))
os.makedirs("audio", exist_ok=True)

def one(t):
    mp3 = f"audio/{t['id']}.mp3"; wav = f"audio/{t['id']}.wav"
    if os.path.exists(wav) and os.path.getsize(wav) > 1000:
        return t["id"], "cached"
    if not t.get("preview"):
        t["preview"] = preview_from_embed(t["id"])   # API preview vermediyse embed'den
    if not t.get("preview"):
        return t["id"], "no-preview"
    try:
        if not os.path.exists(mp3):
            req = urllib.request.Request(t["preview"], headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r, open(mp3, "wb") as f:
                f.write(r.read())
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", mp3, wav],
                       check=True, capture_output=True)
        return t["id"], "ok"
    except Exception as e:
        return t["id"], f"err {e}"

with ThreadPoolExecutor(max_workers=8) as ex:
    res = list(ex.map(one, tracks))
from collections import Counter
print(Counter(s.split()[0] for _, s in res))
json.dump(tracks, open("cache/tracks.json", "w"), ensure_ascii=False, indent=1)
json.dump(dict(res), open("cache/download.json", "w"))
