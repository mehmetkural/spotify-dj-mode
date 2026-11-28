"""BPM rampasi + enerji egrisi + Camelot uyumu ile DJ seti sirala."""
import csv, json, math, random

LO, HI = 80.0, 160.0

def norm_bpm(b):
    if not b: return None
    while b < LO: b *= 2
    while b >= HI: b /= 2
    return b

def cam(c):
    if not c: return None
    try: return int(c[:-1]), c[-1]
    except: return None

def key_pen(a, b):
    ca, cb = cam(a), cam(b)
    if not ca or not cb: return 0.5

    (na, la), (nb, lb) = ca, cb
    if na == nb: return 0.0
    d = abs(na - nb); d = min(d, 12 - d)
    return {1: 0.3, 7: 0.5, 2: 0.7}.get(d, 1.0)

def load():
    feat = json.load(open("cache/features.json"))
    dz = json.load(open("cache/deezer.json"))
    seen, uniq = set(), []
    for t in feat:
        k = (t["title"].lower(), t["artist"].lower())
        if k in seen:
            t["duplicate"] = True; continue
        seen.add(k); uniq.append(t)
    for t in uniq:
        m, _ = dz.get(t["id"], (None, None))
        t["deezer_bpm"] = (m or {}).get("deezer_bpm") or 0
        t["bpm_raw"] = t["bpm"]
        t["octave_fixed"] = False
        t["bpm_source"] = "analiz"
        t["bpm"] = round(norm_bpm(t["bpm"]), 1) if t["bpm"] else None
        if t["bpm_raw"] and t["deezer_bpm"]:
            dzb = norm_bpm(t["deezer_bpm"])
            cands = [(abs(t["bpm_raw"] * r - dzb) / dzb, r) for r in
                     (0.5, 2/3, 0.75, 1.0, 4/3, 3/2, 2.0)]
            err, r = min(cands)
            if err < 0.025:
                t["bpm"] = round(dzb, 1); t["bpm_source"] = "katalog"
                t["octave_fixed"] = abs(r - 1.0) > 0.02
        t["bpm_uncertain"] = bool(t["bpm"] and t["bpm"] < 90 and t["bpm_source"] == "analiz")
    for t in uniq:
        if t.get("camelot_sb"):
            t["camelot"] = t["camelot_sb"]; t["key"] = t["key_sb"]; t["key_trusted"] = True
        else:
            t["key_trusted"] = False
        if not t["bpm"] and t.get("bpm_sb"):
            t["bpm"] = round(norm_bpm(t["bpm_sb"]), 1); t["bpm_source"] = "songbpm"
        if not t["bpm"] and t["deezer_bpm"]:
            t["bpm"] = round(norm_bpm(t["deezer_bpm"]), 1)
            t["bpm_source"] = "katalog"
            t["bpm_uncertain"] = True
    ok = [t for t in uniq if t["bpm"]]
    unknown = [t for t in uniq if not t["bpm"]]
    have = [t for t in ok if "rms_db" in t]      # preview'i olup analiz edilenler
    for k in ("rms_db", "onset_density", "centroid"):
        vals = [t[k] for t in have]
        mu = sum(vals) / len(vals)
        sd = (sum((v - mu) ** 2 for v in vals) / len(vals)) ** 0.5 or 1
        for t in have: t["z_" + k] = (t[k] - mu) / sd
    for t in ok:
        t["energy_z"] = (0.45 * t["z_rms_db"] + 0.35 * t["z_onset_density"]
                         + 0.20 * t["z_centroid"]) if t in have else 0.0
    zs = [t["energy_z"] for t in ok]
    lo, hi = min(zs), max(zs)
    for t in ok: t["energy"] = round((t["energy_z"] - lo) / (hi - lo), 3)
    return feat, uniq, ok, unknown

def conf_key(t):
    return bool(t.get("key_trusted"))

def edge_cost(a, b):
    db = abs(b["bpm"] - a["bpm"])
    de = abs(b["energy"] - a["energy"])
    kp = key_pen(a["camelot"], b["camelot"]) if (conf_key(a) and conf_key(b)) else 0.35
    return (2.0 * max(0.0, db - 4.0) ** 2
            + 1.0 * max(0.0, de - 0.35)
            + 1.6 * kp)

def total_cost(seq):
    return sum(edge_cost(seq[i], seq[i + 1]) for i in range(len(seq) - 1))

