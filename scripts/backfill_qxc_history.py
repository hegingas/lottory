#!/usr/bin/env python3
"""七星彩历史回填 —— 体彩官方源拉全量, 补齐 processed CSV 中「官方有、本地无」的新规则期。

背景: 2026-05-01 曾裁掉 period_id < 20100 的全部行, 本脚本先把那笔历史补回来;
2026-12-08 又按用户决定裁掉全部旧规则期(_trim_qxc_old_rule.py, 备份在 data/raw/),
processed 自此**只存新规则期**。所以下面带 era 闸: 旧规则期一律跳过不回填,
否则一次运行就把 2497 期旧数据灌回来, 把裁剪成果冲掉。

期号口径: 本地 5 位 YYNNN (`04101` = 2004 年第 101 期), 与 verify 的 norm_pid 一致。
规则口径: 2020 年第 101 期(period_id 20101)起后区 special 值域 0–14; 此前为 0–9。
主区 6 位(0–9)两期口径一致, 不受 era 影响。

用法:
  python scripts/backfill_qxc_history.py [--dry-run]
"""

import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# era 分界常数以 verify_lottery_data.QXC_ERA_PID 为单一事实源, 别在这儿再写一份
from verify_lottery_data import fetch_stc, QXC_ERA_PID

sys.stdout.reconfigure(encoding="utf-8")
BJT = timezone(timedelta(hours=8))
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)

CSV_PATH = "data/processed/qxc_draws.csv"
RAW_DIR = "data/raw"
MANIFEST_PATH = "data/processed/manifest.json"
FIELDNAMES = ["lottery_type", "period_id", "d1", "d2", "d3", "d4", "d5", "d6", "special"]
# 后区 special 从 0–9 扩到 0–14 的分界期(别名, 真值见 verify_lottery_data.QXC_ERA_PID)
RULE_CHANGE_PID = QXC_ERA_PID


