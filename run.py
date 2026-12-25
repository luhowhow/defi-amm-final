import json, math
import numpy as np
from amm import UniV2, Curve, Balancer, arbitrage, value

TVL = 10_000_000
FEE = 0.0005          # 0.05 % on every pool
A_MAIN = 100
W = (0.8, 0.2)        # Balancer weights: USDC 80 %, USDT 20 %
P_DEPEG = 0.90        # USDC external price in the depeg scenario

def pools(fee=FEE, A=A_MAIN):
    return {
        "uni": UniV2(TVL / 2, TVL / 2, fee),
        "curve": Curve(TVL / 2, TVL / 2, fee, A),
        "bal": Balancer(TVL * W[0], TVL * W[1], fee, W[0], W[1]),
    }

R = {"params": dict(TVL=TVL, FEE=FEE, A=A_MAIN, W=W, P_DEPEG=P_DEPEG)}

# ---------- 1. slippage, selling USDC -> USDT ----------
sizes = np.logspace(3, np.log10(5e6), 60)
R["sweep_sizes"] = sizes.tolist()
R["slip"] = {}
for k, p in pools().items():
    avg = [p.out_x_for_y(s) / s for s in sizes]
    R["slip"][k] = {"avg": avg}

R["table_trades"] = {}
for k, p in pools().items():
    rows = {}
    for s in (10_000, 1_000_000):
        out = p.out_x_for_y(s)
        avg = out / s
        impact = 1 - avg / (p.spot() * (1 - p.fee))  # excl. fee
        rows[str(s)] = dict(out=out, avg=avg, slip=1 - avg, impact=impact)
    # reverse direction (sell USDT -> USDC), extension
    for s in (10_000, 1_000_000):
        out = p.out_y_for_x(s)
        rows["rev_" + str(s)] = dict(out=out, avg=out / s, slip=1 - out / s)
    R["table_trades"][k] = rows

# ---------- 2. depeg scenario ----------
R["depeg"] = {}
for k, p in pools().items():
    q, d, ain, aout, prof = arbitrage(p, P_DEPEG)
    hodl = value(p, P_DEPEG)
    lp = value(q, P_DEPEG)
    fees = ain * p.fee if k != "curve" else (aout / (1 - p.fee)) * p.fee  # in token units
    R["depeg"][k] = dict(
        x0=p.x, y0=p.y, x1=q.x, y1=q.y, arb_in=ain, arb_out=aout, arb_profit=prof,
        spot_after=q.spot(), hodl=hodl, lp=lp, diff=lp - hodl, rel=lp / hodl - 1,
        abs_change=lp / TVL - 1, usdc_share_units=q.x / (q.x + q.y),
        usdc_share_value=q.x * P_DEPEG / lp, fee_income=fees,
    )

# ---------- 3. depeg severity sweep (extension) ----------
prices = np.linspace(1.0, 0.70, 61)
R["sweep_prices"] = prices.tolist()
variants = {
    "uni": lambda: UniV2(TVL / 2, TVL / 2, FEE),
    "curve10": lambda: Curve(TVL / 2, TVL / 2, FEE, 10),
    "curve100": lambda: Curve(TVL / 2, TVL / 2, FEE, 100),
    "curve1000": lambda: Curve(TVL / 2, TVL / 2, FEE, 1000),
    "bal": lambda: Balancer(TVL * 0.8, TVL * 0.2, FEE, 0.8, 0.2),
    # the same 80/20 pool but now the 20 % side (USDT) depegs instead
    "bal_minor": lambda: Balancer(TVL * 0.8, TVL * 0.2, FEE, 0.8, 0.2),
}
R["sweep_rel"] = {}
R["sweep_usdc_share"] = {}
for name, mk in variants.items():
    rel, share = [], []
    for px in prices:
        p = mk()
        if name == "bal_minor":
            q, *_ = arbitrage(p, 1.0, px)       # USDT depegs
            hodl = p.x + p.y * px
            lp = q.x + q.y * px
            share.append(q.y / (q.x + q.y))
        else:
            q, *_ = arbitrage(p, px)
            hodl = value(p, px)
            lp = value(q, px)
            share.append(q.x / (q.x + q.y))
        rel.append(lp / hodl - 1)
    R["sweep_rel"][name] = rel
    R["sweep_usdc_share"][name] = share

# ---------- 4. Curve A trade-off (extension) ----------
As = [1, 3, 10, 30, 100, 300, 1000, 3000]
R["A_tradeoff"] = []
for A in As:
    c = Curve(TVL / 2, TVL / 2, FEE, A)
    slip1m = 1 - c.out_x_for_y(1e6) / 1e6
    row = dict(A=A, slip_1m=slip1m)
    for px in (0.98, 0.90):
        q, *_ = arbitrage(c, px)
        row[f"rel_{px}"] = value(q, px) / value(c, px) - 1
        row[f"usdt_share_{px}"] = q.y / (q.x + q.y)
    R["A_tradeoff"].append(row)
