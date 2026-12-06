#!/usr/bin/env python3
"""临时: 对已有预测逐注结算真·奖级(命中数 -> 奖级名/固定奖金)。"""
import csv, os, sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)

PRIZES = {
    "dlt": {(5,2):("一等奖",None),(5,1):("二等奖",None),(5,0):("三等奖",5000),(4,2):("三等奖",5000),
            (4,1):("四等奖",300),(4,0):("五等奖",150),(3,2):("五等奖",150),(3,1):("六等奖",15),
            (2,2):("六等奖",15),(3,0):("七等奖",5),(1,2):("七等奖",5),(2,1):("七等奖",5),(0,2):("七等奖",5)},
    "ssq": {(6,1):("一等奖",None),(6,0):("二等奖",None),(5,1):("三等奖",3000),(5,0):("四等奖",200),
            (4,1):("四等奖",200),(4,0):("五等奖",10),(3,1):("五等奖",10),(2,1):("六等奖",5),
            (1,1):("六等奖",5),(0,1):("六等奖",5),(3,0):("福运奖",5)},
    "kl8": {(10,):("一等奖",None),(9,):("二等奖",8000),(8,):("三等奖",800),(7,):("四等奖",80),
            (6,):("五等奖",5),(5,):("六等奖",3),(0,):("七等奖",2)},
}
MAIN_COLS = {"dlt": ["front_1","front_2","front_3","front_4","front_5"],
             "ssq": ["red_1","red_2","red_3","red_4","red_5","red_6"],
             "kl8": [f"n{i:02d}" for i in range(1,21)]}
SUB_COLS = {"dlt": ["back_1","back_2"], "ssq": ["blue"], "kl8": []}
COST = {"dlt": 2, "ssq": 2, "kl8": 2}   # 单式每注 2 元(大乐透追加另算)


