"""Spotify playback yardimcilari (dj mode icin)."""
import json, urllib.request, urllib.error

API = "https://api.spotify.com/v1"
DJ_SCOPES = ("user-read-playback-state user-modify-playback-state user-read-currently-playing "
             "playlist-read-private playlist-modify-private playlist-modify-public user-read-private")


def _call(method, path, token, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(API + path, data=body, method=method,
                               headers={"Authorization": f"Bearer {token}",
                                        "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            raw = resp.read()
            if not raw:
                return {}
            try:
                return json.loads(raw)
            except ValueError:
                return {"_text": raw.decode("utf-8", "ignore")}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {path}: {e.read().decode('utf-8','ignore')[:200]}") from None


def get_state(token):
    return _call("GET", "/me/player", token)


def next_track(token):
    return _call("POST", "/me/player/next", token)


def play(token, uri=None, position_ms=None):
    payload = {}
    if uri:
        payload["uris"] = [uri]
    if position_ms is not None:
        payload["position_ms"] = position_ms
    return _call("PUT", "/me/player/play", token, payload or None)


def pause(token):
    return _call("PUT", "/me/player/pause", token)


def seek(token, position_ms):
    return _call("PUT", f"/me/player/seek?position_ms={int(position_ms)}", token)


def queue(token):
    return _call("GET", "/me/player/queue", token)


def devices(token):
    return _call("GET", "/me/player/devices", token)
