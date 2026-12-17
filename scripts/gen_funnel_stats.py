#!/usr/bin/env python3
"""漏斗参数生成器 —— 从 processed CSV 实算分布统计, 刷新 config/funnel_params.json。

为什么要有这个脚本:
  同一套分布在仓库里有三份副本 —— config/funnel_params.json(post_draw 读它) /
  两份 workflow.js(硬编码在 prompt 里喂子代理) / 两份 SKILL.md(文档)。
  config 的 _meta 早就写着「Workflow 当前未自动读取, 修改后需同步提示词」,
  但没人执行, 结果 2026141 那轮 DLT 和值锁用的还是 μ=87/[65,109],
  而全史实测是 μ=91.7/[69,114] —— 中奖号 和值61 被两条锁各自排除在外。

口径: 分布锁一律用**全史**。近50 窗只适合看近期节奏(连号/重号 streak):
  DLT 近50 和值 μ 比全史低 8.1(≈2.6 标准误), 近50 窗只覆盖全史 60.4% < 正态期望 68.3%;
  SSQ 近50 μ 只偏 1.9、覆盖 64.6% ≈ 正常, 但奇偶比近50 的「2:4 第一」是纯噪声(N≥100 全变 3:3)。

只重算**实测分布**字段; 回测结论(deep_freeze / hot_cold)与策略选择
(prime_range / ac_range / same_tail_max / span_window / zone_min / road_012)原样保留。
KL8/PL5/QXC 的 structure/morphology 字段语义偏门(龙头/凤尾/段覆盖/按位), 本脚本不碰。

用法:
  python scripts/gen_funnel_stats.py              # 写回 config + 打印粘贴块
  python scripts/gen_funnel_stats.py --dry-run    # 只看差异, 不写盘
  python scripts/gen_funnel_stats.py --emit-only  # 只打印粘贴块, 不动 config
"""

import argparse
import csv
import json
import os
import statistics
import sys
from collections import Counter
from datetime import datetime, timezone, timedelta
from itertools import combinations, product

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
BJT = timezone(timedelta(hours=8))
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)

CONFIG = "config/funnel_params.json"

LOTTERIES = {
    "ssq": {
        "csv": "data/processed/ssq_draws.csv",
        "main_cols": ["red_1", "red_2", "red_3", "red_4", "red_5", "red_6"],
        "sub_cols": ["blue"],
        "small_split": 16,          # ≤16 为小, 17-33 为大
        "zones": [(1, 11), (12, 22), (23, 33)],
        "primes": {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31},
        "label": "双色球",
        # mode=comb: 候选空间 = C(33,6) 全枚举, 锁排除率的分母就是这个空间
        "mode": "comb", "n_max": 33, "m": 6,
    },
    "dlt": {
        "csv": "data/processed/dlt_draws.csv",
        "main_cols": ["front_1", "front_2", "front_3", "front_4", "front_5"],
        "sub_cols": ["back_1", "back_2"],
        "small_split": 17,          # ≤17 为小, 18-35 为大
        "zones": [(1, 12), (13, 24), (25, 35)],
        "primes": {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31},
        "label": "大乐透",
        "mode": "comb", "n_max": 35, "m": 5,
    },
    "kl8": {
        "csv": "data/processed/kl8_draws.csv",
        "main_cols": [f"n{i:02d}" for i in range(1, 21)],   # 每期开 20 个, 玩法是选十
        "sub_cols": None,
        "small_split": 40,          # ≤40 为小, 41-80 为大
        "zones": [(1, 10), (11, 20), (21, 30), (31, 40), (41, 50), (51, 60), (61, 70), (71, 80)],
        "primes": {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59, 61,
                   67, 71, 73, 79},
        "label": "快乐八",
        # mode=sample: C(80,10)=1.64e12 无法全枚举, 用随机 10-子集采样估排除率(±1.3%@2万样本)
        "mode": "sample", "n_max": 80, "m": 10, "n_sample": 20000,
    },
    "pl5": {
        "csv": "data/processed/pl5_draws.csv",
        "main_cols": ["d1", "d2", "d3", "d4", "d5"],
        "sub_cols": None,
        "small_split": 4,           # 0-4 为小, 5-9 为大
        "zones": [(0, 3), (4, 6), (7, 9)],
        "primes": {2, 3, 5, 7},
        "label": "排列5",
        # mode=pos: 按位独立 0-9, 候选空间 = 10^5 全枚举(允许位间重复)
        "mode": "pos", "n_max": 10, "m": 5,
    },
    "qxc": {
        "csv": "data/processed/qxc_draws.csv",
        "main_cols": ["d1", "d2", "d3", "d4", "d5", "d6"],
        "sub_cols": ["special"],
        "small_split": 4,           # 前区 0-4 为小, 5-9 为大
        "zones": [(0, 3), (4, 6), (7, 9)],
        "primes": {2, 3, 5, 7},
        "label": "七星彩",
        "mode": "pos", "n_max": 10, "m": 6,
    },
}

