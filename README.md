# 彩票选号 · Dynamic Workflow

基于 Claude Code Workflow 的**大乐透、双色球、快乐八、排列5、七星彩**选号项目。每个彩种由多人委员会对抗验证 Workflow 驱动，独立提名 → 互审交锋 → 收敛裁定，输出一注推荐号码。

## 重要说明

彩票开奖具有随机性，仓库内任何统计、预测或组合方案**均不构成投资建议或中奖保证**，仅供学习与娱乐用途。

## 快速开始

在 Claude Code 中直接对话：

- **选大乐透** → 自动触发 `daletou-picker` Skill（五人委员会 Workflow）
- **选双色球** → `shuangseqiu-picker`（五人委员会 Workflow）
- **选快乐八** → `kuaileba-picker`（四人委员会 Workflow）
- **选排列5** → `pailie5-picker`（四人委员会按位 Workflow）
- **选七星彩** → `qixingcai-picker`（四人委员会按位 Workflow）

或使用 Skill 工具显式调用：

```
/daletou-picker
/shuangseqiu-picker
/kuaileba-picker
/pailie5-picker
/qixingcai-picker
```

## 数据管线

`data/processed/*.csv` 的完整生命周期：

| 脚本 | 作用 |
|------|------|
| `scripts/sync_all_official.py [--type ALL\|SSQ\|DLT\|KL8\|PL5\|QXC]` | **增量同步**：官方 API 拉最新开奖补缺失期号，只增不改已有行 |
| `scripts/verify_lottery_data.py [--type ...]` | **交叉验证**：官方源全量逐期逐字段对比，输出不一致清单 + 本地缺口。报「本地缺失(官方有)」说明该走回填，不是同步 |
| `scripts/backfill_qxc_history.py [--dry-run]` | **历史回填**：七星彩 2020 前旧版 2496 期（2026-12-06 已执行，927 → 3423 期） |
| `dashboard/preprocess.py` | **面板生成**：CSV → `dashboard/data/*.json` + `data.js`，走势图数据源 |

同步源：福彩 cwl.gov.cn API（SSQ/KL8）、体彩 sporttery.cn API（DLT `gameNo=85` / PL5 `350133` / QXC `04`）。纯 urllib 实现，不依赖浏览器。

### 赛后复盘

| 脚本 | 作用 |
|------|------|
| `scripts/post_draw.py <彩种> [期号]` | 单期复盘：结构快照 + 合规度评分 + 预测**覆盖数**（命中数≠奖级） |
| `scripts/score_predictions.py` | 全量结算：逐注映射到奖级与固定奖金，并对照理论中奖率与期望注数 |

### 期号与规则口径

- 期号：SSQ/DLT/KL8/PL5 用 7 位 YYYYDDD；**QXC 用 5 位 YYNNN 且保留前导零**（`04101` = 2004 年第 101 期）。排序与去重一律 `int` 比较，字符串比较会排错
- **七星彩规则分界**：`period_id < 20101` 为旧版（后区 `special` 值域 0–9），`>= 20101` 为 2020 年新版「前 6 位 + 后区 0–14」。分界是**实测**的——20101 = 2020 年第 101 期，是首个 `special>9` 的期，20100 的 special=7 仍属旧规则。常数单一事实源 = `scripts/verify_lottery_data.py` 的 `QXC_ERA_PID`（`backfill` / `_trim` 共用，别在别处再写一份）。**processed CSV 只存新规则期**（裁剪后剩 927 期，期号随同步继续增长），旧规则期已裁、备份在 `data/raw/`——否则 10–14 五格在 73% 历史里结构性不存在，面板会画出 5 倍断崖的假「冷号」。见 `dashboard/preprocess.py` 的 `sub_era_from` 与 `CLAUDE.md` 数据约定

## 开奖模拟器

`scripts/simulate_lottery.py` — 每期机选 N 注 + 随机开奖，统计各奖级中奖情况并与理论概率对照（验证随机性与返奖率口径）：

