"""Uctan uca: playlist cek -> preview indir -> analiz -> sirala -> (opsiyonel) Spotify'a yaz."""
import argparse, json, os, subprocess, sys
sys.path.insert(0, "scripts")
import spotify_api as sp

PYBIN = sys.executable
PLA = "3neB2GwHcEvT3OsNHL4MhZ"


def sh(*args):
    print("\n$", " ".join(args), flush=True)
    subprocess.run(list(args), check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--playlist", default=PLA)
    ap.add_argument("--write", action="store_true", help="Spotify'da yeni playlist olustur")
    ap.add_argument("--name", default="Turkolar 2026 — BPM Sort")
    ap.add_argument("--public", action="store_true")
    a = ap.parse_args()

    env = sp.load_env()
    missing = [k for k in ("SPOTIFY_CLIENT_ID",) if not env.get(k)]
    if missing:
        sys.exit(f"Eksik kimlik bilgisi: {', '.join(missing)}\n"
                 "turkolar-bpm/.env icine su satirlari ekle:\n"
                 "SPOTIFY_CLIENT_ID=...\nSPOTIFY_CLIENT_SECRET=...\n"
                 "SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback")

    utok = sp.refresh_user_token(env)
    if utok:
        tok = utok
        print("0/6  Kayitli oturum kullaniliyor (yeniden onay gerekmez)")
    elif env.get("SPOTIFY_CLIENT_SECRET"):
        tok = sp.client_token(env)
    else:
        print("0/6  Spotify yetkilendirmesi (PKCE)...", flush=True)
        tok = utok = sp.authorize(env)
    print("1/6  Spotify'dan calma listesi cekiliyor...")
    tracks = sp.playlist_tracks(a.playlist, tok)
    if not tracks:
        sys.exit("HATA: calma listesi bos dondu, cache korunuyor.")
    print(f"     {len(tracks)} parca")
    json.dump(tracks, open("cache/tracks.json", "w"), ensure_ascii=False, indent=1)

    print("2/6  Preview'lar indiriliyor...")
    sh(PYBIN, "scripts/fetch_previews.py")
    print("3/6  BPM / enerji / ton analizi...")
    sh(PYBIN, "scripts/analyze.py")
    print("4/6  Deezer katalogu ile oktav dogrulamasi...")
    sh(PYBIN, "scripts/deezer_match.py")
    print("5/6  Set sirasi kuruluyor...")
    sh(PYBIN, "scripts/sort_set.py")
    print("6/6  Rapor uretiliyor...")
    sh(PYBIN, "scripts/make_report.py")

    order = json.load(open("out/set_order.json"))
    uris = [t["uri"] for t in order["tracks"]]
    print(f"\nHazir: {len(uris)} parca, {order['tracks'][0]['bpm']:.0f} -> "
          f"{max(t['bpm'] for t in order['tracks']):.0f} BPM")

    if a.write:
        if utok is None:
            print("\nSpotify yetkilendirmesi (tarayicida onayla)...")
            utok = sp.authorize(env, pkce=False)
        pl = sp.create_playlist(utok, a.name,
                                "BPM'e gore sirali DJ seti — otomatik olusturuldu", a.public)
        n = sp.add_tracks(utok, pl["id"], uris)
        print(f"\nPlaylist hazir: {pl['external_urls']['spotify']}  ({n} parca)")


if __name__ == "__main__":
    main()