# 锁清单: kind=space 在候选枚举空间上算排除率, kind=period 在历史期上算。
# 阈值原则(2026-12-17 全彩种实测): 硬锁只留单条排除率 ≤5% 的维度, 5%~40% 降级为评分项。
LOCK_SPECS = {
    "ssq": [
        ("和值2σ", "space", "sum2s"), ("跨度μ±2σ", "space", "span2s"),
        ("区间单区≤4", "space", "zmax4"), ("同尾≤2组", "space", "tail2"),
        ("质数0-4个", "space", "prime04"), ("连号≤3组", "space", "cons3"),
        ("重号≤2个", "period", "rep2"), ("蓝球与上期重叠≤1", "period", "blueov1"),
    ],
    "dlt": [
        ("和值2σ", "space", "sum2s"), ("跨度μ±2σ", "space", "span2s"),
        ("区间单区≤4", "space", "zmax4"), ("同尾≤2组", "space", "tail2"),
        ("连号∨重号≤2", "period", "cons_or_rep2"), ("后区与上期重叠≤1", "period", "backov1"),
    ],
    "kl8": [
        ("和值2σ", "space", "sum2s"), ("跨度μ±2σ", "space", "span2s"),
        ("段覆盖≥4段", "space", "seg4"), ("连号≤3组", "space", "cons3"),
        ("与上期重叠≤3个", "period", "rep3"),
    ],
    "pl5": [
        ("和值2σ", "space", "sum2s"), ("质数∈[0,4]", "space", "prime04"),
        ("去重位≥3", "space", "dist3"), ("去重位≥2", "space", "dist2"),
    ],
    "qxc": [
        ("跨度μ±2σ", "space", "span2s"), ("奇偶∈[1,5]", "space", "odd15"),
        ("质数∈[0,4]", "space", "prime04"), ("去重位≥3", "space", "dist3"),
        ("和值2σ", "space", "sum2s"),   # 实测3.68%≤5%阈值, 按分级原则升硬锁
    ],
}

# 评分项(只排序加权不淘汰): 排除率 5%~40% 的维度
SCORE_SPECS = {
    "ssq": [("奇偶Top3", "parity3"), ("大小Top3", "size3"), ("质数1-3个", "prime13"),
            ("同尾≤1组", "tail1"), ("区间单区≤3", "zmax3"), ("012路每路≥1且单路≤3", "road33"),
            ("跨度μ±5", "span5"), ("和值1σ", "sum1s")],
    "dlt": [("奇偶Top3", "parity3"), ("大小Top3", "size3"), ("质数1-3个", "prime13"),
            ("012路每路≥1且单路≤3", "road33"), ("AC值4-6", "ac46"), ("大小Top2", "size2")],
    "kl8": [("奇偶∈[3,7]", "odd37"), ("大小∈[3,7]", "size37"), ("质数∈[1,5]", "prime15"),
            ("同尾≤3组", "tail3"), ("单段≤4", "segmax4"), ("质数∈[2,4]", "prime24"),
            ("奇偶∈[4,6]", "odd46"), ("大小∈[4,6]", "size46"), ("和值1σ", "sum1s"),
            ("段覆盖=5段", "seg5"), ("同尾≤2组", "tail2")],
    "pl5": [("奇偶∈[1,4]", "odd14"), ("跨度μ±2σ", "span2s"), ("质数∈[1,3]", "prime13"),
            ("去重位≤4", "dist4"), ("无相邻重复", "adjrep"), ("和值1σ", "sum1s"),
            ("012路无全缺", "road_full"), ("质数∈[2,3]", "prime23")],
    "qxc": [("跨度μ±1.5σ", "span15s"), ("去重位≥4", "dist4"),
            ("去重位≤5", "dist5"), ("质数∈[1,3]", "prime13"), ("奇偶∈[2,4]", "odd24"),
            ("012路无全缺", "road_full"), ("和值1σ", "sum1s"), ("无相邻重复", "adjrep")],
}


def load(key):
    cfg = LOTTERIES[key]
    rows = list(csv.DictReader(open(cfg["csv"], encoding="utf-8")))
    rows.sort(key=lambda r: int(r["period_id"]))
    main = [[int(r[c]) for c in cfg["main_cols"]] for r in rows]
    sub = [[int(r[c]) for c in cfg["sub_cols"]] for r in rows] if cfg["sub_cols"] else None
    per = [r["period_id"] for r in rows]
    return main, sub, per, cfg


def ac_value(v):
    return len({abs(a - b) for i, a in enumerate(v) for b in v[i + 1:]}) - (len(v) - 1)


def ratio_dist(counter, total, keys=None):
    ks = keys or sorted(counter, key=lambda x: -counter[x])
    return {str(k): round(counter.get(k, 0) / total, 3) for k in ks}