```bash
python scripts/simulate_lottery.py                      # 全部彩种 × 100 万期 × 每期 5 注（约 1 分钟）
python scripts/simulate_lottery.py --type SSQ           # 只模拟双色球
python scripts/simulate_lottery.py --rounds 10000       # 改期数
python scripts/simulate_lottery.py --per-draw 10        # 每期机选 10 注
python scripts/simulate_lottery.py --seed 42 --show 3   # 固定种子 + 展示前 3 期开奖明细
python scripts/simulate_lottery.py --ssq-fuyun          # 双色球「特别规定」执行期（福运奖 3+0 生效，5 元）
python scripts/simulate_lottery.py --dlt-bigpool        # 大乐透奖池≥8 亿元档（固定奖升级 5000→6666 等）
python scripts/simulate_lottery.py --backend gpu        # 计算后端: auto/gpu/numpy/python(默认 auto 自动检测)
```

计算后端（100 万期 × 5 彩种全量耗时）：

| 后端 | 耗时 | 说明 |
|------|------|------|
| GPU（CuPy + RTX 5090） | ~1.2 秒 | 批量向量化 + one-hot 匹配,需 `pip install cupy-cuda12x[ctk]` |
| NumPy | ~13 秒 | 同为向量化,无需 GPU |
| 纯 Python | ~74 秒 | 逐期循环,零依赖兜底 |

每个命中条件独立成行输出注数（如双色球「四等奖 5+0」「四等奖 4+1」分开统计），并对照理论概率。规则口径为官方现行版本：双色球 2026 新规（福运奖：奖池≥15 亿启动、<3 亿停止，默认不执行）；大乐透 2026 新规（9 级合并为 7 级，奖池≥8 亿固定奖自动升级）；快乐八选十含「中 0 个回本 2 元」；七星彩为 2020-10 新版「前 6 位 + 后区 0-14」按位匹配。模拟结果仅用于概率验证，与真实开奖相互独立。

## 历史数据回测（GPU 向量化）

`scripts/backtest_all.py`（五彩种全量回测，深冻/热冷/结构分层验证）与 `scripts/backtest_funnel.py`（双色球漏斗方案对比）均支持 GPU 加速，全量回测约 1 秒完成：

```bash
python scripts/backtest_all.py              # 五彩种全量回测(auto: GPU→NumPy)
python scripts/backtest_all.py --backend gpu
python scripts/backtest_funnel.py           # 双色球 300 期漏斗回测
```

实现方式：全量历史一次性构造成计数矩阵，前缀累积一次性算出所有期的当前遗漏/历史最大遗漏/窗口频率（公共模块 `scripts/vec_utils.py`）。GPU 与 NumPy 后端输出逐字节一致。

回测方法论（v2，消除乐观偏差）：
- 数据三分离：训练 100 期 → 验证 100 期（只用于选参数）→ 测试集（只报告一次，不选参）
- 深冻误杀率 / 热冷区分度对照随机基线 + 正态近似显著性检验（z/p 值）
- 结构约束对照解析随机理论分布（连号/重号/奇偶/大小/和值）
- 快乐八随机基线按每期开出 20 个计算；funnel 方案 B 按 10 码候选池对比 10/33 基线

修正后结论（2026-12-06 复跑，主/副区分层基线）：
- **深冻在全部 5 个彩种均无显著信号**：SSQ 13.2% vs 12.0%（p=0.98）、DLT 15.4% vs 14.8%（p=0.75）、KL8 26.7% vs 25.0%（p=0.94）、PL5 39.2% vs 41.0%（p=0.29）、QXC 17.4% vs 16.1%（p=0.90）。
- 此前 QXC“12.4% vs 随机 28%，p≈1e-14”是把按位彩种主区/副区不同出现概率混成一个 p0 造成的假信号，PL5 同理；`backtest_all.py` 已改为按主/副区分别计算期望与方差。
- **遗漏史预热掩码**（2026-12-06 新增）：号码格首次出现之前，`cg`/`mg` 只是期序号本身，判深冻会把它误当成「冻了很久的号」。七星彩回填 2020 前旧版后暴露此问题——后区 10–14 五格在旧规则期结构性不可开出，却被长期判为深冻，制造出 0.8% vs 7.1%（p≈8e-164）的假显著；`freeze_stats` 现用 `ever_seen` 掩码排除尚未出现过的格，QXC 回到 ns。其余四彩种各格早期即全部出现，掩码只影响 SSQ 4 个格·期，结论不变。
- 热/冷与统计打分与随机无显著差异；结构约束观测分布与随机理论吻合，仅形态合规参考，不改变中奖概率。

## 全量技术指标回测（18 指标 × 5 彩种）

