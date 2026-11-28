"""30s preview'dan BPM + enerji + ton (key) cikar. Saf numpy, harici binary yok."""
import json, os, sys, wave
import numpy as np

SR_TARGET = 22050
HOP = 512
NFFT = 2048

def load_wav(p):
    w = wave.open(p, 'rb'); sr = w.getframerate(); n = w.getnframes(); ch = w.getnchannels()
    raw = w.readframes(n); w.close()
    x = np.frombuffer(raw, dtype='<i2').astype(np.float32) / 32768.0
    if ch > 1: x = x.reshape(-1, ch).mean(axis=1)
    if sr != SR_TARGET:  # basit decimation yeterli (44.1k -> 22.05k)
        f = int(round(sr / SR_TARGET))
        x = x[::f] if f > 1 else x
        sr = sr / f
    return x, float(sr)

def stft_mag(x, sr):
    win = np.hanning(NFFT).astype(np.float32)
    nfr = 1 + (len(x) - NFFT) // HOP
    S = np.empty((NFFT // 2 + 1, max(nfr, 1)), dtype=np.float32)
    for i in range(max(nfr, 1)):
        seg = x[i * HOP:i * HOP + NFFT]
        if len(seg) < NFFT: seg = np.pad(seg, (0, NFFT - len(seg)))
        S[:, i] = np.abs(np.fft.rfft(seg * win))
    return S

def onset_env(S, sr):
    freqs = np.fft.rfftfreq(NFFT, 1.0 / sr)
    edges = [0, 100, 200, 400, 800, 1600, 3200, 6400, 12000, 22050]
    L = np.log1p(8.0 * S)
    B = np.zeros((len(edges) - 1, S.shape[1]), dtype=np.float32)
    for b, (lo, hi) in enumerate(zip(edges[:-1], edges[1:])):
        m = (freqs >= lo) & (freqs < hi)
        if m.any(): B[b] = L[m].mean(axis=0)
    flux = np.maximum(np.diff(B, axis=1, prepend=B[:, :1]), 0).sum(axis=0)
    env = flux - flux.mean()
    s = env.std() + 1e-9
    return env / s, flux

def estimate_bpm(x, sr):
    env, _ = onset_env(stft_mag(x, sr), sr)
    e = env - env.mean()
    n = len(e); nfft = 1 << int(np.ceil(np.log2(2 * n)))
    F = np.fft.rfft(e, nfft); ac = np.fft.irfft(F * np.conj(F), nfft)[:n]
    ac /= (ac[0] + 1e-9)
    fps = sr / HOP
    lags = np.arange(int(fps * 60 / 190), int(fps * 60 / 55) + 1)
    bpms = 60.0 * fps / lags
    vals = ac[lags]
    prior = np.exp(-0.5 * ((np.log2(bpms / 118.0)) / 0.85) ** 2)
    score = vals * prior
    k = int(np.argmax(score))
    # parabolic interpolation around the winning lag
    bpm = bpms[k]
    if 0 < k < len(vals) - 1:
        y0, y1, y2 = ac[lags[k] - 1], ac[lags[k]], ac[lags[k] + 1]
        den = (y0 - 2 * y1 + y2)
        if abs(den) > 1e-9:
            delta = 0.5 * (y0 - y2) / den
            bpm = 60.0 * fps / (lags[k] + delta)
    return float(bpm), float(vals[k])

KC_MAJOR = np.array([6.35,2.23,3.48,2.33,4.38,4.09,2.52,5.19,2.39,3.66,2.29,2.88])
KC_MINOR = np.array([6.33,2.68,3.52,5.38,2.60,3.53,2.54,4.75,3.98,2.69,3.34,3.17])
NOTES = ["C","C#","D","D#","E","F","F#","G","G#","A","A#","B"]
CAMELOT_MAJ = {"C":"8B","C#":"3B","D":"10B","D#":"5B","E":"12B","F":"7B","F#":"2B","G":"9B","G#":"4B","A":"11B","A#":"6B","B":"1B"}
CAMELOT_MIN = {"C":"5A","C#":"12A","D":"7A","D#":"2A","E":"9A","F":"4A","F#":"11A","G":"6A","G#":"1A","A":"8A","A#":"3A","B":"10A"}

def estimate_key(S, sr):
    freqs = np.fft.rfftfreq(NFFT, 1.0 / sr)
    sel = (freqs > 70) & (freqs < 2500)
    f, mag = freqs[sel], S[sel]
    midi = 69 + 12 * np.log2(np.maximum(f, 1e-6) / 440.0)
    pc = np.round(midi).astype(int) % 12
    # frame bazli normalize edilmis kroma
    chroma = np.zeros((12, S.shape[1]), dtype=np.float64)
    for p in range(12):
        m = pc == p
        if m.any(): chroma[p] = mag[m].mean(axis=0)
    chroma = np.log1p(10 * chroma)
    chroma /= (chroma.max(axis=0, keepdims=True) + 1e-9)
    # sadece enerjik cerceveler (ritim bolumleri) daha iyi sonuc verir
    energy = chroma.sum(axis=0)
    thr = np.percentile(energy, 60)
    W = chroma[:, energy >= thr].mean(axis=1)
    W = (W - W.mean()) / (W.std() + 1e-9)
    scores = []
    for root in range(12):
        for prof, mode in ((KC_MAJOR, "maj"), (KC_MINOR, "min")):
            r = np.roll(prof, root)
            r = (r - r.mean()) / r.std()
            scores.append((float(np.dot(W, r) / 12), root, mode))
    scores.sort(reverse=True)
    corr, root, mode = scores[0]
    second = next((c for c, r, m in scores[1:] if r != root), -9)
    margin = round(corr - second, 3)
    note = NOTES[root % 12]
    camelot = CAMELOT_MAJ[note] if mode == "maj" else CAMELOT_MIN[note]
    return f"{note}{'m' if mode=='min' else ''}", camelot, round(corr, 3), margin

def energy_proxy(x, sr, S, flux):
    """Kisa vadeli RMS'in ust yuzdeligi: preview'in sessiz girisinden etkilenmez."""
    fl = max(1, int(sr * 0.5))                      # 0.5 s pencere
    n = len(x) // fl
    if n < 2: st = np.array([np.sqrt(np.mean(x ** 2) + 1e-12)])
    else: st = np.array([np.sqrt(np.mean(x[i*fl:(i+1)*fl] ** 2) + 1e-12) for i in range(n)])
    db90 = 20 * np.log10(np.percentile(st, 90) + 1e-9)
    db10 = 20 * np.log10(np.percentile(st, 10) + 1e-9)
    density = float(np.mean(flux > np.percentile(flux, 75)))
    freqs = np.fft.rfftfreq(NFFT, 1.0 / sr)
    centroid = float(np.sum(freqs[:, None] * S) / (np.sum(S) + 1e-9))
    return db90, density, centroid, float(db90 - db10)

def main():
    tracks = json.load(open("cache/tracks.json"))
    out = []
    for i, t in enumerate(tracks):
        wav = f"audio/{t['id']}.wav"
        if not os.path.exists(wav):
            out.append({**t, "bpm": None, "key": None, "camelot": None, "conf": 0})
            continue
        x, sr = load_wav(wav)
        S = stft_mag(x, sr)
        _, flux = onset_env(S, sr)
        bpm, corr = estimate_bpm(x, sr)
        key, camelot, kcorr, kmargin = estimate_key(S, sr)
        db, density, centroid, dyn = energy_proxy(x, sr, S, flux)
        out.append({**t, "bpm": round(bpm, 1), "bpm_conf": round(corr, 2),
                    "key": key, "camelot": camelot, "key_conf": kcorr, "key_margin": kmargin,
                    "rms_db": round(db, 1), "onset_density": round(density, 2),
                    "centroid": round(centroid, 0), "dyn_db": round(dyn, 1)})
        if (i + 1) % 10 == 0: print(f"{i+1}/{len(tracks)}", flush=True)
    json.dump(out, open("cache/features.json", "w"), ensure_ascii=False, indent=1, default=float)
    print("bitti ->", len(out))

if __name__ == "__main__":
    main()