def load_local():
    with open(CSV_PATH, encoding="utf-8") as f:
        return {r["period_id"]: r for r in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser(description="七星彩早期历史回填")
    ap.add_argument("--dry-run", action="store_true", help="只报告缺口, 不写盘")
    args = ap.parse_args()

    local = load_local()
    print(f"📅 回填时间: {datetime.now(BJT).strftime('%Y-%m-%d %H:%M:%S')} BJT")
    print(f"  本地已有: {len(local)} 期, {min(local)} ~ {max(local)}")

    official = fetch_stc("04")
    print(f"  官方源:   {len(official)} 期, "
          f"{min(official)[2:]} ~ {max(official)[2:]}")

    missing = {}
    skipped_old = 0
    for pid7, res in official.items():
        pid5 = pid7[2:]                      # 2004101 -> 04101
        if len(pid5) != 5 or pid5 in local:
            continue
        # era 闸: processed 只存新规则期(_trim_qxc_old_rule.py 裁掉了旧规则期)。
        # 没这道闸, 本脚本会把「官方有、本地无」的旧规则期整批灌回来。
        if int(pid5) < RULE_CHANGE_PID:
            skipped_old += 1
            continue
        missing[pid5] = res

    if skipped_old:
        print(f"  🚧 era 闸: 跳过 {skipped_old} 期旧规则期(period_id < {RULE_CHANGE_PID}), "
              f"processed 只存新规则期")

    if not missing:
        print("  ✅ 无新规则缺口, 已是官方全量(新规则口径)")
        return

    # ── 校验官方号码 ──
    bad = []
    rows = []
    for pid5 in sorted(missing, key=int):
        res = missing[pid5]
        if len(res) != 7:
            bad.append((pid5, f"号码个数={len(res)}"))
            continue
        d = res[:6]
        special = res[6]
        if any(not (0 <= int(x) <= 9) for x in d):
            bad.append((pid5, f"前区越界: {res}"))
            continue
        if not (0 <= int(special) <= 14):
            bad.append((pid5, f"后区越界: {special}"))
            continue
        rows.append({"lottery_type": "qxc", "period_id": pid5,
                     **{f"d{i+1}": d[i] for i in range(6)}, "special": special})

    if bad:
        print(f"  ⚠ {len(bad)} 期校验不通过, 跳过: {bad[:5]}")

    lo, hi = min(missing, key=int), max(missing, key=int)
    print(f"  缺口(新规则期): {len(rows)} 期, 范围 {lo} ~ {hi}")

    # 期号集合比对(YYNNN 每年重置, 不能用整数差判空洞)。
    # 口径必须是「官方新规则期」——旧规则期已被 era 闸跳过、也被 processed 裁掉。
    merged_pids = set(local) | {r["period_id"] for r in rows}
    official_pids = {k[2:] for k in official if int(k[2:]) >= RULE_CHANGE_PID}
    if merged_pids == official_pids:
        print(f"  ✅ 回填后与官方源新规则期集合完全一致({len(official_pids)} 期)")
    else:
        print(f"  ⚠ 集合不一致: 本地多出 {sorted(merged_pids - official_pids)[:5]}, "
              f"官方多出 {sorted(official_pids - merged_pids)[:5]}")

    if args.dry_run:
        print("\n  --dry-run: 未写盘")
        return

    # ── raw 备份(回填前快照) ──
    ts = datetime.now(BJT).strftime("%Y%m%d_%H%M%S")
    raw_csv = os.path.join(RAW_DIR, f"qxc_draws_pre_backfill_{ts}.csv")
    with open(CSV_PATH, "rb") as src, open(raw_csv, "wb") as dst:
        dst.write(src.read())
    raw_json = os.path.join(RAW_DIR, f"qxc_backfill_{ts}.json")
    with open(raw_json, "w", encoding="utf-8") as f:
        json.dump({"backfilled_at": datetime.now(BJT).isoformat(),
                   "source": "webapi.sporttery.cn gameNo=04",
                   "rows_added": len(rows),
                   "period_range": [lo, hi],
                   "draws": rows}, f, ensure_ascii=False, indent=2)
    print(f"\n  raw 备份: {raw_csv}")
    print(f"  raw 明细: {raw_json}")

    # ── 合并写盘(只增不改) ──
    merged = list(local.values()) + rows
    merged.sort(key=lambda r: int(r["period_id"]))
    dupes = len(merged) - len({r["period_id"] for r in merged})
    if dupes:
        print(f"  ⚠ 期号重复 {dupes} 个")

    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDNAMES, lineterminator="\n")
        w.writeheader()
        w.writerows(merged)

    with open(CSV_PATH, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    print(f"  CSV 写入完成, 总行数: {len(merged)}, SHA256: {sha[:16]}...")

    pids = [int(r["period_id"]) for r in merged]
    if all(pids[i] > pids[i - 1] for i in range(1, len(pids))):
        print("  ✅ 期号严格递增")
    else:
        print("  ⚠ 期号排序异常")

    # ── manifest ──
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)
    for block in manifest.get("outputs", []):
        if block.get("lottery_type") != "qxc":
            continue
        block["rows_out"] = len(merged)
        block["period_id_min"] = merged[0]["period_id"]
        block["period_id_max"] = merged[-1]["period_id"]
        block["generated_at"] = datetime.now(BJT).isoformat()
        block["source"] = "official_sporttery_backfill"
        block["note"] = ("体彩官方源 webapi.sporttery.cn/gameNo=04; "
                         "字段口径: 前区 6 位(d1–d6, 0–9) + 后区 1 位(special, 0–14); "
                         "期号为 5 位 YYNNN(保留前导零); "
                         f"仅存新规则期(period_id >= {RULE_CHANGE_PID}), "
                         "旧规则期由 _trim_qxc_old_rule.py 裁掉、整份备份在 data/raw/")
        block.setdefault("supplement", {})["official_backfill_" + ts.split("_")[0]] = {
            "rows_added": len(rows),
            "period_ids": [lo, hi],
            "old_rule_skipped": skipped_old,
            "source_note": ("webapi.sporttery.cn gameNo=04 全量拉取, 补新规则缺口; "
                            "era 闸跳过旧规则期 "
                            f"{skipped_old} 期(processed 只存新规则期)"),
            "official_verify": "来源即官方源, 与 verify_lottery_data.py 逐期交叉核对",
        }
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("  manifest 已更新")

    print(f"\n📋 回填样例(最早 3 期 / 最晚 3 期, 均为新规则期):")
    for r in rows[:3] + rows[-3:]:
        nums = " ".join(r[f"d{i+1}"] for i in range(6))
        print(f"  {r['period_id']} [新规则] {nums} + {r['special']}")

    print(f"\n✅ 七星彩回填完成! +{len(rows)} 期, "
          f"{merged[0]['period_id']} ~ {merged[-1]['period_id']}, 共 {len(merged)} 期")


if __name__ == "__main__":
    main()