`scripts/backtest_indicators.py` — 15 期滚动窗口，号码级 12 指标（近15期频率/当前遗漏/遗漏比/历史最大遗漏/平均遗漏/上期重号/上期邻号/奇偶/大小/质合/012路/区间）+ 期级 6 指标（和值/跨度/奇偶形态/大小形态/连号/重号），全部分组对照随机基线 + z 检验，GPU 默认，~1 秒跑完。

结论（含数据质量发现）：
- 全部 ~200 个检验中，候选显著项经「未来泄漏修复 + 时间稳定性 + 号码频率均匀性」三重过滤后**无一存活**——所有技术指标无预测力，与独立随机理论一致
- 七星彩回填后冒出一个新候选项「历史最大遗漏」（≤10 组 47.78% vs 11–20 组 46.50%，+2.23σ p=0.026），但**时间稳定性检验不通过**：前半段 +1.84σ（p=0.065）、后半段 +0.89σ（p=0.37），两半均 ns，且高低组方向与回填前相反 → 判为合并样本造成的聚合假象，仍无一存活
- **重大发现：大乐透早期开奖数据存在严重号码偏差**（前 1/3 期 29 号 +44.6%、33 号 +56.2%、16 号 −35.6%），后期回归正常；排列5 也有轻微不均匀（4 号 +5.2%）。该偏差曾让"历史最大遗漏/平均遗漏"指标出现 p<1e-7 的假信号，偏差回归后全部消失
- 双色球/快乐八/七星彩号码频率均匀性检验通过

数据交叉验证（2026-08-09，`scripts/verify_lottery_data.py` 可复跑）：
- 官方源全量核对：福彩 cwl.gov.cn API（SSQ/KL8）、体彩 sporttery.cn API（DLT gameNo=85 / PL5 gameNo=350133 / QXC gameNo=04），与本地 CSV 逐期逐字段对比，修复后 **SSQ 2048 期 / KL8 2031 期 / DLT 2907 期 / PL5 7685 期全部一致，0 不一致**
- 修复记录（manifest 已登记，修复前快照存 `data/raw/*_pre_official_fix_*.csv`）：KL8 279 期号码错误（2021~2025，每期差 1~4 个号，已抽查官方公告仲裁）；PL5 1 期（2019054）；QXC 3 期（2023142/2024102/2025100）；DLT 6 期（07034/07035/07043/07044/07052/07053，经 500.com + 当期新闻双重仲裁）
- 补全缺失：KL8 16 期（含 2020 上市首月）、SSQ/DLT 最新 2 期、PL5 最新 11 期
- 七星彩 era 处理（两步，2026-12-08 定稿）：① 2026-12-06 `scripts/backfill_qxc_history.py` 从体彩官方源全量回填旧版 2496 期（927 → 3423 期，期号 `04101`~`26139`）；② 2026-12-08 决定 processed **只留新规则期**，`scripts/_trim_qxc_old_rule.py` 裁掉旧规则期 2497 期（3424 → 927 期，`20101`~`26140`），整份备份在 `data/raw/qxc_draws_pre_era_trim_*.csv`。旧版后区 0–9、新版「前 6 位 + 后区 0–14」；旧规则期里 10–14 结构性不可开出，混入会造出假「冷号」断崖（回测侧曾因此测出 p=8e-164 的假显著），主区 6 位（0–9）两期口径一致不受影响
- **大乐透早期（2007~2011）29/33/35 号偏多、16 号偏少的偏差经双独立源 + 当期新闻确认是真实开奖特征（疑为早期开奖机/球组物理偏差），并非本地数据错误；数据修复后全部回测结论不变**

## Workflow 架构

```
Skill 触发
  └─→ Workflow 脚本
        ├─ Phase 1: 数据准备（读取 CSV，提取统计上下文）
        ├─ Phase 2: 并行独立提名（4-5 个 Agent 各自分析选号）
        ├─ Phase 3: 对抗验证循环（最多 5 轮，互审 → 自证 → 收敛检查）
        │    ├─ 收敛（≥3 共识）→ 进入裁定
        │    └─ 未收敛 → 加权投票 + 最终陈述 → 强制裁定
        └─ Phase 4: 首席裁定（Opus，综合辩论记录输出最终一注）
```

## 委员会成员

