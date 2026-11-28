"""Set plani icin PNG grafik + HTML tablo uret."""
import json
from PIL import Image, ImageDraw, ImageFont

D = json.load(open("out/set_order.json"))
T = D["tracks"]
N = len(T)

def font(sz, bold=False):
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/System/Library/Fonts/Helvetica.ttc"):
        try: return ImageFont.truetype(p, sz)
        except Exception: pass
    return ImageFont.load_default()

W, H = 1600, 900
L, R, TOP, BOT = 90, 90, 110, 90
iw, ih = W - L - R, H - TOP - BOT
img = Image.new("RGB", (W, H), (16, 16, 20))
dr = ImageDraw.Draw(img, "RGBA")

bpms = [t["bpm"] for t in T if t["bpm"]]
ens = [t["energy"] for t in T]
bmin, bmax = min(bpms) - 5, max(bpms) + 5
def X(i): return L + iw * (i / max(N - 1, 1))
def Yb(v): return TOP + ih * (1 - (v - bmin) / (bmax - bmin))

def smooth(v, k=7):
    return [sum(v[max(0, i - k // 2): i + k // 2 + 1]) / len(v[max(0, i - k // 2): i + k // 2 + 1])
            for i in range(len(v))]

E_MAX_H = ih * 0.34
def Ye(v):
    return TOP + ih - v * E_MAX_H

bands = {"isinma": (0.0, 0.15, (40, 70, 120, 55)),
         "yukselis": (0.15, 0.70, (40, 110, 80, 40)),
         "zirve": (0.70, 1.0, (140, 50, 80, 45))}
for name, (a, b, col) in bands.items():
    dr.rectangle([X(int(a * (N - 1))), TOP, X(int(b * (N - 1))), TOP + ih], fill=col)

for v in range(int(bmin // 10 * 10) + 10, int(bmax) + 1, 10):
    y = Yb(v)
    dr.line([L, y, W - R, y], fill=(255, 255, 255, 16), width=1)
    dr.text((L - 12, y - 8), str(v), font=font(15), fill=(165, 165, 178), anchor="ra")

dr.text((L, TOP - 44), "BPM", font=font(17, True), fill=(74, 222, 128))
dr.text((W - R, TOP - 44), "enerji", font=font(17, True), fill=(96, 165, 250), anchor="ra")
dr.text((W // 2, 32), "TURKOLAR 2026 — BPM SIRALI SET PLANI", font=font(30, True),
        fill=(240, 240, 245), anchor="ma")
dr.text((W // 2, 72), f"{N} parça · {T[0]['bpm']:.0f} → {max(bpms):.0f} BPM · "
        f"açılış: {T[0]['title'][:26]} · zirve: {[t for t in T if t['bpm']][-1]['title'][:26]}",
        font=font(17), fill=(150, 150, 165), anchor="ma")

# enerji (alt bant)
ens_s = smooth(ens)
pts = [(X(i), Ye(e)) for i, e in enumerate(ens_s)]
dr.polygon([(X(0), TOP + ih)] + pts + [(X(N - 1), TOP + ih)], fill=(96, 165, 250, 40))
dr.line(pts, fill=(96, 165, 250, 170), width=2)
for frac in (0.0, 0.5, 1.0):
    y = Ye(frac)
    dr.line([W - R, y, W - R - 8, y], fill=(96, 165, 250, 130), width=1)
    dr.text((W - R - 14, y), f"{frac:.1f}", font=font(12), fill=(120, 150, 200), anchor="rm")

# BPM cizgisi
_seg = [(X(i), Yb(t["bpm"])) for i, t in enumerate(T) if t["bpm"]]
dr.line(_seg, fill=(74, 222, 128), width=3, joint="curve")
for i, t in enumerate(T):
    if t["bpm"]:
        dr.ellipse([X(i) - 2, Yb(t["bpm"]) - 2, X(i) + 2, Yb(t["bpm"]) + 2], fill=(180, 255, 210))
for i, t in enumerate(T):
    if t["pos"] % 10 == 0:
        dr.text((X(i), TOP + ih + 12), str(t["pos"]), font=font(13), fill=(140, 140, 155), anchor="ma")
dr.text((X(0), TOP + ih + 12), "1", font=font(13), fill=(140, 140, 155), anchor="ma")

for name, (a, b, _) in bands.items():
    x = (X(int(a * (N - 1))) + X(int(b * (N - 1)))) / 2
    dr.text((x, TOP + 14), name.upper(), font=font(15, True), fill=(215, 215, 225), anchor="ma")

dr.line([L, TOP + ih, W - R, TOP + ih], fill=(255, 255, 255, 55), width=1)
dr.text((W - R, H - 30), "mavi alan: 30s preview'dan ölçülen enerji (kaba proxy, sıralamada hafif etkili)",
        font=font(13), fill=(110, 110, 125), anchor="ra")

img.save("out/set_plan.png")
print("out/set_plan.png")

# ---------------- HTML ----------------
rows = []
for t in T:
    cls = t["phase"]
    rows.append(f"""<tr class="{cls}">
<td class="p">{t['pos']}</td>
<td class="ttl"><b>{t['title']}</b><span class="ar">{t['artist']}</span></td>
<td class="bpm">{f"{t['bpm']:.1f}" if t['bpm'] else "?"}<span class="d">{t['dbpm']:+.1f}</span></td>
<td class="key">{t.get('key_out') or '—'}</td>
<td class="en"><span class="bar" style="width:{t['energy']*100:.0f}%"></span></td>
<td class="nt">{t['note']}</td></tr>""")
html = f"""<!doctype html><meta charset="utf-8"><title>Turkolar 2026 — BPM Set Planı</title>
<style>
:root{{color-scheme:dark}}
body{{margin:0;background:#0d0d11;color:#e8e8ee;font:15px/1.45 -apple-system,Inter,system-ui,sans-serif}}
header{{padding:34px 40px 20px;border-bottom:1px solid #1e1e26}}
h1{{margin:0 0 6px;font-size:26px;letter-spacing:.2px}}
.sub{{color:#8b8b9c;font-size:14px}}
.wrap{{padding:0 40px 60px}}
table{{width:100%;border-collapse:collapse;margin-top:18px}}
th{{text-align:left;font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:#7b7b8d;
   padding:10px 8px;border-bottom:1px solid #22222c;position:sticky;top:0;background:#0d0d11}}
td{{padding:7px 8px;border-bottom:1px solid #17171f;vertical-align:middle}}
tr.isinma td.p{{border-left:3px solid #3b82f6}} tr.yukselis td.p{{border-left:3px solid #22c55e}}
tr.zirve td.p{{border-left:3px solid #f43f5e}}
td.p{{width:34px;color:#6b6b7d;font-variant-numeric:tabular-nums;padding-left:12px}}
.ttl b{{font-weight:600}} .ar{{display:block;color:#8b8b9c;font-size:12.5px}}
td.bpm{{font-variant-numeric:tabular-nums;font-weight:600;width:110px}}
.d{{display:block;font-size:11.5px;color:#6b6b7d;font-weight:400}}
td.key{{width:70px;color:#a5b4fc}}
td.en{{width:120px}} .bar{{display:block;height:6px;border-radius:3px;background:linear-gradient(90deg,#2563eb,#60a5fa)}}
td.nt{{width:250px;color:#9a9aad;font-size:12.5px}}
</style>
<header><h1>Turkolar 2026 — BPM Sıralı Set Planı</h1>
<div class="sub">{N} parça · {T[0]['bpm']:.0f} → {max(bpms):.0f} BPM ·
warm-up → yükseliş → zirve · key sütunu düşük güvenilirlikte</div></header>
<div class="wrap"><table>
<tr><th>#</th><th>Parça</th><th>BPM / Δ</th><th>Key</th><th>Enerji</th><th>Geçiş</th></tr>
{''.join(rows)}
</table></div>"""
open("out/set_plan.html", "w").write(html)
print("out/set_plan.html")