def measure(key, window=None):
    """window=None → 全史; 否则取最近 N 期。"""
    main, sub, per, cfg = load(key)
    if window:
        main = main[-window:]
        sub = sub[-window:] if sub else None
        per = per[-window:]
    T = len(main)
    M = len(cfg["main_cols"])
    split = cfg["small_split"]

    sums = [sum(v) for v in main]
    mu, sd = statistics.mean(sums), statistics.pstdev(sums)

    parity, size = Counter(), Counter()
    primes, tails, spans, zones = Counter(), Counter(), [], Counter()
    cons = Counter()
    for v in main:
        s = sorted(v)
        o = sum(1 for x in s if x % 2)
        parity[f"{o}:{M - o}"] += 1
        sm = sum(1 for x in s if x <= split)
        size[f"{sm}:{M - sm}"] += 1
        primes[sum(1 for x in s if x in cfg["primes"])] += 1
        tc = Counter(str(x)[-1] for x in s)
        tails[sum(1 for c in tc.values() if c >= 2)] += 1
        spans.append(s[-1] - s[0])
        zones[tuple(sum(1 for x in s if lo <= x <= hi) for lo, hi in cfg["zones"])] += 1
        cons[sum(1 for j in range(M - 1) if s[j + 1] - s[j] == 1)] += 1

    # 重号: 与上一期的交集(全史口径下第 0 期无上一期, 跳过)
    rep = Counter()
    for i in range(1, T):
        rep[len(set(main[i]) & set(main[i - 1]))] += 1
    n_rep = T - 1

    out = {
        "periods": T,
        "period_range": [per[0], per[-1]],
        "sum_mean": round(mu, 1),
        "sum_std": round(sd, 1),
        "sum_range": [int(round(mu - sd)), int(round(mu + sd))],
        "sum_coverage": round(sum(1 for s in sums if mu - sd <= s <= mu + sd) / T, 3),
        # 六锁方案用 2σ 当硬锁(1σ 排除率 32.1% 太贵, 2σ 仅 4.0%), 1σ 留作参考带
        "sum_range_2sigma": [int(round(mu - 2 * sd)), int(round(mu + 2 * sd))],
        "sum_coverage_2sigma": round(sum(1 for s in sums if mu - 2 * sd <= s <= mu + 2 * sd) / T, 3),
        "parity": parity.most_common(),
        "parity_top2": [k for k, _ in parity.most_common(2)],
        "parity_coverage": round(sum(v for _, v in parity.most_common(2)) / T, 3),
        "parity_top3": [k for k, _ in parity.most_common(3)],
        "parity_coverage_top3": round(sum(v for _, v in parity.most_common(3)) / T, 3),
        "size": size.most_common(),
        "size_top2": [k for k, _ in size.most_common(2)],
        "size_coverage": round(sum(v for _, v in size.most_common(2)) / T, 3),
        "size_top3": [k for k, _ in size.most_common(3)],
        "size_coverage_top3": round(sum(v for _, v in size.most_common(3)) / T, 3),
        "prime_dist": dict(sorted(primes.items())),
        "prime_1_3_coverage": round(sum(v for k, v in primes.items() if 1 <= k <= 3) / T, 3),
        "span_mean": round(statistics.mean(spans), 1),
        "span_std": round(statistics.pstdev(spans), 1),
        "span_range": [min(spans), max(spans)],
        # μ±5 实际只有 0.83σ(排除率 43.4% 全场最贵), 硬锁用 μ±2σ(排除率 3.0%)
        "span_range_2sigma": [max(min(spans), int(round(statistics.mean(spans) - 2 * statistics.pstdev(spans)))),
                              int(round(statistics.mean(spans) + 2 * statistics.pstdev(spans)))],
        "consecutive_dist": ratio_dist(cons, T),
        "consecutive_rate": round(sum(v for k, v in cons.items() if k > 0) / T, 3),
        "repeat_dist": ratio_dist(rep, n_rep),
        "repeat_rate_1_2": round(sum(v for k, v in rep.items() if 1 <= k <= 2) / n_rep, 3),
        "same_tail_dist": ratio_dist(tails, T),
        "zone_top5": [(list(k), v) for k, v in zones.most_common(5)],
        "zone_empty1": round(sum(v for k, v in zones.items() if sum(1 for x in k if x == 0) == 1) / T, 3),
        "zone_empty0": round(sum(v for k, v in zones.items() if all(x > 0 for x in k)) / T, 3),
        "ac_dist": ratio_dist(Counter(ac_value(v) for v in main), T),
        "ac_mean": round(statistics.mean(ac_value(v) for v in main), 1),
    }

    if sub:
        bs = [sum(v) for v in sub]
        bmu, bsd = statistics.mean(bs), statistics.pstdev(bs)
        out["back_sum"] = {"mean": round(bmu, 1), "std": round(bsd, 1),
                           "range_1sigma": [int(round(bmu - bsd)), int(round(bmu + bsd))]}
        bo = Counter(f"{sum(1 for x in v if x % 2)}:{len(v) - sum(1 for x in v if x % 2)}" for v in sub)
        out["back_parity"] = bo.most_common()
        if len(sub[0]) == 2:
            ov = Counter(len(set(sub[i]) & set(sub[i - 1])) for i in range(1, T))
            no = T - 1
            out["back_overlap"] = {
                "dist": ratio_dist(ov, no),
                "le1": round(sum(v for k, v in ov.items() if k <= 1) / no, 3),
            }
    return out


def build_space(key):
    """候选枚举/采样空间。锁排除率的分母 —— 锁作用在候选组合上, 不是历史期上。"""
    cfg = LOTTERIES[key]
    mode, m, nmax = cfg["mode"], cfg["m"], cfg["n_max"]
    if mode == "comb":
        arr = np.array(list(combinations(range(1, nmax + 1), m)), dtype=np.int16)
    elif mode == "pos":
        arr = np.array(list(product(range(nmax), repeat=m)), dtype=np.int16)
    else:  # sample
        rng = np.random.default_rng(20261217)
        arr = np.array([sorted(rng.choice(np.arange(1, nmax + 1), m, replace=False))
                        for _ in range(cfg["n_sample"])], dtype=np.int16)
    return arr


