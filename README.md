# Spotify DJ Mode

Spotify'ı DJ gibi çalmak için macOS menü çubuğu uygulaması — ve çalma listelerini BPM'e göre
DJ seti olarak sıralayan bir araç seti.

> **Neden "fade" ve neden gerçek crossfade yok?**
> Spotify API aynı anda tek akış çalar; iki parçayı üst üste binmek mümkün değil (DRM + tek stream).
> Bu yüzden geçişler sistem sesi yumuşakça kısılıp açılarak yapılır. Sonuç, sert kesme değil
> kulağa yumuşak gelen bir geçiş.

## Özellikler

**Menü çubuğu uygulaması**
- Şimdi çalan + sıradaki parça, BPM ve key
- 5 geçiş modu: `FADE` `SLAM` `CUT` `DIP` `SLOW`
- `OTO` modu: BPM farkına göre modu kendi seçer (≤2 → CUT, ≤6 → SLAM, >6 → FADE)
- Global kısayol `⌥→`
- AUTO: parça bitmeden otomatik geçiş

**BPM motoru**
- Tanımadığı parçayı 30 saniyelik preview'dan yerel olarak analiz eder (numpy, harici servis yok)
- Preview yoksa Deezer kataloğuna düşer
- Sonuçlar önbelleğe yazılır

**Playlist sıralayıcı** (opsiyonel)
- BPM ölçümü + Deezer/SongBPM ile oktav doğrulaması
- Enerji eğrisi ve Camelot key uyumuyla sıralama
- PNG grafik + CSV + HTML rapor

## Kurulum

Gereksinimler: macOS 13+, Python 3.10+ (`numpy`), Spotify **Premium** (oynatma kontrolü için),
Spotify Developer uygulaması.

```bash
git clone https://github.com/mehmetkural/spotify-dj-mode.git
cd spotify-dj-mode
python3 -m pip install numpy
```

1. [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) → **Create app**
   - Redirect URI: `http://127.0.0.1:8888/callback`
2. `.env` oluştur:
   ```bash
   cp .env.example .env
   # SPOTIFY_CLIENT_ID=...
   # SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
   ```
   Client secret gerekmez — kimlik doğrulama PKCE ile yapılır.
3. Sunucuyu başlat:
   ```bash
   python3 djmode/server.py     # http://127.0.0.1:8899
   ```
4. Menü çubuğu uygulaması:
   ```bash
   ./scripts/build_app.sh
   cp -R djmode/app/DJMode.app ~/Applications/
   defaults write local.djmode djRoot "$(pwd)"
   open ~/Applications/"DJ Mode.app"
   ```

`DJ-Mode.command` dosyasına çift tıklayarak da sunucuyu başlatabilirsin.

### Sunucuyu kalıcı servis yapmak (önerilir)

Sunucu terminal oturumuna bağlı kalmasın, açılışta başlasın ve çökerse geri gelsin:

```bash
mkdir -p ~/Library/LaunchAgents
cat > ~/Library/LaunchAgents/local.djmode.server.plist <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>local.djmode.server</string>
  <key>ProgramArguments</key><array>
    <string>$(which python3)</string>
    <string>djmode/server.py</string>
  </array>
  <key>WorkingDirectory</key><string>$(pwd)</string>
  <key>EnvironmentVariables</key><dict><key>DJ_NO_OPEN</key><string>1</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>3</integer>
</dict></plist>
PLIST
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/local.djmode.server.plist
```

Durdurmak için: `launchctl bootout gui/$(id -u)/local.djmode.server`

## Kullanım

Menü çubuğundaki **DJ** yazısına tıkla:

| Mod | Süre | Açıklama |
|---|---|---|
| FADE | ~1.5 sn | Yumuşak kıs → geç → aç |
| SLAM | ~0.4 sn | Hızlı kıs, tempo yakınsa |
| CUT | anında | Ses kısılmaz, direkt geçiş |
| DIP | ~3.4 sn | Fade + arada 0.9 sn sessizlik |
| SLOW | ~7 sn | Uzun erime, set başı/sonu |
| OTO | — | BPM farkına göre otomatik |

## Playlist sıralama (opsiyonel)

```bash
python3 run_full.py --write --playlist <PLAYLIST_ID> --name "Set — BPM Sort"
```

Boru hattı: parçaları çek → preview indir → BPM/enerji analizi → Deezer + SongBPM doğrulaması →
sırala → yeni Spotify playlist'i oluştur.

## Sınırlar

- Gerçek crossfade/beatmatch yok (Spotify API buna izin vermiyor)
- BPM 80–160 aralığına normalize edilir; oktav hataları Deezer kataloğuyla düzeltilir
- Key verisi yalnızca SongBPM'de bulunan parçalar için dolu
- Spotify oynatma kontrolü Premium hesap gerektirir

## Lisans

MIT
