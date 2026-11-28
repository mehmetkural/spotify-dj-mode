"""Spotify Web API: okuma (client credentials) + yazma (authorization code)."""
import base64, hashlib, json, os, queue, secrets, threading, time, urllib.parse, urllib.request
import http.server

TOKEN_URL = "https://accounts.spotify.com/api/token"
API = "https://api.spotify.com/v1"
SCOPES = "playlist-modify-public playlist-modify-private user-read-private"


def load_env(path=".env"):
    env = {}
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("SPOTIFY_CLIENT_ID", "SPOTIFY_CLIENT_SECRET", "SPOTIFY_REDIRECT_URI"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


def _req(url, data=None, headers=None, method=None):
    hdr = dict(headers or {})
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        hdr["Content-Type"] = "application/x-www-form-urlencoded"
    r = urllib.request.Request(url, data=body, headers=hdr, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:400]
        raise RuntimeError(f"HTTP {e.code} {url} -> {detail}") from None


def client_token(env):
    cid, sec = env["SPOTIFY_CLIENT_ID"], env["SPOTIFY_CLIENT_SECRET"]
    basic = base64.b64encode(f"{cid}:{sec}".encode()).decode()
    d = _req(TOKEN_URL, {"grant_type": "client_credentials"},
             {"Authorization": f"Basic {basic}"})
    return d["access_token"]


def api_get(path, token):
    return _req(API + path, headers={"Authorization": f"Bearer {token}"})


def playlist_tracks(pid, token):
    """Tum parcalari sayfalayarak cek. Yeni API 'item', eskisi 'track' anahtari kullanir."""
    out, offset, ep = [], 0, "items"
    while True:
        try:
            d = api_get(f"/playlists/{pid}/{ep}?limit=100&offset={offset}", token)
        except RuntimeError as e:
            if ep == "items" and ("HTTP 404" in str(e) or "HTTP 400" in str(e)):
                ep = "tracks"
                continue
            raise
        items = d.get("items", [])
        for it in items:
            t = it.get("item") or it.get("track") or {}
            if not t.get("id") or t.get("is_local"):
                continue
            out.append({"id": t["id"], "uri": t["uri"] or f"spotify:track:{t['id']}",
                        "title": t.get("name", ""),
                        "artist": ", ".join(a["name"] for a in t.get("artists", [])),
                        "duration_ms": t.get("duration_ms", 0)})
        if not d.get("next") or not items:
            break
        offset += len(items)
        time.sleep(0.08)
    return out


def refresh_user_token(env):
    """Kayitli refresh token ile yeni access token (kullanici etkilesimi yok)."""
    rt = (json.load(open("cache/oauth.json")).get("refresh_token")
          if os.path.exists("cache/oauth.json") else None)
    if not rt:
        return None
    data = {"grant_type": "refresh_token", "refresh_token": rt,
            "client_id": env["SPOTIFY_CLIENT_ID"]}
    headers = {}
    if env.get("SPOTIFY_CLIENT_SECRET"):
        basic = base64.b64encode(
            f"{env['SPOTIFY_CLIENT_ID']}:{env['SPOTIFY_CLIENT_SECRET']}".encode()).decode()
        headers["Authorization"] = f"Basic {basic}"
    try:
        d = _req(TOKEN_URL, data, headers)
    except Exception:
        return None
    if d.get("refresh_token"):
        json.dump({"refresh_token": d["refresh_token"]}, open("cache/oauth.json", "w"))
    return d.get("access_token")


def preview_from_embed(track_id):
    """API preview vermezse embed sayfasindan 30s mp3 linkini al."""
    import re
    url = f"https://open.spotify.com/embed/track/{track_id}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        h = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
        d = json.loads(re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', h, re.S).group(1))
        e = d["props"]["pageProps"]["state"]["data"]["entity"]
        return (e.get("audioPreview") or {}).get("url")
    except Exception:
        return None


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if "code" in q or "error" in q:
            self.server.got.put(q.get("code", [None])[0] or q.get("error", ["?"])[0])
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Tamam! Bu sekmeyi kapatabilirsin.</h2>".encode())
        else:
            self.send_response(404); self.end_headers()

    def log_message(self, *a):
        pass


def _pkce_pair():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).decode().rstrip("=")
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def authorize(env, open_browser=True, pkce=True, timeout=600):
    """Authorization code (+PKCE). Client secret olmadan da calisir."""
    cid = env["SPOTIFY_CLIENT_ID"]
    redirect = env.get("SPOTIFY_REDIRECT_URI", "http://127.0.0.1:8888/callback")
    port = int(urllib.parse.urlparse(redirect).port or 8888)
    state = secrets.token_urlsafe(12)
    srv = http.server.HTTPServer(("127.0.0.1", port), _Handler)
    srv.got = queue.Queue()
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    params = {"client_id": cid, "response_type": "code", "redirect_uri": redirect,
              "scope": SCOPES, "state": state, "show_dialog": "true"}
    verifier = None
    if pkce:
        verifier, challenge = _pkce_pair()
        params.update({"code_challenge_method": "S256", "code_challenge": challenge})
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode(params)
    print("\n>>> Tarayicida onayla:\n" + url + "\n", flush=True)
    if open_browser:
        import subprocess
        subprocess.run(["open", url], check=False)
    try:
        code = srv.got.get(timeout=timeout)
    finally:
        srv.shutdown()
    if code in (None, "?", "access_denied", "error"):
        raise RuntimeError(f"yetkilendirme basarisiz: {code}")

    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect}
    headers = {}
    if pkce:
        data.update({"client_id": cid, "code_verifier": verifier})
    else:
        basic = base64.b64encode(f"{cid}:{env['SPOTIFY_CLIENT_SECRET']}".encode()).decode()
        headers["Authorization"] = f"Basic {basic}"
    d = _req(TOKEN_URL, data, headers)
    os.makedirs("cache", exist_ok=True)
    json.dump({"refresh_token": d.get("refresh_token")}, open("cache/oauth.json", "w"))
    return d["access_token"]


def _post_json(url, token, payload):
    r = urllib.request.Request(url, data=json.dumps(payload).encode(),
                               headers={"Authorization": f"Bearer {token}",
                                        "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {url} -> {e.read().decode('utf-8','ignore')[:300]}") from None


def create_playlist(token, name, description, public=False):
    me = api_get("/me", token)
    payload = {"name": name, "description": description, "public": public}
    try:
        return _post_json(f"{API}/me/playlists", token, payload)
    except RuntimeError as e:
        if "HTTP 404" not in str(e) and "HTTP 403" not in str(e):
            raise
        return _post_json(f"{API}/users/{me['id']}/playlists", token, payload)


def add_tracks(token, playlist_id, uris):
    for i in range(0, len(uris), 100):
        chunk = uris[i:i + 100]
        try:
            _post_json(f"{API}/playlists/{playlist_id}/items", token, {"uris": chunk})
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            _post_json(f"{API}/playlists/{playlist_id}/tracks", token, {"uris": chunk})
        time.sleep(0.15)
    return len(uris)
