"""讀取 run.py 輸出的 results.json，畫出報告中的圖 1–6（fig1_*.png ~ fig6_*.png）。"""
import json, os
SLIDE = False  # 設成 True 會輸出投影片用的大字版
FS = 1.55 if SLIDE else 1.0
SUF = ""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter

for _f in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"):
    if os.path.exists(_f):
        fm.fontManager.addfont(_f)
# 挑第一個電腦上有的中文字型：Linux / Windows / macOS
_avail = {f.name for f in fm.fontManager.ttflist}
CJK_FONT = next((n for n in ("Noto Sans CJK TC", "Microsoft JhengHei", "PingFang TC", "Heiti TC") if n in _avail), "sans-serif")
plt.rcParams.update({
    "font.family": CJK_FONT,
    "font.weight": "regular",
    "font.size": 12*FS,
    "axes.edgecolor": "#9a9a96",
    "axes.labelcolor": "#191919",
    "xtick.color": "#666666",
    "ytick.color": "#666666",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": "#dededa",
    "figure.facecolor": "#ffffff",
    "axes.facecolor": "#ffffff",
    "savefig.facecolor": "#ffffff",
    "grid.linewidth": 0.8,
    "axes.titleweight": "bold",
    "axes.titlesize": 14*FS,
    "axes.titlelocation": "left",
    "savefig.dpi": 160 if SLIDE else 200,
    "savefig.bbox": "tight",
    "lines.linewidth": 3 if SLIDE else 2,
    "axes.unicode_minus": False,
})
TXT, TXT2 = "#111111", "#444444"
C = {"uni": "#2e2e2e", "curve": "#c92a2a", "bal": "#a3a39e"}
NAME = {"uni": "Uniswap v2", "curve": "Curve (A=100)", "bal": "Balancer 80/20"}
USDC_C, USDT_C = "#2e2e2e", "#c9c9c4"

R = json.load(open("results.json"))
sizes = np.array(R["sweep_sizes"])

def money(v, _=None):
    if v >= 1e6: return f"${v/1e6:g}M"
    if v >= 1e3: return f"${v/1e3:g}k"
    return f"${v:g}"

# ---------- Fig 1 : average execution price ----------
fig, ax = plt.subplots(figsize=((11.5 if SLIDE else 8), (6.21 if SLIDE else 4.6)))
for k in ("curve", "uni", "bal"):
    avg = np.array(R["slip"][k]["avg"])
    ax.plot(sizes, avg, color=C[k], lw=(3 if SLIDE else 2))
    for s in (1e4, 1e6):
        a = R["table_trades"][k][str(int(s))]["avg"]
        ax.plot(s, a, "o", ms=(11 if SLIDE else 8), color=C[k], mec="#ffffff", mew=2, zorder=5)
    ax.text(sizes[-1] * 1.08, avg[-1], NAME[k], color=TXT, va="center", fontsize=11*FS)
for s, lab in ((1e4, "小額 $10k"), (1e6, "大額 $1M")):
    ax.axvline(s, color="#bdbdbd", lw=1, ls="--", zorder=0)
    ax.text(s * 1.08, 0.22, lab, color=TXT2, fontsize=10*FS)
ax.set_xscale("log")
ax.xaxis.set_major_formatter(FuncFormatter(money))
ax.set_xlim(1e3, 5e6 * 4.2)
ax.set_ylim(0.2, 1.03)
ax.set_xlabel("賣出 USDC 數量（交易規模）")
ax.set_ylabel("平均成交價（USDT / USDC）")
fig.savefig("fig1_avg_price" + SUF + ".png"); plt.close(fig)