def space_feats(arr, cfg):
    """对候选空间逐行算形态特征, 全 numpy 向量化。返回 {特征名: (N,) 数组}。"""
    m = arr.shape[1]
    s = np.sort(arr, axis=1)
    sums = s.sum(1)
    mu, sd = sums.mean(), sums.std()
    spans = s.max(1) - s.min(1)
    smu, ssd = spans.mean(), spans.std()
    f = {
        "sum": sums, "span": spans, "mu": mu, "sd": sd, "smu": smu, "ssd": ssd,
        "odd": (s % 2).sum(1), "small": (s <= cfg["small_split"]).sum(1),
        "prime": np.isin(s, np.array(sorted(cfg["primes"]))).sum(1),
        "cons": (np.diff(s, axis=1) == 1).sum(1),
    }
    mod = arr % 10
    tcnt = np.stack([(mod == d).sum(1) for d in range(10)], axis=1)
    f["tail"] = (tcnt >= 2).sum(1)
    zc = np.stack([((s >= lo) & (s <= hi)).sum(1) for lo, hi in cfg["zones"]], axis=1)
    f["zmax"] = zc.max(1)
    f["zzero"] = (zc == 0).sum(1)
    f["segnonzero"] = (zc > 0).sum(1)
    if cfg["mode"] == "pos":
        eq = (arr[:, :, None] == np.arange(cfg["n_max"])[None, None, :])
        f["dist"] = eq.any(1).sum(1)
        f["adjrep"] = (arr[:, 1:] == arr[:, :-1]).any(1)
        rc = np.stack([(arr % 3 == k).sum(1) for k in range(3)], axis=1)
    else:
        f["dist"] = np.array([len(set(r)) for r in arr])
        f["adjrep"] = np.zeros(len(arr), dtype=bool)
        rc = np.stack([((s % 3) == k).sum(1) for k in range(3)], axis=1)
    f["road_min"] = rc.min(1)
    f["road_max"] = rc.max(1)
    if cfg["mode"] == "comb":
        ij = np.triu_indices(m, 1)
        d = np.abs(arr[:, ij[0]] - arr[:, ij[1]])
        ds = np.sort(d, axis=1)
        uniq = 1 + (np.diff(ds, axis=1) > 0).sum(1)
        f["ac"] = uniq - (m - 1)
    else:
        f["ac"] = np.full(len(arr), m - 1, dtype=np.int16)
    return f


def lock_rates(key):
    """算每个锁的单条排除率 + 联合合规率。space 锁在候选空间上算, period 锁在历史期上算。"""
    cfg = LOTTERIES[key]
    arr = build_space(key)
    f = space_feats(arr, cfg)
    T = f["sum"].shape[0]
    mu, sd, smu, ssd = f["mu"], f["sd"], f["smu"], f["ssd"]

    space_pred = {
        "sum2s": (f["sum"] >= mu - 2 * sd) & (f["sum"] <= mu + 2 * sd),
        "sum1s": (f["sum"] >= mu - sd) & (f["sum"] <= mu + sd),
        "span2s": (f["span"] >= smu - 2 * ssd) & (f["span"] <= smu + 2 * ssd),
        "span15s": (f["span"] >= smu - 1.5 * ssd) & (f["span"] <= smu + 1.5 * ssd),
        "span5": (f["span"] >= smu - 5) & (f["span"] <= smu + 5),
        "zmax4": f["zmax"] <= 4, "zmax3": f["zmax"] <= 3,
        "tail2": f["tail"] <= 2, "tail3": f["tail"] <= 3, "tail1": f["tail"] <= 1,
        "prime04": (f["prime"] >= 0) & (f["prime"] <= 4),
        "prime13": (f["prime"] >= 1) & (f["prime"] <= 3),
        "prime15": (f["prime"] >= 1) & (f["prime"] <= 5),
        "prime23": (f["prime"] >= 2) & (f["prime"] <= 3),
        "prime24": (f["prime"] >= 2) & (f["prime"] <= 4),
        "cons3": f["cons"] <= 3,
        "odd15": (f["odd"] >= 1) & (f["odd"] <= 5),
        "odd14": (f["odd"] >= 1) & (f["odd"] <= 4),
        "odd24": (f["odd"] >= 2) & (f["odd"] <= 4),
        "odd37": (f["odd"] >= 3) & (f["odd"] <= 7),
        "odd46": (f["odd"] >= 4) & (f["odd"] <= 6),
        "size37": (f["small"] >= 3) & (f["small"] <= 7),
        "size46": (f["small"] >= 4) & (f["small"] <= 6),
        "dist2": f["dist"] >= 2, "dist3": f["dist"] >= 3,
        "dist4": f["dist"] <= 4, "dist5": f["dist"] <= 5,
        "adjrep": ~f["adjrep"],
        "road_full": f["road_min"] >= 1,
        "road33": (f["road_min"] >= 1) & (f["road_max"] <= 3),
        "seg4": f["segnonzero"] >= 4, "seg5": f["segnonzero"] == 5,
        "segmax4": f["zmax"] <= 4,
        "ac46": (f["ac"] >= 4) & (f["ac"] <= 6),
    }
    rates = {}
    for name, kind, code in LOCK_SPECS[key]:
        if kind == "space":
            rates[name] = round(1 - space_pred[code].mean(), 4)
        else:
            rates[name] = None   # period 级另算
    joint_space = np.ones(T, dtype=bool)
    for name, kind, code in LOCK_SPECS[key]:
        if kind == "space":
            joint_space &= space_pred[code]
    rates["_joint_space"] = round(joint_space.mean(), 4)

    # 评分项排除率
    for name, code in SCORE_SPECS[key]:
        if code in space_pred:
            rates[f"_score_{name}"] = round(1 - space_pred[code].mean(), 4)

    # period 级锁: 在历史期上算
    main, sub, per, _ = load(key)
    M = len(cfg["main_cols"])
    period_pred = {}
    rep = [len(set(main[i]) & set(main[i - 1])) for i in range(1, len(main))]
    cons_hist = [sum(1 for j in range(M - 1) if sorted(main[i])[j + 1] - sorted(main[i])[j] == 1)
                 for i in range(len(main))]
    period_pred["rep2"] = np.array([r <= 2 for r in rep])
    period_pred["rep3"] = np.array([r <= 3 for r in rep])
    period_pred["rep4"] = np.array([r <= 4 for r in rep])
    period_pred["cons_or_rep2"] = np.array([c > 0 or r <= 2 for c, r in zip(cons_hist, rep)])
    if sub and len(sub[0]) == 2:
        bo = [len(set(sub[i]) & set(sub[i - 1])) for i in range(1, len(sub))]
        period_pred["backov1"] = np.array([b <= 1 for b in bo])
    if sub and len(sub[0]) == 1:
        period_pred["blueov1"] = np.ones(len(sub), dtype=bool)
    # KL8 特例: 玩法是选十, 锁应作用在「候选10码 vs 上期20码」的超几何重叠上,
    # 不是 20码 vs 20码(后者排除率 82%, 完全没用)。逐期在候选空间上算重叠再对期平均。
    if cfg["mode"] == "sample":
        prev = [set(map(int, main[i - 1])) for i in range(1, len(main))]
        cand_arr = np.array([[x for x in c] for c in arr])          # (S, m)
        prev_mat = np.array([[int(x) for x in p] for p in prev])    # (P, 20)
        ov = np.zeros((len(prev), len(arr)), dtype=np.int16)
        for i in range(len(prev)):
            ov[i] = np.isin(cand_arr, prev_mat[i]).sum(1)
        for thr, name in [(3, "与上期重叠≤3个"), (4, "_kl8_ov4")]:
            rates[name] = round(float((ov > thr).mean()), 4)
        rates["与上期重叠≤3个"] = rates.get("与上期重叠≤3个", 0.0)
    for name, kind, code in LOCK_SPECS[key]:
        if kind == "period" and rates.get(name) is None and code in period_pred:
            rates[name] = round(1 - float(period_pred[code].mean()), 4)
    return rates, cfg, (mu, sd, smu, ssd)


