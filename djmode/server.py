#!/usr/bin/env python3
"""DJ Mode — Spotify icin fade gecisli calma yardimcisi.

Spotify API iki sarki ust uste calamaz; bu yuzden gecis, sistem sesi
yumusakca kisilip yeni parca baslatilip tekrar acilarak yapilir.
"""
import json, os, subprocess, sys, threading, time, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
os.chdir(ROOT)
import spotify_api as sp
import api_extra as ax
import analyze as an

TOKEN_FILE = "cache/oauth_dj.json"
PORT = 8899
STATE = {"auto": False, "fade": 1.5, "busy": False, "last": "hazir", "auth": None, "mode": "fade"}

# gecis modlari: out/in = saniye (None -> fade kaydiricisi), gap = gecis sonrasi sessizlik
MODES = {
    "fade": {"out": None, "in": None, "gap": 0.0},   # yumusak
    "slam": {"out": 0.18, "in": 0.18, "gap": 0.02},  # hizli kes
    "cut":  {"out": 0.0,  "in": 0.0,  "gap": 0.0},   # aninda
    "dip":  {"out": None, "in": None, "gap": 0.9},   # kis -> gec -> bekle -> ac
    "slow": {"out": 4.0,  "in": 3.0,  "gap": 0.0},   # uzun erime
    "oto":  {"out": None, "in": None, "gap": 0.0},   # BPM farkina gore kendisi secer
}


def pick_mode(dbpm):
    """BPM farkina gore gecis modu: yakin -> cut, orta -> slam, uzak -> fade."""
    if dbpm is None:
        return "fade"
    a = abs(dbpm)
    if a <= 2.0:
        return "cut"
    if a <= 6.0:
        return "slam"
    return "fade"
LOCK = threading.Lock()


# ---------- ses ----------
def get_volume():
    out = subprocess.run(["osascript", "-e", "output volume of (get volume settings)"],
                         capture_output=True, text=True).stdout.strip()
    return int(out or 50)


def fade(target, seconds=1.5, steps=None, curve="equal"):
    """Ses seviyesini yumusakca degistir. curve='equal' esit-guclu (kulağa daha dogal)."""
    import math
    cur = get_volume()
    if cur == target:
        return
    if seconds <= 0.05:
        subprocess.run(["osascript", "-e", "set volume output volume %d" % target], capture_output=True)
        return
    steps = steps or max(4, min(24, int(seconds * 14)))
    script = []
    for i in range(1, steps + 1):
        t = i / steps
        if curve == "equal":
            # 0->1 arasi esit-guclu egri
            w = math.sin(t * math.pi / 2) if target > cur else math.cos(t * math.pi / 2)
            if target > cur:
                v = cur + (target - cur) * w
            else:
                v = target + (cur - target) * w
        else:
            v = cur + (target - cur) * t
        script += ["set volume output volume %d" % round(v), "delay %.3f" % (seconds / steps)]
    subprocess.run(["osascript"] + sum([["-e", x] for x in script], []), capture_output=True)


# ---------- token ----------
def load_token():
    if os.path.exists(TOKEN_FILE):
        d = json.load(open(TOKEN_FILE))
        return d.get("access"), d.get("refresh"), d.get("expires", 0)
    return None, None, 0


def refresh_access():
    access, refresh, exp = load_token()
    if access and time.time() < exp - 60:
        return access
    if not refresh:
        return None
    env = sp.load_env()
    d = sp._req(sp.TOKEN_URL, {"grant_type": "refresh_token", "refresh_token": refresh,
                               "client_id": env["SPOTIFY_CLIENT_ID"]})
    save_token(d)
    return d["access"]


def save_token(d):
    data = {"access": d.get("access_token"), "refresh": d.get("refresh_token"),
            "expires": time.time() + d.get("expires_in", 3600)}
    json.dump(data, open(TOKEN_FILE, "w"))


def do_auth():
    env = sp.load_env()
    env["SPOTIFY_DJ_SCOPES"] = ax.DJ_SCOPES
    old = sp.SCOPES
    sp.SCOPES = ax.DJ_SCOPES
    try:
        tok = sp.authorize(env)          # tarayicida bir kez onay
        d = {"access_token": tok, "expires_in": 3300}
        # refresh token'i sp.authorize cache/oauth.json'a yazdi
        rt = json.load(open("cache/oauth.json")).get("refresh_token")
        d["refresh_token"] = rt
        save_token(d)
        STATE["auth"] = "ok"
    except Exception as e:
        STATE["auth"] = f"hata: {e}"
    finally:
        sp.SCOPES = old


# ---------- canli BPM (tanimadigimiz parcalar) ----------
LIVE_FILE = "cache/live_bpm.json"
LIVE = json.load(open(LIVE_FILE)) if os.path.exists(LIVE_FILE) else {}
LIVE_LOCK = threading.Lock()
PENDING = set()


def live_lookup(tid, title=None, artist=None):
    """Onbellekte varsa BPM, yoksa arka planda analiz baslat."""
    with LIVE_LOCK:
        if tid in LIVE:
            return LIVE[tid]
    if tid not in PENDING:
        PENDING.add(tid)
        threading.Thread(target=_analyze_worker, args=(tid, title, artist), daemon=True).start()
    return None