# ---------- Fig 2 : slippage (log-log) ----------
fig, ax = plt.subplots(figsize=((11.5 if SLIDE else 8), (6.21 if SLIDE else 4.6)))
for k in ("curve", "uni", "bal"):
    slip = 1 - np.array(R["slip"][k]["avg"])
    ax.plot(sizes, slip * 100, color=C[k], lw=(3 if SLIDE else 2))
    for s in (1e4, 1e6):
        v = R["table_trades"][k][str(int(s))]["slip"] * 100
        ax.plot(s, v, "o", ms=(11 if SLIDE else 8), color=C[k], mec="#ffffff", mew=2, zorder=5)
        off = {"bal": (-10, 6), "uni": (10, -14), "curve": (10, -14) if s > 1e5 else (-10, -16)}[k]
        ax.annotate(f"{v:.2f}%", (s, v), textcoords="offset points",
                    xytext=off, ha="right" if off[0] < 0 else "left", fontsize=9.5*FS, color=TXT)
    endy = slip[-1] * 100 * {"bal": 1.12, "uni": 0.88, "curve": 1.0}[k]
    ax.text(sizes[-1] * 1.08, endy, NAME[k], color=TXT, va="center", fontsize=11*FS)
for s in (1e4, 1e6):
    ax.axvline(s, color="#bdbdbd", lw=1, ls="--", zorder=0)
ax.axhline(0.05, color="#9c9c9c", lw=1, ls=":")
ax.text(1.1e3, 0.056, "手續費下限 0.05%", color=TXT2, fontsize=9.5*FS)
ax.set_xscale("log"); ax.set_yscale("log")
ax.xaxis.set_major_formatter(FuncFormatter(money))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))
ax.set_xlim(1e3, 5e6 * 4.2)
ax.set_ylim(0.03, 100)
ax.set_xlabel("賣出 USDC 數量（交易規模）")
ax.set_ylabel("滑點 = 1 − 平均成交價（含手續費）")
fig.savefig("fig2_slippage" + SUF + ".png"); plt.close(fig)

# ---------- Fig 3 : pool composition before / after depeg ----------
fig, ax = plt.subplots(figsize=((11.5 if SLIDE else 8), (5.67 if SLIDE else 4.2)))
rows = []
for k in ("uni", "curve", "bal"):
    d = R["depeg"][k]
    rows.append((f"{NAME[k]}\n脫鉤前", d["x0"], d["y0"]))
    rows.append((f"{NAME[k]}\n套利後", d["x1"], d["y1"]))
rows = rows[::-1]
ypos = []
y = 0
for i, (lab, x, yy) in enumerate(rows):
    ypos.append(y)
    y += 1 if i % 2 == 0 else 1.45
for (lab, x, yy), yp in zip(rows, ypos):
    tot = x + yy
    a, b = x / tot * 100, yy / tot * 100
    ax.barh(yp, a, color=USDC_C, height=0.72, edgecolor="#ffffff", linewidth=2)
    ax.barh(yp, b, left=a, color=USDT_C, height=0.72, edgecolor="#ffffff", linewidth=2)
    ax.text(a / 2, yp, f"USDC {a:.1f}%", ha="center", va="center", color="white", fontsize=10*FS, fontweight="bold")
    if b > 9:
        ax.text(a + b / 2, yp, f"USDT {b:.1f}%", ha="center", va="center", color=TXT, fontsize=10*FS)
    else:
        ax.text(101, yp, f"USDT {b:.1f}%", ha="left", va="center", color=TXT, fontsize=10*FS)
ax.set_yticks(ypos)
ax.set_yticklabels([r[0] for r in rows], fontsize=10*FS)
ax.set_xlim(0, 112)
ax.set_xticks([0, 25, 50, 75, 100])
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))
ax.grid(False)
ax.set_xlabel("池內代幣數量占比")
fig.savefig("fig3_composition" + SUF + ".png"); plt.close(fig)

# ---------- Fig 4 : LP vs HODL ----------
fig, ax = plt.subplots(figsize=((11.5 if SLIDE else 8), (5.67 if SLIDE else 4.2)))
ks = ["uni", "curve", "bal"]
diffs = [R["depeg"][k]["diff"] for k in ks]
rels = [R["depeg"][k]["rel"] for k in ks]
xs = np.arange(3)
ax.set_axisbelow(True)
ax.bar(xs, diffs, color=[C[k] for k in ks], width=0.55, edgecolor="white", linewidth=2)
for x, d, r in zip(xs, diffs, rels):
    ax.text(x, d - 9000, f"−${-d:,.0f}\n({r*100:.2f}%)", ha="center", va="top", fontsize=11*FS, color=TXT)
