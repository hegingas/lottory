#!/usr/bin/env python3
"""五彩种锁方案滚动回测 — 配置驱动, 锁清单读 config/funnel_params.json 的 lock_audit 段。

逐期: 硬锁过滤候选空间 → 评分项加权取 top-K 注 → 对照实开结算奖级。
对照组: 锁空间内随机 K 注 / 全空间随机 K 注。多 seed 聚合 + 配对 z 检验 + 理论期望对照。

用法: /usr/bin/python3.12 scripts/backtest_all_locks.py [--seeds 3] [--k 5] [--types ssq,dlt,kl8,pl5,qxc]
口径与 gen_funnel_stats.py 共用 (build_space/space_feats/LOCK_SPECS/SCORE_SPECS)。
"""
import argparse, csv, json, sys, os
import numpy as np
from math import comb
from itertools import product

sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)
sys.path.insert(0, os.path.join(BASE, "scripts"))
from gen_funnel_stats import LOTTERIES, LOCK_SPECS, SCORE_SPECS, build_space, space_feats, load

COST = 2
# 奖级表: (主区命中形态, 副区命中形态) → 固定奖金额(None=浮动不计)
PRIZE = {
    "ssq": {(6,1):None,(6,0):None,(5,1):3000,(5,0):200,(4,1):200,(4,0):10,(3,1):10,(2,1):5,(1,1):5,(0,1):5},
    "dlt": {(5,2):None,(5,1):None,(5,0):5000,(4,2):5000,(4,1):300,(4,0):150,(3,2):150,(3,1):15,(2,2):15,
            (3,0):5,(1,2):5,(2,1):5,(0,2):5},
    "kl8": {(k,):{10:None,9:8000,8:800,7:80,6:5,5:3,0:2}[k] for k in [10,9,8,7,6,5,0]},
    "pl5": {(5,):100000},
    "qxc": {(6,1):None,(6,0):None,(5,1):3000,(5,0):500,(4,1):500,(4,0):30,(3,1):30,(3,0):5,(2,1):5,(1,1):5,(0,1):5},
}