| 委员 | 方法论 | 彩种覆盖 |
|------|--------|----------|
| 🏹 趋势猎手 | 四窗口频率曲线，判定号码趋势方向 | 全部 |
| ⚖️ 遗漏判官 | 盯遗漏和历史极值，超跌回补信号 | 全部 |
| 🏗️ 结构大师 | 奇偶/大小/和值框架，结构合理性至上 | 全部 |
| 🔍 形态侦探 | 连号/重号/区间形态，瑕疵零容忍 | 大乐透、双色球 |
| 🎲 博弈鬼才 | 反共识选号，回避过热号和大众心理号 | 全部 |

## 彩种规则

| 彩种 | 主区 | 副区 | 约束 |
|------|------|------|------|
| 大乐透 | 前区 5 枚，01–35 | 后区 2 枚，01–12 | 连号 + 上期重叠 1-2 |
| 双色球 | 红球 6 枚，01–33 | 蓝球 1 枚，01–16 | 连号 + 上期重叠 1-2 |
| 快乐八 | 选十 10 码，01–80 | — | 十码段均衡分布 |
| 排列5 | 5 位数字，0–9 | — | 按位独立，允许重复 |
| 七星彩 | 前区 6 位，0–9 | 后区 1 位，0–14 | 按位独立，允许重复 |

## 仓库结构

```
├── .claude/
│   ├── skills/          # 8 个 Skill：5 个 picker + sync-lottery + post-draw + backtest-funnel
│   └── agents/          # 5 个对抗审查员 Agent
├── .github/workflows/ci.yml
├── config/funnel_params.json   # 双色球漏斗参数（回测用）
├── dashboard/           # 走势图前端：index.html + js/ + preprocess.py（数据管线）
├── data/
│   ├── processed/       # 规范化 CSV 主数据 + manifest.json + schema.json
│   ├── predictions/     # 预测归档 CSV（每期推荐号码，由 workflow 终裁写入）
│   └── raw/             # 原始抓取/回填存档（不可覆盖唯一原件）
├── history/             # 历史预测与委员会辩论日志
├── scripts/             # 数据管线 / 回测 / 模拟器 / 复盘脚本
├── CLAUDE.md            # 项目规则
└── README.md
```

> 曾同仓存放的 PCIe Host 行为模型子项目（`model/` + `docs/pcie-host-model/`，SystemC TLM-2.0）
> 与彩票选号无关，2026-12-06 移除；历史仍在 git 里，需要时 `git log --all --oneline -- model/` 可找回。

## 数据

历史开奖数据位于 `data/processed/`，CSV 格式，不含开奖日期列（期号格式见上文「期号与规则口径」）。截至 2026-12-06：

| 文件 | 彩种 | 号码列 | 期数 | 覆盖范围 |
|------|------|--------|-----:|----------|
| `ssq_draws.csv` | 双色球 | 红球 6 + 蓝球 1 | 3537 | 2003001 ~ 2026140 |
| `dlt_draws.csv` | 大乐透 | 前区 5 + 后区 2 | 2958 | 2007001 ~ 2026140 |
| `kl8_draws.csv` | 快乐八 | 开奖 20 码 | 2148 | 2020001 ~ 2026327 |
| `pl5_draws.csv` | 排列5 | d1–d5 | 7802 | 2004001 ~ 2026327 |
| `qxc_draws.csv` | 七星彩 | d1–d6 + special | 927 | 20101 ~ 26140 |

> **七星彩只存新规则期**（`period_id >= 20101`，后区 0–14）。旧规则期 2497 期
> （`04101`~`20100`，后区 0–9）由 `scripts/_trim_qxc_old_rule.py` 于 2026-12-08 裁掉，
> 整份备份在 `data/raw/qxc_draws_pre_era_trim_20261208_164426.csv`
> （sha256 记在 `manifest.supplement.era_trim_20261208`，回滚命令也记在那）。
> `backfill_qxc_history.py` 带 era 闸，不会把旧数据灌回来。

回滚裁剪：`cp data/raw/qxc_draws_pre_era_trim_20261208_164426.csv data/processed/qxc_draws.csv`

`data/predictions/` 存放每期推荐号码（复式池 + 3 注单式 + 胆码 + 逻辑摘要），由 picker workflow 终裁后经 `scripts/_archive_prediction.py` 归档，同期号已存在则跳过。预测是**按需生成**的，不是每期都有。

## 许可

仅供学习与娱乐用途。不构成投资建议或中奖保证。