def apply_to_config(p, key, m):
    """就地更新已加载的 config dict `p`。

    ⚠️ 不要在这里重新 json.load —— 曾经这么写过, 循环里每个彩种都从磁盘重读原始文件,
    后一个彩种把前一个的改动整个冲掉(SSQ 的更新全丢, 只剩 DLT)。调用方负责读盘与写盘。
    """
    sec = p[key]
    st, mo = sec["structure"], sec["morphology"]

    st["parity_top2"] = m["parity_top2"]
    st["parity_coverage"] = m["parity_coverage"]
    st["parity_top3"] = m["parity_top3"]
    st["parity_coverage_top3"] = m["parity_coverage_top3"]
    st["size_top2"] = m["size_top2"]
    st["size_coverage"] = m["size_coverage"]
    st["size_top3"] = m["size_top3"]
    st["size_coverage_top3"] = m["size_coverage_top3"]
    st["sum_mean"] = int(round(m["sum_mean"]))
    st["sum_std"] = int(round(m["sum_std"]))
    # post_draw 读 sum_range 算合规度 → 必须跟六锁硬锁口径一致(2σ), 1σ 降级为参考带
    st["sum_range"] = m["sum_range_2sigma"]
    st["sum_range_1sigma"] = m["sum_range"]
    st["sum_coverage"] = m["sum_coverage_2sigma"]
    st["sum_coverage_1sigma"] = m["sum_coverage"]
    st["prime_coverage"] = m["prime_1_3_coverage"]   # dlt 原先没这个键, 补上供 post_draw 读

    mo["consecutive_rate"] = m["consecutive_rate"]
    mo["consecutive_dist"] = {k: v for k, v in m["consecutive_dist"].items()}
    mo["repeat_rate_1_2"] = m["repeat_rate_1_2"]
    mo["repeat_dist"] = {k: v for k, v in m["repeat_dist"].items()}
    if "span_range_2sigma" in m:
        mo["span_range"] = m["span_range_2sigma"]
        mo["span_range_mu5"] = [int(round(m["span_mean"] - 5)), int(round(m["span_mean"] + 5))]
        mo["span_mean"] = m["span_mean"]
        mo["span_std"] = m["span_std"]
    # 区间只防极端堆叠: 单区≤4(排除率0.6%), 去掉「≥2区有号」下界(单独吃10.7%, DLT 1区空占34.8%属正常)
    mo["zone_max"] = 4
    mo["zone_min"] = 0
    mo["same_tail_max"] = 2
    if "back_overlap_max" in mo and "back_overlap" in m:
        mo["back_overlap_max"] = 1
        mo["back_overlap_le1_rate"] = m["back_overlap"]["le1"]

    # ── 五彩种通用: 写入实测锁排除率 + 硬锁/评分项分级 ──
    rates, cfg, (smu, ssd, spmu, spsd) = lock_rates(key)
    all_locks = [(n, rates[n]) for n, _, _ in LOCK_SPECS[key] if rates.get(n) is not None]
    hard = [t for t in all_locks if t[1] <= 0.05]
    demoted = [t for t in all_locks if t[1] > 0.05]
    score = [(n, rates[f"_score_{n}"]) for n, _ in SCORE_SPECS[key] if f"_score_{n}" in rates] + demoted
    sec["lock_audit"] = {
        "basis": "候选枚举空间(锁作用在候选组合上, 分母=空间大小) + 历史期(period级锁)",
        "space_size": {"ssq": 1107568, "dlt": 324632, "kl8": LOTTERIES["kl8"]["n_sample"],
                       "pl5": 100000, "qxc": 1000000}[key],
        "hard_locks": [{"name": n, "exclusion_rate": r} for n, r in sorted(hard, key=lambda t: -t[1])],
        "score_locks": [{"name": n, "exclusion_rate": r} for n, r in sorted(score, key=lambda t: -t[1])],
        "joint_space_compliance": rates["_joint_space"],
        "grading_threshold": 0.05,
        "grading_rule": "硬锁只留单条排除率≤5%的维度; 5%~40%降级为评分项(只排序加权不淘汰)",
    }

    # 按彩种修掉贵锁默认值(实测排除率写进注释, 别手改数字)
    if key == "kl8":
        st["sum_range"] = [int(round(smu - 2 * ssd)), int(round(smu + 2 * ssd))]
        st["sum_range_1sigma"] = [int(round(smu - ssd)), int(round(smu + ssd))]
        st["parity_range"] = [3, 7]          # 旧[4,6]排除率31.0%太贵
        st["size_range"] = [3, 7]            # 旧[4,6]排除率31.0%太贵
        st["segment_min"] = 4                # 旧=5排除率41.8%太贵
        mo["prime_range"] = [1, 5]           # 旧[2,4]排除率26.8%太贵
        mo["same_tail_max"] = 3              # 排除率11.4% → 评分项级
        mo["span_range"] = [int(round(spmu - 2 * spsd)), int(round(spmu + 2 * spsd))]
        mo["span_mean"] = round(spmu, 1)
        mo["span_std"] = round(spsd, 1)
        mo["consecutive_max"] = 3            # ≤2组排除率8.0%, ≤3组仅1.3%
    elif key == "pl5":
        st["sum_range"] = [int(round(smu - 2 * ssd)), int(round(smu + 2 * ssd))]
        st["sum_range_1sigma"] = [int(round(smu - ssd)), int(round(smu + ssd))]
        mo["span_range"] = [max(0, int(round(spmu - 2 * spsd))), int(round(spmu + 2 * spsd))]
        mo["span_mean"] = round(spmu, 2)
        mo["span_std"] = round(spsd, 2)
        mo["road_012"] = "评分项(排除率39.9%太贵, 不做硬锁)"
        mo["consecutive_max"] = "评分项(无相邻重复排除率34.4%)"
        mo["prime_range"] = [0, 4]           # 排除率1.0%, 硬锁级
    elif key == "qxc":
        mo["span_range"] = [max(0, int(round(spmu - 2 * spsd))), int(round(spmu + 2 * spsd))]
        mo["span_mean"] = round(spmu, 2)
        mo["span_std"] = round(spsd, 2)
        mo["road_012"] = "评分项(排除率26.4%太贵, 不做硬锁)"
        mo["consecutive_max"] = "评分项(无相邻重复排除率40.0%)"
        mo["special_follow_d6"] = False      # 后区chi²=15.6/df14 均匀, 跟随规律无信号
        st["parity_range"] = [1, 5]          # 排除率4.3%, 硬锁级
    return p


