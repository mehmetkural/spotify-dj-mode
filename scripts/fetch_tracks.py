"""Playlist parca listesini cek (simdilik public embed: 100 parca limiti)."""
import re, json, sys, urllib.request

PL = "3neB2GwHcEvT3OsNHL4MhZ"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}

def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8","ignore")

def from_embed(pid):
    h = get(f"https://open.spotify.com/embed/playlist/{pid}")
    d = json.loads(re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', h, re.S).group(1))
    e = d["props"]["pageProps"]["state"]["data"]["entity"]
    return [{"uri": t["uri"], "id": t["uri"].split(":")[-1], "title": t["title"],
             "artist": t["subtitle"], "duration_ms": t["duration"],
             "preview": (t.get("audioPreview") or {}).get("url")} for t in e["trackList"]]

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "cache/tracks.json"
    t = from_embed(PL)
    json.dump(t, open(out, "w"), ensure_ascii=False, indent=1)
    print(len(t), "parca ->", out)
