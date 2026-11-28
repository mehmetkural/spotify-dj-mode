"""SongBPM'den key + BPM (Spotify track id ile birebir eslesme)."""
import json, re, os, sys, time, urllib.parse, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
      "Accept": "text/html", "Origin": "https://songbpm.com", "Referer": "https://songbpm.com/"}
KEY_RE = re.compile(r'Key</span>\s*<span[^>]*>\s*([A-G][#b]?m?)\s*</span>')
BPM_RE = re.compile(r'BPM</span>\s*<span[^>]*>\s*([0-9.]+)\s*</span>')
SPOT_RE = re.compile(r'open\.spotify\.com/track/([A-Za-z0-9]+)')

def search(q):
    data = urllib.parse.urlencode({"query": q}).encode()
    hdr = dict(UA); hdr["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request("https://songbpm.com/searches", data=data, headers=hdr, method="POST")
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode("utf-8", "ignore")

def parse(html):
    out = {}
    pos = 0
    for m in SPOT_RE.finditer(html):
        chunk = html[pos:m.start()]
        pos = m.end()
        k, b = KEY_RE.search(chunk), BPM_RE.search(chunk)
        if k and b:
            out[m.group(1)] = {"key": k.group(1), "bpm": float(b.group(1))}
    return out

def main():
    from concurrent.futures import ThreadPoolExecutor
    tracks = json.load(open("cache/tracks.json"))
    cache = json.load(open("cache/songbpm.json")) if os.path.exists("cache/songbpm.json") else {}
    todo = [t for t in tracks if t["id"] not in cache]
    print(f"{len(tracks)} parca, {len(todo)} sorgu", flush=True)
    lock = __import__("threading").Lock()
    done = [0]
    def one(t):
        time.sleep(0.12)
        q = f'{t["title"]} {t["artist"].split(",")[0]}'
        try:
            res = parse(search(q))
        except Exception:
            res = {}
        with lock:
            cache[t["id"]] = res.get(t["id"])
            done[0] += 1
            if done[0] % 20 == 0:
                json.dump(cache, open("cache/songbpm.json", "w"), ensure_ascii=False)
                print(f"  {done[0]}/{len(todo)} bulunan={sum(1 for v in cache.values() if v)}", flush=True)
    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(one, todo))
    json.dump(cache, open("cache/songbpm.json", "w"), ensure_ascii=False, indent=1)
    print("bulunan:", sum(1 for v in cache.values() if v))

if __name__ == "__main__":
    main()