def build(ok):
    """Monoton BPM rampası, sonra key/enerji icin yerel iyilestirme."""
    seq = sorted(ok, key=lambda t: (t["bpm"], t["energy"]))
    # acilis: en yavas 6 parca icinden en dusuk enerjili olan basa
    head = seq[:6]
    opener = min(head, key=lambda t: t["energy"])
    head.remove(opener); seq = [opener] + sorted(head, key=lambda t: t["bpm"]) + seq[6:]
    n = len(seq)
    cur = total_cost(seq)
    for _ in range(6):
        improved = False
        for i in range(n):
            for j in range(i + 1, min(i + 5, n)):
                if abs(seq[i]["bpm"] - seq[j]["bpm"]) > 2.0:
                    continue
                seq[i], seq[j] = seq[j], seq[i]
                c = total_cost(seq)
                if c < cur - 1e-9:
                    cur = c; improved = True
                else:
                    seq[i], seq[j] = seq[j], seq[i]
        if not improved:
            break
    return seq, cur

def phase(i, n):
    p = i / max(n - 1, 1)
    if p < 0.15: return "isinma"
    if p < 0.70: return "yukselis"
    return "zirve"

def main():
    feat, uniq, ok, unknown = load()
    order, cost = build(ok)
    for u in sorted(unknown, key=lambda t: -t.get("energy", 0.0)):
        u.setdefault("energy", 0.0)
        u.setdefault("camelot", None)
        u.setdefault("key", None)
        u.setdefault("bpm_raw", None)
        u["bpm"] = None
        order.append(u)
    n = len(order)
    for i, t in enumerate(order):
        t["key_out"] = t["camelot"] if t.get("key_trusted") else "?"
        t["pos"] = i + 1
        t["phase"] = phase(i, n) if t["bpm"] else "bilinmiyor"
        if i == 0:
            t["dbpm"] = 0.0; t["note"] = "ACILIS"
        else:
            p = order[i - 1]
            if not t["bpm"] or not p["bpm"]:
                t["dbpm"] = 0.0; t["note"] = "BPM yok - elle yerlestir"
                t["phase"] = "bilinmiyor"
                continue
            t["dbpm"] = round(t["bpm"] - p["bpm"], 1)
            kp = key_pen(p["camelot"], t["camelot"])
            low = not (conf_key(p) and conf_key(t))
            if low: ktxt = "key ~"
            else: ktxt = ("ayni key" if kp == 0 else "komsu key" if kp <= 0.3
                          else "relatif" if kp <= 0.5 else "uzak key")
            de = t["energy"] - p["energy"]
            t["note"] = f"{ktxt} / enerji {'+' if de > 0.05 else '-' if de < -0.05 else '='}"
    json.dump({"order": [t["id"] for t in order], "tracks": order, "cost": round(cost, 1),
               "dropped_dupes": [t["title"] for t in uniq if t.get("duplicate")],
               "skipped": [t["title"] for t in feat if not t.get("bpm")]},
              open("out/set_order.json", "w"), ensure_ascii=False, indent=1, default=float)
    with open("out/set_order.csv", "w", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["#", "track_id", "title", "artist", "bpm", "bpm_ham", "key", "camelot",
                    "enerji", "dbpm", "faz", "gecis", "sure_ms"])
        for t in order:
            w.writerow([t["pos"], t["id"], t["title"], t["artist"],
                        f'{t["bpm"]:.1f}' if t["bpm"] else "?",
                        f'{t["bpm_raw"]:.1f}' if t["bpm_raw"] else "?", t["key"], t["key_out"], t["energy"],
                        f'{t["dbpm"]:+.1f}', t["phase"], t["note"], t["duration_ms"]])
    bpms=[t["bpm"] for t in order if t["bpm"]]
    print(f"{n} parca ({len(unknown)} bpm'siz) | maliyet {cost:.1f} | bpm {bpms[0]:.1f} -> {max(bpms):.1f} -> {bpms[-1]:.1f}")
    for t in order:
        bs = f'{t["bpm"]:6.1f}' if t["bpm"] else "     ?"
        print(f'{t["pos"]:3d} {bs} {t["camelot"] or "?":>4} e={t["energy"]:.2f} {t["phase"]:8s} {t["note"][:26]:26s} {t["title"][:34]}')

if __name__ == "__main__":
    main()
