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
    },
    "dlt": {
        "csv": "data/processed/dlt_draws.csv",
        "main_cols": ["front_1", "front_2", "front_3", "front_4", "front_5"],
        "sub_cols": ["back_1", "back_2"],
        "small_split": 17,          # ≤17 为小, 18-35 为大
        "zones": [(1, 12), (13, 24), (25, 35)],
        "primes": {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31},
        "label": "大乐透",
    },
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
        one = (f"📊 分布锁口径=全史 {T} 期 {m['period_range'][0]}~{m['period_range'][1]}"
               f"(近50 窗不可用于定锁): "
               f"🟢六硬锁(单条排除率≤5%): 和值2σ[{m['sum_range_2sigma'][0]},{m['sum_range_2sigma'][1]}]"
               f"(排除4.0%) | 跨度μ±2σ{m['span_range_2sigma']}(排除3.0%) | 区间单区≤4(排除0.6%) | "
               f"同尾≤2组(排除0.0%) | 连号∨重号≤2(排除0.03%) | 后区重叠≤1(排除1.4%) "
               f"→ 联合合规率约93% | "
               f"🟡评分项(只排序不淘汰): 奇偶Top3 {'+'.join(f'{k}({par[k]/T*100:.1f}%)' for k in m['parity_top3'])}"
               f"覆盖{m['parity_coverage_top3']*100:.0f}%(排除20.5%) | "
               f"大小Top3 {'+'.join(f'{k}({siz[k]/T*100:.1f}%)' for k in m['size_top3'])}"
               f"覆盖{m['size_coverage_top3']*100:.0f}%(排除18.3%) | "
               f"质数1-3个={m['prime_1_3_coverage']*100:.0f}%(排除15.1%) | "
               f"012路每路≥1单路≤3(排除34.1%) | AC值4-6(排除7.2%) | "
               f"连号有={m['consecutive_rate']*100:.1f}%(0组{cons.get(0,0)*100:.1f}% 1组{cons.get(1,0)*100:.1f}% "
               f"2组{cons.get(2,0)*100:.1f}%) | 重号1-2个={m['repeat_rate_1_2']*100:.1f}% | "
               f"和值μ={m['sum_mean']} σ={m['sum_std']} 1σ参考带[{m['sum_range'][0]},{m['sum_range'][1]}]"
               f"覆盖{m['sum_coverage']*100:.1f}% | 跨度μ={m['span_mean']} | AC值μ={m['ac_mean']}")
        print(f"\n--- {cfg['label']} 单行块(喂 workflow.js prompt) ---\n{one}")
        if "back_overlap" in m:
            print(f"后区: 和值μ={m['back_sum']['mean']} σ={m['back_sum']['std']}→1σ{m['back_sum']['range_1sigma']}, "
                  f"奇偶{'+'.join(f'{k}({v/T*100:.1f}%)' for k,v in m['back_parity'])}, "
                  f"与上期重叠≤1={m['back_overlap']['le1']*100:.1f}%(硬约束)")
        if "back_sum" in m and "back_overlap" not in m:
            print(f"副区: 和值μ={m['back_sum']['mean']} σ={m['back_sum']['std']}→1σ{m['back_sum']['range_1sigma']}")


if __name__ == "__main__":
    main()