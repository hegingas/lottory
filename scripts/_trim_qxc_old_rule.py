#!/usr/bin/env python3
"""一次性: 裁掉七星彩旧规则期(后区 special 0–9), processed CSV 只留新规则期。

背景: 旧规则期(2497 期, 占 73%)的后区 10–14 结构性不可开出, 混在新规则期里做
频率/遗漏/深冻统计会造出 5 倍断崖的假「冷号」。用户决定 processed 只留新版。

安全约定(AGENTS.md「data/raw 不可覆盖唯一原件」):
  1. 先整份备份到 data/raw/qxc_draws_pre_era_trim_<ts>.csv, 记 sha256
  2. 裁完逐条校验: 期号单调/唯一、前区 0–9、后区 0–14
  3. manifest 落账: rows_out / period_id_min / note / supplement.era_trim_*
  4. git 已追踪该 CSV, 另有版本兜底

裁掉后 backfill_qxc_history.py 必须带 era 闸, 否则下次跑会把 2496 期旧数据灌回来。

用法: python scripts/_trim_qxc_old_rule.py [--dry-run]
"""

import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backfill_qxc_history import RULE_CHANGE_PID   # 单一事实源: 20101

sys.stdout.reconfigure(encoding="utf-8")
BJT = timezone(timedelta(hours=8))
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(BASE)

CSV_PATH = "data/processed/qxc_draws.csv"
RAW_DIR = "data/raw"
MANIFEST_PATH = "data/processed/manifest.json"
FIELDS = ["lottery_type", "period_id", "d1", "d2", "d3", "d4", "d5", "d6", "special"]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description="裁掉七星彩旧规则期")
    ap.add_argument("--dry-run", action="store_true", help="只报告, 不写盘")
    args = ap.parse_args()

    ts = datetime.now(BJT).strftime("%Y%m%d_%H%M%S")
    with open(CSV_PATH, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            sys.exit(f"❌ 表头不符: {reader.fieldnames}")
        rows = list(reader)

    print(f"📅 裁剪时间: {datetime.now(BJT).strftime('%Y-%m-%d %H:%M:%S')} BJT")
    print(f"  era 分界: period_id >= {RULE_CHANGE_PID} (首个 special>9 的期)")
    print(f"  当前: {len(rows)} 期, {rows[0]['period_id']} ~ {rows[-1]['period_id']}")

    keep = [r for r in rows if int(r["period_id"]) >= RULE_CHANGE_PID]
    drop = [r for r in rows if int(r["period_id"]) < RULE_CHANGE_PID]
    print(f"  保留(新规则): {len(keep)} 期  {keep[0]['period_id']} ~ {keep[-1]['period_id']}")
    print(f"  裁掉(旧规则): {len(drop)} 期  {drop[0]['period_id']} ~ {drop[-1]['period_id']}")

    if not drop:
        print("  ✅ 已无旧规则期, 无需裁剪")
        return
    if args.dry_run:
        print("  [dry-run] 未写盘")
        return

    # ── 1. 备份唯一原件 ──
    os.makedirs(RAW_DIR, exist_ok=True)
    backup = os.path.join(RAW_DIR, f"qxc_draws_pre_era_trim_{ts}.csv")
    with open(CSV_PATH, "rb") as src, open(backup, "wb") as dst:
        dst.write(src.read())
    b_sha = sha256(backup)
    b_rows = sum(1 for _ in open(backup, encoding="utf-8")) - 1
    print(f"\n💾 备份: {backup}")
    print(f"   {b_rows} 期  sha256={b_sha[:16]}...")
    if b_rows != len(rows):
        sys.exit(f"❌ 备份行数不符: {b_rows} vs {len(rows)}")

    # ── 2. 裁剪后逐条校验 ──
    pids = [int(r["period_id"]) for r in keep]
    assert pids == sorted(pids), "期号非单调递增"
    assert len(set(pids)) == len(pids), "期号有重复"
    for r in keep:
        for i in range(1, 7):
            assert 0 <= int(r[f"d{i}"]) <= 9, f"前区越界 {r['period_id']} d{i}={r[f'd{i}']}"
        assert 0 <= int(r["special"]) <= 14, f"后区越界 {r['period_id']}={r['special']}"
    assert all(int(r["special"]) <= 9 for r in drop), "旧规则桶混入 special>9"
    print(f"✅ 校验通过: 单调递增 / 无重复 / 前区0–9 / 后区0–14 / 旧桶全 ≤9")

    # ── 3. 写回(保持 LF + 原字段序) ──
    tmp = CSV_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(keep)
    os.replace(tmp, CSV_PATH)
    n_sha = sha256(CSV_PATH)
    print(f"✍️ 写回: {CSV_PATH}  {len(keep)} 期  sha256={n_sha[:16]}...")

    # ── 4. manifest 落账 ──
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)
    block = next(o for o in manifest["outputs"] if o["lottery_type"] == "qxc")
    block["rows_out"] = len(keep)
    block["period_id_min"] = keep[0]["period_id"]
    block["period_id_max"] = keep[-1]["period_id"]
    block["generated_at"] = datetime.now(BJT).isoformat()
    block["note"] = ("体彩官方源 webapi.sporttery.cn/gameNo=04; 期号 5 位 YYNNN(保留前导零); "
                     "字段: 前区 6 位(d1–d6, 0–9) + 后区 1 位(special, 0–14); "
                     f"仅存新规则期(period_id >= {RULE_CHANGE_PID}); "
                     f"旧规则期 {len(drop)} 期已裁, 整份备份在 {backup}")
    block.setdefault("supplement", {})["era_trim_" + ts.split("_")[0]] = {
        "rows_removed": len(drop),
        "rows_remaining": len(keep),
        "removed_range": [drop[0]["period_id"], drop[-1]["period_id"]],
        "rule_change_pid": RULE_CHANGE_PID,
        "reason": "旧规则期后区 10–14 结构性不可开出, 混入会造出假冷号断崖; 用户决定 processed 只留新版",
        "backup_csv": backup,
        "backup_sha256": b_sha,
        "recover": f"cp {backup} {CSV_PATH}  (或 git checkout HEAD -- {CSV_PATH} 回滚到裁剪前)",
    }
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"📋 manifest 已落账: era_trim_{ts.split('_')[0]}")

    print(f"\n✅ 完成! {len(rows)} → {len(keep)} 期 (裁掉 {len(drop)} 期旧规则)")
    print(f"   回滚: cp {backup} {CSV_PATH}")


if __name__ == "__main__":
    main()