def load_draws(t):
    with open(f"data/processed/{t}_draws.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for r in rows:
        main = {int(r[c]) for c in MAIN_COLS[t]}
        sub = {int(r[c]) for c in SUB_COLS[t]} if SUB_COLS[t] else set()
        out[r["period_id"]] = (main, sub)
    return out


def resolve(hit, prizes):
    return prizes.get(hit, ("未中奖", 0))


def _p_main(k, pick, total, pop):
    from math import comb
    return comb(pick, k) * comb(pop - pick, total - k) / comb(pop, total)


def theoretical(t):
    """单注理论中奖概率(不含双色球福运奖条件项)。"""
    if t == "dlt":
        pm = [_p_main(k, 5, 5, 35) for k in range(6)]
        ps = [_p_main(j, 2, 2, 12) for j in range(3)]
    elif t == "ssq":
        pm = [_p_main(k, 6, 6, 33) for k in range(7)]
        ps = [15 / 16, 1 / 16]
    else:
        from math import comb
        pm = [comb(20, k) * comb(60, 10 - k) / comb(80, 10) for k in range(11)]
        ps = None
    total = 0.0
    for hit, (name, _amt) in PRIZES[t].items():
        m = hit[0]
        s = hit[1] if len(hit) > 1 else None
        p = pm[m] if s is None else pm[m] * ps[s]
        total += p
    return total


GRAND = {"bets": 0, "win": 0, "cost": 0, "prize": 0, "exp": 0.0, "tiers": Counter()}

for t in ("dlt", "ssq", "kl8"):
    draws = load_draws(t)
    with open(f"data/predictions/{t}_predictions.csv", encoding="utf-8") as f:
        preds = list(csv.DictReader(f))
    print(f"\n{'='*66}\n  {t.upper()} 逐注结算\n{'='*66}")
    tier_count = Counter()
    total_bets = 0
    total_win = 0
    total_cost = 0
    total_prize = 0
    for p in preds:
        pid = p["period_id"]
        if pid not in draws:
            print(f"  {pid}: 尚无开奖, 跳过")
            continue
        dmain, dsub = draws[pid]
        lines = []
        for i in (1, 2, 3):
            if t == "kl8":
                mtxt, stxt = p.get(f"s{i}"), None
            elif t == "dlt":
                mtxt, stxt = p.get(f"s{i}_front"), p.get(f"s{i}_back")
            else:
                mtxt, stxt = p.get(f"s{i}_red"), p.get(f"s{i}_blue")
            if not mtxt:
                continue
            mh = len({int(x) for x in mtxt.split()} & dmain)
            sh = len({int(x) for x in (stxt or "").split()} & dsub) if SUB_COLS[t] else 0
            hit = (mh, sh) if SUB_COLS[t] else (mh,)
            name, amt = resolve(hit, PRIZES[t])
            total_bets += 1
            total_cost += COST[t]
            if name != "未中奖":
                total_win += 1
                total_prize += amt or 0
            tier_count[name] += 1
            if name == "未中奖":
                payout = "未中奖"
            elif amt is None:
                payout = f"{name} (浮动奖)"
            else:
                payout = f"{name} ¥{amt}"
            lines.append(f"    注{i}: 主{mh}" + (f"+副{sh}" if SUB_COLS[t] else "") + f" -> {payout}")
        # 复式池
        if t == "kl8":
            cmtxt, csmtxt = p.get("compound"), None
        elif t == "dlt":
            cmtxt, csmtxt = p.get("compound_front"), p.get("compound_back")
        else:
            cmtxt, csmtxt = p.get("compound_red"), p.get("compound_blue")
        cmnums = {int(x) for x in (cmtxt or "").split()}
        if t == "kl8" and len(cmnums) == 10 and not lines:
            # 选十 10 码 = 一注单式, 直接结算奖级
            mh = len(cmnums & dmain)
            name, amt = resolve((mh,), PRIZES[t])
            total_bets += 1
            total_cost += COST[t]
            if name != "未中奖":
                total_win += 1
                total_prize += amt or 0
            tier_count[name] += 1
            payout = "未中奖" if name == "未中奖" else (f"{name} (浮动奖)" if amt is None else f"{name} ¥{amt}")
            lines.append(f"    选十10码: 中{mh} -> {payout}")
        elif cmnums:
            pool = f"    复式池: {len(cmnums & dmain)}/{len(MAIN_COLS[t])} 主区覆盖"
            if csmtxt and SUB_COLS[t]:
                pool += f", {len({int(x) for x in csmtxt.split()} & dsub)}/{len(SUB_COLS[t])} 副区"
            lines.append(pool)
        print(f"  {pid}  开奖 {' '.join(map(str, sorted(dmain)))}"
              + (f" + {' '.join(map(str, sorted(dsub)))}" if SUB_COLS[t] else ""))
        for l in lines:
            print(l)
    print(f"  ---- 汇总 ----")
    th = theoretical(t)
    if total_bets:
        print(f"  单注合计 {total_bets} 注, 中奖 {total_win} 注 = {total_win/total_bets*100:.1f}%"
              f"  (理论中奖率 {th*100:.2f}%, 期望 {total_bets*th:.2f} 注)")
        if t == "ssq":
            print(f"  注: 理论值含条件性「福运奖」(3+0, 奖池≥15亿执行期); 不含则为 6.71%")
    for name, c in tier_count.most_common():
        print(f"    {name}: {c} 注")
    print(f"  投入 ¥{total_cost}, 固定奖回收 ¥{total_prize}"
          f" (浮动奖未计), 净 {'+' if total_prize>=total_cost else ''}¥{total_prize-total_cost}")
    GRAND["bets"] += total_bets
    GRAND["win"] += total_win
    GRAND["cost"] += total_cost
    GRAND["prize"] += total_prize
    GRAND["exp"] += total_bets * th
    GRAND["tiers"].update(tier_count)

print(f"\n{'='*66}\n  全彩种合计\n{'='*66}")
print(f"  结算 {GRAND['bets']} 注, 中奖 {GRAND['win']} 注"
      + (f" = {GRAND['win']/GRAND['bets']*100:.1f}%" if GRAND["bets"] else ""))
print(f"  理论期望中奖 {GRAND['exp']:.2f} 注; 实际 {GRAND['win']} 注")
print(f"  投入 ¥{GRAND['cost']}, 固定奖回收 ¥{GRAND['prize']}, 净 ¥{GRAND['prize']-GRAND['cost']}")