def theory(key):
    """理论每注任意奖级概率 + 固定奖期望。"""
    cfg = LOTTERIES[key]
    if key == "ssq":
        pr = lambda k: comb(6, k) * comb(27, 6 - k) / comb(33, 6)
        pb = lambda j: 1 / 16 if j == 1 else 15 / 16
        pa = sum(pr(k) * pb(j) for (k, j) in PRIZE["ssq"])
        exp = sum(pr(k) * pb(j) * a for (k, j), a in PRIZE["ssq"].items() if a)
    elif key == "dlt":
        pr = lambda k: comb(5, k) * comb(30, 5 - k) / comb(35, 5)
        pb = lambda j: comb(2, j) * comb(10, 2 - j) / comb(12, 2)
        pa = sum(pr(k) * pb(j) for (k, j) in PRIZE["dlt"])
        exp = sum(pr(k) * pb(j) * a for (k, j), a in PRIZE["dlt"].items() if a)
    elif key == "kl8":
        pk = lambda k: comb(10, k) * comb(70, 20 - k) / comb(80, 20)
        pa = sum(pk(k) for (k,) in PRIZE["kl8"])
        exp = sum(pk(k) * a for (k,), a in PRIZE["kl8"].items() if a)
    elif key == "pl5":
        pa, exp = 1 / 10**5, 100000 / 10**5
    else:  # qxc: 前区按位二项(每位0.1), 后区单码1/15
        pf = lambda k: comb(6, k) * 0.1**k * 0.9**(6 - k)
        pb1, pb0 = 1 / 15, 14 / 15
        pa = sum(pf(k) * (pb1 if j == 1 else pb0) for (k, j) in PRIZE["qxc"])
        exp = sum(pf(k) * (pb1 if j == 1 else pb0) * (a or 0) for (k, j), a in PRIZE["qxc"].items())
    return pa, exp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--types", default="ssq,dlt,kl8,pl5,qxc")
    args = ap.parse_args()
    cfgp = json.load(open("config/funnel_params.json", encoding="utf-8"))
    seeds = [1, 7, 42, 2026, 1217][:args.seeds]
    K = args.k

    for key in args.types.split(","):
        cfg = LOTTERIES[key]
        la = cfgp[key]["lock_audit"]
        hard_names = [h["name"] for h in la["hard_locks"]]
        score_names = [s["name"] for s in la["score_locks"]]
        arr = build_space(key)
        f = space_feats(arr, cfg)
        N = len(arr); m = cfg["m"]
        mu, sd, smu, ssd = f["mu"], f["sd"], f["smu"], f["ssd"]
        # 空间级硬锁谓词
        pred = {
            "和值2σ": (f["sum"] >= mu - 2*sd) & (f["sum"] <= mu + 2*sd),
            "和值1σ": (f["sum"] >= mu - sd) & (f["sum"] <= mu + sd),
            "跨度μ±2σ": (f["span"] >= smu - 2*ssd) & (f["span"] <= smu + 2*ssd),
            "跨度μ±1.5σ": (f["span"] >= smu - 1.5*ssd) & (f["span"] <= smu + 1.5*ssd),
            "跨度μ±5": (f["span"] >= smu - 5) & (f["span"] <= smu + 5),
            "区间单区≤4": f["zmax"] <= 4, "区间单区≤3": f["zmax"] <= 3,
            "同尾≤2组": f["tail"] <= 2, "同尾≤1组": f["tail"] <= 1, "同尾≤3组": f["tail"] <= 3,
            "质数0-4个": (f["prime"] >= 0) & (f["prime"] <= 4), "质数∈[0,4]": (f["prime"] >= 0) & (f["prime"] <= 4),
            "质数1-3个": (f["prime"] >= 1) & (f["prime"] <= 3), "质数∈[1,3]": (f["prime"] >= 1) & (f["prime"] <= 3),
            "质数∈[1,5]": (f["prime"] >= 1) & (f["prime"] <= 5), "质数∈[2,3]": (f["prime"] >= 2) & (f["prime"] <= 3),
            "质数∈[2,4]": (f["prime"] >= 2) & (f["prime"] <= 4),
            "连号≤3组": f["cons"] <= 3, "连号≤2组": f["cons"] <= 2,
            "奇偶∈[1,5]": (f["odd"] >= 1) & (f["odd"] <= 5), "奇偶∈[1,4]": (f["odd"] >= 1) & (f["odd"] <= 4),
            "奇偶∈[2,4]": (f["odd"] >= 2) & (f["odd"] <= 4), "奇偶∈[3,7]": (f["odd"] >= 3) & (f["odd"] <= 7),
            "奇偶∈[4,6]": (f["odd"] >= 4) & (f["odd"] <= 6),
            "大小∈[3,7]": (f["small"] >= 3) & (f["small"] <= 7), "大小∈[4,6]": (f["small"] >= 4) & (f["small"] <= 6),
            "去重位≥2": f["dist"] >= 2, "去重位≥3": f["dist"] >= 3, "去重位≥4": f["dist"] >= 4,
            "去重位≤4": f["dist"] <= 4, "去重位≤5": f["dist"] <= 5,
            "无相邻重复": ~f["adjrep"], "012路无全缺": f["road_min"] >= 1,
            "012路每路≥1且单路≤3": (f["road_min"] >= 1) & (f["road_max"] <= 3),
            "段覆盖≥4段": f["segnonzero"] >= 4, "段覆盖=5段": f["segnonzero"] == 5, "单段≤4": f["zmax"] <= 4,
            "AC值4-6": (f["ac"] >= 4) & (f["ac"] <= 6),
        }
        hard_mask = np.ones(N, dtype=bool)
        for nm in hard_names:
            if nm in pred: hard_mask &= pred[nm]
            elif nm == "连号∨重号≤2": pass  # period级, 下面叠加
            elif nm.startswith("后区") or nm.startswith("蓝球") or nm.startswith("与上期"): pass  # period级
        score = np.zeros(N)
        for nm in score_names:
            if nm in pred: score += pred[nm].astype(float)
            elif nm.startswith("奇偶Top3"):
                par = np.array([f"{o}:{m-o}" for o in f["odd"]])
                top3 = set(cfgp[key]["structure"].get("parity_top3", []))
                score += np.isin(par, list(top3)).astype(float) * 2
            elif nm.startswith("大小Top3"):
                siz = np.array([f"{s}:{m-s}" for s in f["small"]])
                top3 = set(cfgp[key]["structure"].get("size_top3", []))
                score += np.isin(siz, list(top3)).astype(float) * 2
        # period级硬锁叠加(逐期算)
        main_rows, sub_rows, per, _ = load(key)
        nP = len(main_rows) - 1
        actual = [main_rows[i] for i in range(1, len(main_rows))]
        actual_sub = [sub_rows[i] for i in range(1, len(sub_rows))] if sub_rows else None
        prev_main = [main_rows[i - 1] for i in range(1, len(main_rows))]

        agg = {k: [] for k in ["rA","rB","rC","mA","mB","mC","zAC","zAB"]}
        tiers = {"A":{}, "B":{}, "C":{}}
        for s in seeds:
            rng = np.random.default_rng(s)
            wa=np.zeros(nP); wb=np.zeros(nP); wc=np.zeros(nP)
            ma=np.zeros(nP); mb=np.zeros(nP); mc=np.zeros(nP)
            for i in range(nP):
                hm = hard_mask.copy()
                nm_set = set(hard_names)
                if "连号∨重号≤2" in nm_set:
                    c = sum(1 for j in range(m-1) if sorted(actual[i])[j+1]-sorted(actual[i])[j]==1)
                    r = len(set(actual[i]) & set(prev_main[i]))
                    hm &= (f["cons"] > 0) | (r <= 2)
                if "后区与上期重叠≤1" in nm_set and actual_sub:
                    pass  # 副区单独处理
                cand = np.where(hm)[0]
                if len(cand) < K: cand = np.where(hard_mask)[0]
                # 全量 argsort 对 SSQ(99万候选)太慢 → 每期抽样 POOL 个再评分取 topK
                POOL = min(len(cand), 2000)
                samp = cand[rng.choice(len(cand), POOL, replace=False)] if POOL < len(cand) else cand
                sc = score[samp] + rng.random(POOL) * 0.01
                topK = samp[np.argsort(-sc)[:K]]
                rndK = samp[rng.choice(POOL, K, replace=False)]
                fullK = rng.choice(N, K, replace=False)
                # DLT 副区独立空间 C(12,2), 按方案分别选(评分精选/锁内随机/全空间随机), 与主区 topK/rndK/fullK 对齐
                dlt_back = None
                if key == "dlt" and actual_sub:
                    from itertools import combinations as _cb
                    if not hasattr(main, "_BA"): main._BA = np.array(list(_cb(range(1,13),2)))
                    BA = main._BA
                    prev_sub = np.array(sub_rows[i])  # 上期后区, 避免前视泄漏
                    bc = np.where((BA==prev_sub).sum(1)<=1)[0]
                    if len(bc)==0: bc=np.arange(len(BA))
                    bo = (BA%2==1).sum(1); bsm = (BA<=6).sum(1)
                    bsc = (bo==1)*2 + (bsm==1)*2 + rng.random(len(BA))*0.1
                    backA = BA[bc[np.argsort(-bsc[bc])[:K]]]
                    backB = BA[bc[rng.choice(len(bc), K, replace=False)]]
                    backC = BA[rng.choice(len(BA), K, replace=False)]
                    dlt_back = [backA, backB, backC]
                schemes = [(topK,wa,ma,tiers["A"]),(rndK,wb,mb,tiers["B"]),(fullK,wc,mc,tiers["C"])]
                for si,(pk, w, mo, tk) in enumerate(schemes):
                    bp = dlt_back[si] if dlt_back else None
                    for ti, j in enumerate(pk):
                        row = arr[j]
                        if key == "pl5":
                            hit = all(int(row[t]) == int(actual[i][t]) for t in range(m))
                            if hit: w[i]+=1; mo[i]+=100000; tk[5]=tk.get(5,0)+1
                        elif key == "kl8":
                            k = len(set(map(int,row)) & set(map(int,actual[i])))
                            pt = PRIZE["kl8"]
                            if (k,) in pt: w[i]+=1; mo[i]+= (pt[(k,)] or 0); tk[k]=tk.get(k,0)+1
                        elif key == "qxc":
                            k = sum(1 for t in range(m) if int(row[t])==int(actual[i][t]))
                            jb = 1 if rng.integers(0, 15) == int(actual_sub[i][0]) else 0
                            pt = PRIZE["qxc"]
                            if (k,jb) in pt: w[i]+=1; mo[i]+=(pt[(k,jb)] or 0); tk[(k,jb)]=tk.get((k,jb),0)+1
                        else:
                            k = len(set(map(int,row)) & set(map(int,actual[i])))
                            j2 = 0
                            if key=="ssq" and actual_sub: j2 = 1 if rng.integers(1,17)==int(actual_sub[i][0]) else 0
                            if key=="dlt" and bp is not None:
                                j2 = len(set(map(int,actual_sub[i])) & set(map(int,bp[ti])))
                            pt = PRIZE[key]
                            if (k,j2) in pt: w[i]+=1; mo[i]+=(pt[(k,j2)] or 0); tk[(k,j2)]=tk.get((k,j2),0)+1
            pa, exp = theory(key)
            agg["rA"].append(wa.sum()/(nP*K)); agg["rB"].append(wb.sum()/(nP*K)); agg["rC"].append(wc.sum()/(nP*K))
            agg["mA"].append(ma.sum()/(nP*K)); agg["mB"].append(mb.sum()/(nP*K)); agg["mC"].append(mc.sum()/(nP*K))
            for zk,x,y in [("zAC",wa,wc),("zAB",wa,wb)]:
                d=x-y; agg[zk].append(d.mean()/(d.std(ddof=1)/np.sqrt(nP)))
        rA,rB,rC = np.mean(agg["rA"]),np.mean(agg["rB"]),np.mean(agg["rC"])
        mA,mB,mC = np.mean(agg["mA"]),np.mean(agg["mB"]),np.mean(agg["mC"])
        pa,exp = theory(key)
        se = np.sqrt(pa*(1-pa)/(nP*K)) if pa<1 else 1e-9
        print(f"\n{'='*70}\n【{cfg['label']}】{nP}期×{K}注×{len(seeds)}seed | 硬锁{len(hard_names)}条 联合合规率{la['joint_space_compliance']*100:.2f}%")
        print(f"{'方案':18s} {'中奖率':>9s} {'vs理论':>8s} {'固定奖/注':>9s} {'净/注':>8s}")
        for lab,r,m in [("锁空间+评分精选",rA,mA),("锁空间内随机",rB,mB),("全空间随机",rC,mC)]:
            z=(r-pa)/se if se>1e-12 else 0
            print(f"{lab:18s} {r:8.4%} {z:+7.2f}σ ¥{m:7.3f} ¥{m-COST:+7.3f}")
        print(f"理论: 中奖率{pa:.4%} 固定奖期望¥{exp:.3f}/注 返奖率{exp/COST:.1%}")
        print(f"配对z: 评分−全空间 {np.mean(agg['zAC']):+.2f} | 评分−锁内随机 {np.mean(agg['zAB']):+.2f}"
              f" {'(临界未显著)' if abs(np.mean(agg['zAC']))<1.96 else ''}")


if __name__ == "__main__":
    main()