def main():
    ap = argparse.ArgumentParser(description="漏斗参数生成器(全史口径)")
    ap.add_argument("--dry-run", action="store_true", help="只看差异, 不写盘")
    ap.add_argument("--emit-only", action="store_true", help="只打印粘贴块")
    args = ap.parse_args()

    ts = datetime.now(BJT)
    print(f"📐 漏斗参数生成  {ts.strftime('%Y-%m-%d %H:%M:%S')} BJT")
    print(f"   口径: 全史(分布锁不用近50 —— DLT 近50 和值窗只覆盖全史 60.4%)\n")

    measured = {}
    for key in LOTTERIES:
        measured[key] = (measure(key), measure(key, window=50))

    for key in LOTTERIES:
        m, m50 = measured[key]
        cfg = LOTTERIES[key]
        M = len(cfg["main_cols"])
        print(f"\n{'=' * 72}\n【{cfg['label']}】{m['periods']} 期 {m['period_range'][0]}~{m['period_range'][1]}\n{'=' * 72}")
        print(f"  和值   全史 μ={m['sum_mean']} σ={m['sum_std']} → 🟢硬锁2σ{m['sum_range_2sigma']} "
              f"(覆盖 {m['sum_coverage_2sigma']*100:.1f}%) | 🟡参考带1σ{m['sum_range']} (覆盖 {m['sum_coverage']*100:.1f}%)")
        print(f"         跨度 μ={m['span_mean']} σ={m['span_std']} → 🟢硬锁μ±2σ{m['span_range_2sigma']} "
              f"| 旧μ±5[{int(round(m['span_mean']))-5},{int(round(m['span_mean']))+5}] 排除率约43%全场最贵")
        print(f"         近50 μ={m50['sum_mean']} σ={m50['sum_std']} → {m50['sum_range']}  (能否定锁见下方专项)")
        print(f"  奇偶   全史 Top3 {[(k, f'{v/m['periods']*100:.1f}%') for k, v in m['parity'][:3]]}"
              f"  Top2覆盖={m['parity_coverage']*100:.0f}%")
        print(f"         近50 Top3 {[(k, f'{v/50*100:.0f}%') for k, v in m50['parity'][:3]]}  ← 窗口敏感性自己看")
        print(f"  大小   全史 Top3 {[(k, f'{v/m['periods']*100:.1f}%') for k, v in m['size'][:3]]}"
              f"  Top2覆盖={m['size_coverage']*100:.0f}%")
        print(f"         近50 Top3 {[(k, f'{v/50*100:.0f}%') for k, v in m50['size'][:3]]}")
        print(f"  连号   全史 有={m['consecutive_rate']*100:.1f}%  分布={m['consecutive_dist']}"
              f"   | 近50 有={m50['consecutive_rate']*100:.0f}%")
        print(f"  重号   全史 1-2个={m['repeat_rate_1_2']*100:.1f}%  分布={m['repeat_dist']}"
              f"   | 近50={m50['repeat_rate_1_2']*100:.0f}%")
        print(f"  质数   1-3个={m['prime_1_3_coverage']*100:.0f}%  分布={m['prime_dist']}")
        print(f"  跨度   全史 μ={m['span_mean']} 范围{m['span_range']}  | 近50 μ={m50['span_mean']} 范围{m50['span_range']}")
        print(f"  三区间 全史 0区空={m['zone_empty0']*100:.1f}% 1区空={m['zone_empty1']*100:.1f}%  Top5={m['zone_top5']}")
        print(f"  同尾   全史 分布={m['same_tail_dist']}")
        print(f"  AC值   全史 μ={m['ac_mean']} 分布={m['ac_dist']}")
        if "back_sum" in m:
            print(f"  后区   和值 μ={m['back_sum']['mean']} σ={m['back_sum']['std']} → 1σ{m['back_sum']['range_1sigma']}"
                  f"  奇偶={m['back_parity']}")
            if "back_overlap" in m:
                print(f"         与上期重叠 分布={m['back_overlap']['dist']} → ≤1个 = {m['back_overlap']['le1']*100:.1f}%")
        rates, _, (smu, ssd, spmu, spsd) = lock_rates(key)
        span_lo = max(0, int(round(spmu - 2 * spsd))); span_hi = int(round(spmu + 2 * spsd))
        all_locks = [(n, rates[n]) for n, _, _ in LOCK_SPECS[key] if rates.get(n) is not None]
        score = [(n, rates[f"_score_{n}"]) for n, _ in SCORE_SPECS[key] if f"_score_{n}" in rates]
        print(f"  ── 锁审计(候选空间排除率, 阈值≤5%定硬锁) ──")
        print(f"     跨度锁候选空间口径 μ±2σ=[{span_lo},{span_hi}] (μ={spmu:.1f} σ={spsd:.1f})"
              + (f" | ⚠️20码历史μ±2σ=[{int(round(m['span_mean']-2*m['span_std']))},{int(round(m['span_mean']+2*m['span_std']))}] 口径不同别串台" if cfg["mode"]=="sample" else ""))
        for n, r in sorted(all_locks, key=lambda t: -t[1]):
            flag = "🟢硬锁  " if r <= 0.05 else "🟡降级评分"
            print(f"     {flag} {n:24s} 排除率 {r*100:6.2f}%")
        for n, r in sorted(score, key=lambda t: -t[1]):
            print(f"     🟡评分项 {n:22s} 排除率 {r*100:6.2f}%")
        print(f"     空间级联合合规率 = {rates['_joint_space']*100:.2f}% (排除 {(1-rates['_joint_space'])*100:.2f}%)")

    # ── 近50 窗覆盖全史的比例(判断能不能用近50 定锁) ──
    print(f"\n{'=' * 72}\n近50 窗能不能用来定分布锁\n{'=' * 72}")
    for key in LOTTERIES:
        main, _, _, _ = load(key)
        m_all, m50 = measured[key]
        sums = [sum(v) for v in main]
        lo, hi = m50["sum_range"]
        cov = sum(1 for s in sums if lo <= s <= hi) / len(sums) * 100
        d_mu = m50["sum_mean"] - m_all["sum_mean"]
        # 近50 均值的标准误 = 全史σ / √50 (分母是近50 窗的样本量, 不是全史)
        se = m_all["sum_std"] / (50 ** 0.5)
        nse = abs(d_mu) / se
        verdict = ("❌ 不可用于定锁, 用全史" if (cov < 65 or nse > 1.5)
                   else "✅ 可用")
        print(f"  {LOTTERIES[key]['label']}: 近50 μ 偏全史 {d_mu:+.1f} = {nse:.2f} 标准误"
              f" (SE={m_all['sum_std']}/√50={se:.2f}); 近50窗 [{lo},{hi}] 覆盖全史 {cov:.1f}%"
              f" (正态期望 68.3%) → {verdict}")

    if args.emit_only or args.dry_run:
        print("\n(未写盘)")
    else:
        p = json.load(open(CONFIG, encoding="utf-8"))
        for key in LOTTERIES:
            p = apply_to_config(p, key, measured[key][0])
        # 近50 窗可用性判据(动态算, 别硬编码数字 —— 那正是要修的病)
        basis = []
        for key in LOTTERIES:
            main, _, _, _ = load(key)
            m_all, m50 = measured[key]
            sums = [sum(v) for v in main]
            lo, hi = m50["sum_range"]
            cov = sum(1 for s in sums if lo <= s <= hi) / len(sums) * 100
            se = m_all["sum_std"] / (50 ** 0.5)
            nse = abs(m50["sum_mean"] - m_all["sum_mean"]) / se
            basis.append(f"{LOTTERIES[key]['label']}: 近50 μ 偏全史 "
                         f"{m50['sum_mean']-m_all['sum_mean']:+.1f}={nse:.2f}SE, "
                         f"近50窗覆盖全史 {cov:.1f}% → "
                         f"{'不可用于定锁' if (cov < 65 or nse > 1.5) else '可用'}")
        p["_meta"]["updated"] = ts.isoformat()
        p["_meta"]["stats_basis"] = {
            "window": "全史",
            "measured_at": ts.isoformat(),
            "generator": "scripts/gen_funnel_stats.py",
            "reason": ("分布锁一律用全史。判据(每次生成时动态重算, 见 basis): " + "; ".join(basis)
                       + "。另: SSQ 近50 奇偶比「2:4 第一」是纯噪声(N≥100 一律 3:3 第一)。"
                         "近50 只用于看近期节奏(连号/重号 streak)。"),
            "basis": basis,
            "scopes": "structure/morphology 的实测分布字段; deep_freeze/hot_cold(回测结论)与 prime_range/ac_range 等策略字段原样保留",
            "not_covered": "kl8/pl5/qxc 的 structure/morphology 字段语义偏门(龙头/凤尾/段覆盖/按位), 本脚本不重算",
        }
        p["_meta"]["description"] = ("回测参数快照, 供 post_draw 与文档参考; Workflow 当前未自动读取, "
                                     "修改后需跑 scripts/gen_funnel_stats.py 并同步提示词")
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False, indent=2)
        print(f"\n✅ config/funnel_params.json 已刷新 ({ts.strftime('%Y-%m-%d')})")

    # ── 粘贴块 ──
    print(f"\n{'=' * 72}\n粘贴块 —— workflow.js / SKILL.md 用\n{'=' * 72}")
    for key in LOTTERIES:
        m, _ = measured[key]
        cfg = LOTTERIES[key]
        T = m["periods"]
        pct = lambda k, v: f"{v[k]/T*100:.1f}%"
        par = dict(m["parity"]); siz = dict(m["size"])
        cons = {int(k): v for k, v in m["consecutive_dist"].items()}
        rep = {int(k): v for k, v in m["repeat_dist"].items()}
        rates, _, (smu, ssd, spmu, spsd) = lock_rates(key)
        span_lo = max(0, int(round(spmu - 2 * spsd))); span_hi = int(round(spmu + 2 * spsd))
        all_locks = [(n, rates[n]) for n, _, _ in LOCK_SPECS[key] if rates.get(n) is not None]
        # 按 ≤5% 阈值自动分级: 超阈值的从硬锁降到评分项
        hard_sorted = sorted([t for t in all_locks if t[1] <= 0.05], key=lambda t: -t[1])
        demoted = sorted([t for t in all_locks if t[1] > 0.05], key=lambda t: -t[1])
        score = [(n, rates[f"_score_{n}"]) for n, _ in SCORE_SPECS[key] if f"_score_{n}" in rates]
        score_sorted = sorted(score + demoted, key=lambda t: -t[1])
        joint = rates["_joint_space"]
        hard_str = " | ".join(f"{n}(排除{r*100:.2f}%)" for n, r in hard_sorted)
        score_str = " | ".join(f"{n}(排除{r*100:.1f}%)" for n, r in score_sorted[:7])
        extra = ""
        if "parity_top3" in m:
            extra = (f" | 奇偶Top3 {'+'.join(f'{k}({par[k]/T*100:.1f}%)' for k in m['parity_top3'])}"
                     f"覆盖{m['parity_coverage_top3']*100:.0f}% | "
                     f"大小Top3 {'+'.join(f'{k}({siz[k]/T*100:.1f}%)' for k in m['size_top3'])}"
                     f"覆盖{m['size_coverage_top3']*100:.0f}% | "
                     f"连号有={m['consecutive_rate']*100:.1f}% | 重号1-2个={m['repeat_rate_1_2']*100:.1f}%")
        one = (f"📊 分布锁口径=全史 {T} 期 {m['period_range'][0]}~{m['period_range'][1]} | "
               f"候选空间排除率实测(阈值≤5%定硬锁): "
               f"🟢硬锁 {hard_str} → 空间级联合合规率 {joint*100:.2f}%(排除 {(1-joint)*100:.2f}%) | "
               f"🟡评分项(只排序不淘汰) {score_str}{extra} | "
               f"和值μ={m['sum_mean']} σ={m['sum_std']} | 跨度候选空间μ±2σ=[{span_lo},{span_hi}](μ={spmu:.1f} σ={spsd:.1f})"
               + (f" | AC值μ={m['ac_mean']}" if "ac_mean" in m else ""))
        print(f"\n--- {cfg['label']} 单行块(喂 workflow.js prompt) ---\n{one}")
        if "back_overlap" in m:
            print(f"后区: 和值μ={m['back_sum']['mean']} σ={m['back_sum']['std']}→1σ{m['back_sum']['range_1sigma']}, "
                  f"奇偶{'+'.join(f'{k}({v/T*100:.1f}%)' for k,v in m['back_parity'])}, "
                  f"与上期重叠≤1={m['back_overlap']['le1']*100:.1f}%(硬约束)")
        if "back_sum" in m and "back_overlap" not in m:
            print(f"副区: 和值μ={m['back_sum']['mean']} σ={m['back_sum']['std']}→1σ{m['back_sum']['range_1sigma']}")


if __name__ == "__main__":
    main()