for k in ("uni", "bal"):
    p = pools()[k]
    slip1m = 1 - p.out_x_for_y(1e6) / 1e6
    row = dict(pool=k, slip_1m=slip1m)
    for px in (0.98, 0.90):
        q, *_ = arbitrage(p, px)
        row[f"rel_{px}"] = value(q, px) / value(p, px) - 1
    R.setdefault("A_ref", []).append(row)

# ---------- 5. re-peg round trip (extension) ----------
R["repeg"] = {}
for k, p in pools().items():
    q1, *_ = arbitrage(p, P_DEPEG)
    q2, d2, ain2, aout2, prof2 = arbitrage(q1, 1.0)
    R["repeg"][k] = dict(x2=q2.x, y2=q2.y, lp_final=value(q2, 1.0),
                        gain=value(q2, 1.0) - TVL, rel=value(q2, 1.0) / TVL - 1,
                        arb2_dir=d2, arb2_in=ain2, arb2_profit=prof2)

# ---------- 6. fee sensitivity (extension) ----------
R["fee_sens"] = {}
for fee in (0.0001, 0.0005, 0.003):
    row = {}
    for k, p in pools(fee=fee).items():
        small = 1 - p.out_x_for_y(1e4) / 1e4
        q, *_ = arbitrage(p, P_DEPEG)
        row[k] = dict(slip_10k=small, rel=value(q, P_DEPEG) / value(p, P_DEPEG) - 1,
                      usdc_share=q.x / (q.x + q.y))
    R["fee_sens"][str(fee)] = row

# ---------- 7. break-even volume (extension) ----------
R["breakeven"] = {k: -v["diff"] / FEE for k, v in R["depeg"].items()}

# ---------- 8. historical sanity check: high-A Curve at USDC = 0.88 ----------
R["hist"] = {}
for A in (100, 1000, 2000):
    c = Curve(TVL / 2, TVL / 2, FEE, A)
    q, *_ = arbitrage(c, 0.88)
    R["hist"][str(A)] = dict(usdt_share=q.y / (q.x + q.y))

json.dump(R, open("results.json", "w"), indent=1)

# ---------- print a summary ----------
def pct(v, d=3): return f"{v*100:.{d}f}%"
print("TRADES (sell USDC->USDT)")
for k, rows in R["table_trades"].items():
    for s in ("10000", "1000000"):
        r = rows[s]
        print(f" {k:6s} {int(s):>9,}  out {r['out']:>13,.2f}  avg {r['avg']:.6f}  slip {pct(r['slip'],4)}  impact(ex-fee) {pct(r['impact'],4)}")
    for s in ("rev_10000", "rev_1000000"):
        r = rows[s]
        print(f" {k:6s} {s:>11}  out {r['out']:>13,.2f}  avg {r['avg']:.6f}  slip {pct(r['slip'],4)}")
print("\nDEPEG USDC=0.90")
for k, v in R["depeg"].items():
    print(f" {k:6s} x {v['x0']:,.0f}->{v['x1']:,.0f}  y {v['y0']:,.0f}->{v['y1']:,.0f}  arb in {v['arb_in']:,.0f} out {v['arb_out']:,.0f} profit {v['arb_profit']:,.0f}  fee {v['fee_income']:,.0f}")
    print(f"        spot {v['spot_after']:.5f}  HODL {v['hodl']:,.0f}  LP {v['lp']:,.0f}  diff {v['diff']:,.0f} rel {pct(v['rel'])}  vs10M {pct(v['abs_change'])}  USDC units {pct(v['usdc_share_units'],1)} value {pct(v['usdc_share_value'],1)}")
print("\nA tradeoff")
for r in R["A_tradeoff"]: print(" ", {k: (round(v,5) if isinstance(v,float) else v) for k,v in r.items()})
for r in R["A_ref"]: print(" ", {k: (round(v,5) if isinstance(v,float) else v) for k,v in r.items()})
print("\nRepeg")
for k, v in R["repeg"].items(): print(" ", k, {kk: (round(vv,4) if isinstance(vv,float) else vv) for kk,vv in v.items()})
print("\nFee sens")
for f, row in R["fee_sens"].items():
    print(" fee", f, {k: {kk: round(vv*100,4) for kk,vv in v.items()} for k,v in row.items()})
print("\nBreakeven volume", {k: f"{v:,.0f}" for k, v in R["breakeven"].items()})
print("\nHist", R["hist"])
i80 = [round(p,3) for p in R["sweep_prices"]].index(0.8)
i70 = len(R["sweep_prices"]) - 1
for name in R["sweep_rel"]:
    print(f" sweep {name:10s} p=0.95 {pct(R['sweep_rel'][name][10])} p=0.90 {pct(R['sweep_rel'][name][20])} p=0.80 {pct(R['sweep_rel'][name][i80])} p=0.70 {pct(R['sweep_rel'][name][i70])}")