def _analyze_worker(tid, title=None, artist=None):
    try:
        res = analyze_track(tid, title, artist)
        with LIVE_LOCK:
            LIVE[tid] = res
            json.dump(LIVE, open(LIVE_FILE, "w"), ensure_ascii=False)
    except Exception as e:
        with LIVE_LOCK:
            LIVE[tid] = {"bpm": None, "err": str(e)[:80]}
    finally:
        PENDING.discard(tid)


def analyze_track(tid, title=None, artist=None):
    """30s preview indir -> BPM olc. Preview yoksa Deezer'a sor."""
    url = sp.preview_from_embed(tid)
    if url:
        mp3, wav = f"/tmp/dj_{tid}.mp3", f"/tmp/dj_{tid}.wav"
        try:
            import urllib.request
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            open(mp3, "wb").write(urllib.request.urlopen(req, timeout=25).read())
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", mp3, wav],
                           check=True, capture_output=True)
            x, sr = an.load_wav(wav)
            bpm, conf = an.estimate_bpm(x, sr)
            if bpm:
                while bpm < 80: bpm *= 2
                while bpm >= 160: bpm /= 2
                return {"bpm": round(bpm, 1), "src": "analiz", "conf": round(conf, 2)}
        except Exception:
            pass
        finally:
            for f in (mp3, wav):
                try: os.remove(f)
                except Exception: pass
    # yedek: Deezer katalogu (baslik + sanatci)
    if title and artist:
        try:
            import urllib.parse, urllib.request, json as _j
            q = urllib.parse.quote(f"{title} {artist.split(',')[0]}")
            req = urllib.request.Request("https://api.deezer.com/search?limit=3&q=" + q,
                                         headers={"User-Agent": "Mozilla/5.0"})
            d = _j.load(urllib.request.urlopen(req, timeout=15))
            for r in d.get("data", [])[:3]:
                tr = _j.load(urllib.request.urlopen(
                    urllib.request.Request(f"https://api.deezer.com/track/{r['id']}",
                                           headers={"User-Agent": "Mozilla/5.0"}), timeout=15))
                b = tr.get("bpm") or 0
                if b:
                    while b < 80: b *= 2
                    while b >= 160: b /= 2
                    return {"bpm": round(b, 1), "src": "deezer"}
        except Exception:
            pass
    return {"bpm": None, "src": "yok"}


PL_CACHE = {}


def playlist_items(pid, tok):
    now = time.time()
    hit = PL_CACHE.get(pid)
    if hit and now - hit[0] < 120:
        return hit[1]
    items = sp.playlist_tracks(pid, tok)
    PL_CACHE[pid] = (now, items)
    return items


def next_from_context(st, tok, cur_id):
    """Once gercek kuyruk (her baglamda calisir), sonra playlist sirasi."""
    try:
        q = ax.queue(tok) or {}
        items = q.get("queue") or []
        if items:
            t = items[0]
            return {"id": t.get("id"), "title": t.get("name"),
                    "artist": ", ".join(a["name"] for a in t.get("artists", []))}
    except Exception:
        pass
    ctx = (st.get("context") or {}).get("uri") or ""
    if ctx.startswith("spotify:playlist:"):
        try:
            items = playlist_items(ctx.split(":")[-1], tok)
        except Exception:
            return None
        ids = [t["id"] for t in items]
        if cur_id in ids:
            i = ids.index(cur_id)
            if i + 1 < len(items):
                return items[i + 1]
    return None


# ---------- sarki verisi ----------
def load_tracks():
    p = "out/set_order.json"
    if not os.path.exists(p):
        return {}, []
    d = json.load(open(p))["tracks"]
    return {t["id"]: t for t in d}, [t["uri"] for t in d]


def current_and_next(token):
    st = ax.get_state(token) or {}
    item = st.get("item") or {}
    tid = item.get("id")
    by_id, uris = load_tracks()
    cur = dict(by_id.get(tid, {}))
    if not cur.get("bpm"):
        live = live_lookup(tid, item.get("name"), ", ".join(a["name"] for a in item.get("artists", []))) if tid else None
        if live and live.get("bpm"):
            cur["bpm"] = live["bpm"]
            cur["key_out"] = "?"
            cur["key_trusted"] = False
    nxt = next_from_context(st, token, tid)
    if nxt:
        nb = dict(by_id.get(nxt["id"], {}))
        nb.setdefault("title", nxt.get("title"))
        nb.setdefault("artist", nxt.get("artist"))
        if not nb.get("bpm"):
            live = live_lookup(nxt["id"], nxt.get("title"), nxt.get("artist"))
            if live and live.get("bpm"):
                nb["bpm"] = live["bpm"]
        nxt = nb
    return st, item, cur, nxt or {}


