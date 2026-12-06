---
name: 同步彩票数据
description: 同步最新彩票开奖数据到本地CSV。当用户说"同步数据"、"更新开奖"、"拉最新开奖"、"sync lottery"、"数据最新吗"、"补全开奖数据"时使用。
---

# 同步彩票开奖数据

从官方源拉取缺失期号，更新 `data/processed/*.csv`、`data/raw/` 备份与 manifest。

## 执行

```bash
# 全量同步（5 个彩种，纯 urllib，不依赖浏览器）
python scripts/sync_all_official.py

# 单彩种
python scripts/sync_all_official.py --type SSQ    # 双色球
python scripts/sync_all_official.py --type DLT    # 大乐透
python scripts/sync_all_official.py --type KL8    # 快乐八
python scripts/sync_all_official.py --type PL5    # 排列5
python scripts/sync_all_official.py --type QXC    # 七星彩
```

> Windows 上 `python` 可能命中 Microsoft Store 空壳并报 `Python was not found`，
> 用 `where python` 找真实解释器（如 `%LOCALAPPDATA%\Python\bin\python.exe`）。
> 控制台默认 GBK，脚本输出含 emoji，需 `PYTHONIOENCODING=utf-8`。

## 同步源

| 彩种 | 来源 | 方式 |
|------|------|------|
| 双色球 SSQ / 快乐八 KL8 | 福彩 cwl.gov.cn API | `findDrawNotice?pageNo=&pageSize=` |
| 大乐透 DLT / 排列5 PL5 / 七星彩 QXC | 体彩 sporttery.cn API | `getHistoryPageListV1.qry?gameNo=` |

`gameNo`：DLT=85、PL5=350133、QXC=04。cwl 的 `issueCount` 参数在无浏览器环境下返回 404，必须用 `pageNo`+`pageSize`。

## 期号口径

| 彩种 | 格式 | 例 |
|------|------|-----|
| SSQ / DLT / KL8 / PL5 | 7 位 YYYYDDD | `2026139` |
| QXC | 5 位 YYNNN，**保留前导零** | `04101`、`26139` |

`normalize_pid()` 负责规范化（PL5 历史曾混用 4 位 / 5 位 / 7 位，统一为 7 位）。排序与去重一律用 `int` 比较——字符串比较会把 `20100` 排到 `26139` 之后、把 `04101` 判错。

## 输出

- `data/processed/<type>_draws.csv` 追加缺失期号（**只增不改已有行**）
- `data/raw/<type>_official_sync_<timestamp>.json` 原始备份
- `data/processed/manifest.json` 更新行数与最新期号
- 打印新增期号明细

## 相关脚本

| 脚本 | 用途 |
|------|------|
| `scripts/sync_all_official.py` | 增量同步，补最新缺失期号 |
| `scripts/verify_lottery_data.py` | 官方源**全量**逐期交叉验证，输出不一致清单与本地缺口 |
| `scripts/backfill_qxc_history.py` | 七星彩早期历史回填（`--dry-run` 先看缺口不动盘） |

`verify_lottery_data.py` 报「本地缺失(官方有)」时，说明是历史回填而非增量同步的活。

## 历史备注

原 5 个 `_sync_*_gap.py`（Playwright 抓 zhcw.com）已于 2026-08-22 被 `sync_all_official.py` 取代，2026-12-06 删除。zhcw.com 这条独立第二源随之退役；现在的交叉验证走 `verify_lottery_data.py` 对官方 API。