ax.axhline(0, color="#9c9c9c", lw=1)
ax.set_xticks(xs)
ax.set_xticklabels([NAME[k] for k in ks])
ax.set_ylim(-470000, 20000)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"−${-v/1e3:,.0f}k" if v < 0 else "$0"))
ax.grid(axis="x", visible=False)
ax.set_ylabel("LP 部位 − 持有原資產（USD）")
fig.savefig("fig4_lp_vs_hodl" + SUF + ".png"); plt.close(fig)

# ---------- Fig 5 : depeg severity sweep ----------
prices = np.array(R["sweep_prices"])
fig, ax = plt.subplots(figsize=((11.5 if SLIDE else 8), (6.48 if SLIDE else 4.8)))
series = [
    ("curve1000", C["curve"], (0, (2, 2)), "Curve A=1000"),
    ("curve100", C["curve"], "-", "Curve A=100"),
    ("curve10", C["curve"], (0, (6, 2)), "Curve A=10"),
    ("uni", C["uni"], "-", "Uniswap v2"),
    ("bal", C["bal"], "-", "Balancer 80/20"),
]
for key, col, ls, lab in series:
    v = np.array(R["sweep_rel"][key]) * 100
    ax.plot(prices, v, color=col, lw=(3 if SLIDE else 2), ls=ls)
    dy = {"uni": -0.75, "bal": 0.55}.get(key, 0)
    ax.text(0.693, v[-1] + dy, lab, ha="left", va="center", fontsize=10.5*FS, color=TXT)
ax.axvline(0.90, color="#bdbdbd", lw=1, ls="--", zorder=0)
ax.text(0.898, -17.3, "主情境 $0.90", fontsize=9.5*FS, color=TXT2, ha="right")
ax.set_xlim(1.0, 0.62)
ax.set_ylim(-18, 0.8)
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:.2f}"))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))
ax.set_xlabel("USDC 外部市場價格（USDT 維持 $1）")
ax.set_ylabel("LP 價值 / HODL 價值 − 1")
fig.savefig("fig5_depeg_sweep" + SUF + ".png"); plt.close(fig)

# ---------- Fig 6 : A trade-off frontier ----------
fig, ax = plt.subplots(figsize=((11.5 if SLIDE else 8), (6.48 if SLIDE else 4.8)))
rows = R["A_tradeoff"]
sx = np.array([r["slip_1m"] for r in rows]) * 100
sy = np.array([r["rel_0.9"] for r in rows]) * 100
ax.plot(sx, sy, color=C["curve"], lw=(3 if SLIDE else 2))
ax.plot(sx, sy, "o", ms=(11 if SLIDE else 8), color=C["curve"], mec="#ffffff", mew=2)
for r, x, y in zip(rows, sx, sy):
    off = {3000: (8, -6), 1000: (8, 4)}.get(r["A"], (8, 4))
    ax.annotate(f"A={r['A']}", (x, y), textcoords="offset points", xytext=off,
                ha="right" if off[0] < 0 else "left", va="center", fontsize=9.5*FS, color=TXT)
for r in R["A_ref"]:
    k = r["pool"]
    x, y = r["slip_1m"] * 100, r["rel_0.9"] * 100
    ax.plot(x, y, "o", ms=(12 if SLIDE else 9), color=C[k], mec="#ffffff", mew=2)
    off = {"uni": (0, -16), "bal": (0, 12)}[k]
    ax.annotate(NAME[k], (x, y), textcoords="offset points", xytext=off, ha="center", va="center", fontsize=10*FS, color=TXT)
ax.set_xscale("log")
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}%"))
ax.set_xlim(0.03, 80)
ax.set_ylim(-5.8, 0.4)
ax.set_xlabel("$1M 交易的滑點（越左越好，對數軸）")
ax.set_ylabel("USDC=$0.90 時 LP 相對 HODL（越上越好）")
fig.savefig("fig6_A_tradeoff" + SUF + ".png"); plt.close(fig)
print("ok")