# ---------- gecis ----------
def predicted():
    """Siradaki gecis icin secilecek mod (ayni mantik, sadece tahmin)."""
    try:
        tok = refresh_access()
        st, item, cur, nxt = current_and_next(tok)
        if not cur or not nxt or not cur.get("bpm") or not nxt.get("bpm"):
            return None
        return pick_mode(nxt["bpm"] - cur["bpm"])
    except Exception:
        return None


def transition(mode=None):
    if mode in MODES:
        STATE["mode"] = mode
    chosen = STATE["mode"]
    dbpm = None
    if chosen == "oto":
        try:
            tok0 = refresh_access()
            st0, item0, cur0, nxt0 = current_and_next(tok0)
            if cur0 and nxt0 and cur0.get("bpm") and nxt0.get("bpm"):
                dbpm = nxt0["bpm"] - cur0["bpm"]
        except Exception:
            pass
        chosen = pick_mode(dbpm)
    m = MODES.get(chosen, MODES["fade"])
    out_d = m["out"] if m["out"] is not None else STATE["fade"]
    in_d = m["in"] if m["in"] is not None else out_d * 0.8
    gap = m["gap"]
    with LOCK:
        if STATE["busy"]:
            return False
        STATE["busy"] = True
    vol = get_volume()
    try:
        tok = refresh_access()
        if out_d > 0:
            fade(0, out_d)
        else:
            fade(0, 0)
        ax.next_track(tok)
        if gap > 0:
            time.sleep(gap)
        else:
            time.sleep(0.42)
        fade(vol, in_d if in_d > 0 else 0)
        etiket = f"{chosen} ({dbpm:+.1f} BPM)" if (dbpm is not None and STATE["mode"] == "oto") else chosen
        STATE["last"] = f"{etiket} gecisi"
        STATE["last_mode"] = chosen
        return True
    except Exception as e:
        STATE["last"] = f"hata: {e}"
        try: fade(vol, 0.3)
        except Exception: pass
        return False
    finally:
        STATE["busy"] = False


class H(BaseHTTPRequestHandler):
    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _html(self, path):
        p = os.path.join(ROOT, "djmode", path)
        body = open(p, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ("/", "/index.html"):
            return self._html("index.html")
        if u.path == "/api/state":
            tok = refresh_access()
            if not tok:
                return self._json({"needs_auth": True, "auth": STATE["auth"]})
            try:
                st, item, cur, nxt = current_and_next(tok)
            except Exception as e:
                return self._json({"error": str(e), "auth": STATE["auth"]})
            return self._json({
                "needs_auth": False, "auth": STATE["auth"],
                "playing": st.get("is_playing"), "device": (st.get("device") or {}).get("name"),
                "progress": st.get("progress_ms") or 0,
                "now": {"title": item.get("name"), "artist": ", ".join(a["name"] for a in item.get("artists", [])),
                        "bpm": cur.get("bpm"), "key": cur.get("key_out"), "dur": item.get("duration_ms") or 0},
                "next": {"title": nxt.get("title"), "artist": nxt.get("artist"),
                         "bpm": nxt.get("bpm"), "key": nxt.get("key_out")} if nxt else None,
                "auto": STATE["auto"], "fade": STATE["fade"], "busy": STATE["busy"], "last": STATE["last"],
                "mode": STATE["mode"], "modes": list(MODES.keys()),
                "predicted": (pick_mode(nxt["bpm"] - cur["bpm"])
                              if (STATE["mode"] == "oto" and cur.get("bpm") and nxt.get("bpm")) else None),
                "last_mode": STATE.get("last_mode"),
                "volume": get_volume(),
            })
        if u.path == "/api/auth":
            STATE["auth"] = "bekliyor"
            threading.Thread(target=do_auth, daemon=True).start()
            return self._json({"started": True})
        if u.path == "/api/mode":
            q = urllib.parse.parse_qs(u.query)
            if q.get("v", [""])[0] in MODES:
                STATE["mode"] = q["v"][0]
            return self._json({"mode": STATE["mode"]})
        if u.path == "/api/auto":
            STATE["auto"] = not STATE["auto"]
            return self._json({"auto": STATE["auto"]})
        if u.path == "/api/fade":
            q = urllib.parse.parse_qs(u.query)
            STATE["fade"] = max(0.3, min(4.0, float(q.get("v", ["1.5"])[0])))
            return self._json({"fade": STATE["fade"]})
        self._json({"error": "yok"}, 404)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/api/next":
            q = urllib.parse.parse_qs(u.query)
            ok = transition(q.get("mode", [None])[0])
            return self._json({"ok": ok, "last": STATE["last"], "mode": STATE["mode"]})
        if u.path == "/api/toggle":
            tok = refresh_access()
            st = ax.get_state(tok) or {}
            if st.get("is_playing"): ax.pause(tok)
            else: ax.play(tok)
            return self._json({"ok": True})
        self._json({"error": "yok"}, 404)


if __name__ == "__main__":
    print(f"DJ Mode -> http://127.0.0.1:{PORT}", flush=True)
    if not os.environ.get("DJ_NO_OPEN"):
        subprocess.run(["open", f"http://127.0.0.1:{PORT}"], check=False)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
