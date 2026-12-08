# AGENTS.md · 彩票选号项目（跨工具入口）

> **Qoder / zcode / workbuddy 等工具读这个文件。** Claude Code 另读 `CLAUDE.md`；
> 两者重叠处（数据约定、合规口径）内容一致，多工具差异见下文「多工具执行矩阵」。

## 这是什么

大乐透、双色球、快乐八、排列5、七星彩的选号仓库。每个彩种由一组「委员会对抗验证」流程
产出推荐号码：独立提名 → 互审交锋 → 收敛裁定，输出一注推荐。

## 合规与表述

- 彩票为随机游戏，历史统计**不能**保证未来结果；禁止「稳赚」「必中」「投资回报率」等误导表述
- 输出推荐组合时必须声明：娱乐目的、概率本质、过往统计仅供参考
- 不协助未成年人购彩；不协助规避监管或伪造开奖数据

## 多工具执行矩阵

| 工具 | Skill 发现路径 | 工作流执行方式 |
|------|----------------|----------------|
| Claude Code | `.claude/skills/*/SKILL.md` | `Workflow({scriptPath})`（原生 API） |
| Qoder | `.agents/skills/`——指向 `.claude/skills/` 的目录 junction，8 个 skill 全部注册 | 按 SKILL.md 阶段内联执行（无 Workflow API） |
| zcode / workbuddy | 各自的指令目录（通常也读 `AGENTS.md`） | 同上 |

> **Junction 说明**：`.agents/skills` 在本机是 Windows 目录链接（`mklink /J` →
> `.claude/skills`），Qoder 靠它发现这 8 个 skill。git 穿透链接把内容当普通文件
> 入库（与 `.claude/skills` 同 blob，对象库去重，不涨体积）。
> **代价**：没有链接的机器上两份是独立副本、可能漂移——编辑一律认 `.claude/skills`
> 为准；本机归一可重建链接：`cmd /c mklink /J .agents\skills .claude\skills`
> （目录已存在时先 `rmdir /s /q` 删掉再建）。

## 工作流的跨工具执行

5 个 picker 各有一份 `scripts/workflow.js`，用 Claude Code 的 Workflow API 写成。
无该 API 的工具按此映射执行：

| workflow.js 写法 | 等价动作 |
|---|---|
| `export const meta = { phases: [...] }` | 阶段清单（顶部 `meta`） |
| `phase('X')` | 进入阶段 X，打印进度标记 |
| `agent(prompt, {label, phase, model})` | 起一个子代理跑该 prompt，或内联推理；`model` 只是档位建议（`haiku` = 廉价档），缺省用当前模型即可 |
| `log('X')` | 打印进度 |
| `await agent(...)` 的返回值 | 填入下一层 prompt 的 `${...}` 占位 |

阶段顺序（以七星彩为例）：数据准备 → 四层漏斗 → 对抗验证（审查员并行、可收敛循环）
→ 终裁 → `scripts/_archive_prediction.py` 归档。

**对抗审查员**：5 个审查员定义在 `.claude/agents/*.md`（`trend-hunter` / `gap-judge` /
`struct-master` / `pattern-spy` / `game-theorist`）。frontmatter 的 `name`/`description`
是注册信息，**正文就是角色提示词**——没有注册这些 agent 类型的工具，直接读对应文件
把正文当作子代理的角色设定即可；frontmatter 里的 `model` / `tools` / `permissionMode`
是 Claude Code 运行时字段，其他工具忽略。

## 彩种与规则

| 彩种 | 主区 | 副区 | 玩法约束 |
|------|------|------|----------|
| 大乐透 | 前区 5 枚，01–35 | 后区 2 枚，01–12 | 单式 / 复式 / 胆拖 |
| 双色球 | 红球 6 枚，01–33 | 蓝球 1 枚，01–16 | 单式 / 复式 / 胆拖 |
| 快乐八 | 每期 20 个，01–80 | 无 | 仅选十，复式仅 11 码 |
| 排列5 | 5 位，0–9 | 无 | 每位独立，允许重复 |
| 七星彩 | 前区 6 位，0–9 | 后区 1 位，0–14 | 按位匹配，允许重复 |

**七星彩规则分界**：`period_id < 20101` 为旧版（后区 `special` 0–9），`>= 20101`
为 2020 年新版（后区 0–14）。分界值是**实测**的：20101 = 2020 年第 101 期，是首个
`special>9` 的期，20100 的 `special=7` 仍属旧规则。

常数**单一事实源** = `scripts/verify_lottery_data.py` 的 `QXC_ERA_PID`，`backfill` /
`_trim` 都从这里导入，别在别处再写一份——曾写成 7 位形状的 `2020100`，int 比较恒为假、
字符串比较只碰巧命中 894 期，错标 34 期 era。

**processed CSV 只存新规则期**（927 期，`20101`~`26140`）：旧规则期 2497 期
（`04101`~`20100`）由 `scripts/_trim_qxc_old_rule.py` 于 2026-12-08 裁掉，整份备份在
`data/raw/qxc_draws_pre_era_trim_*.csv`（sha256 记在 manifest `supplement.era_trim_20261208`）。
`backfill_qxc_history.py` 带 era 闸，不会把旧数据灌回来。回测与面板因此**天然只跑新版**，
不再需要按 era 过滤后区统计（`preprocess.py` 的 `sub_era_from` 保留作边界文档 + 防线）。
QXC 期号是 5 位 YYNNN，比较前一律 `int()`。

## 选号方式

| Skill | 彩种 | 漏斗 | 审查员 |
|-------|------|------|--------|
| `shuangseqiu-picker` | 双色球 | 四层（预筛选→结构→形态→精选） | 5 人 |
| `daletou-picker` | 大乐透 | 三层（结构→形态→精选） | 5 人 |
| `kuaileba-picker` | 快乐八 | 两段式（结构合规→共识分散） | 2 人 |
| `pailie5-picker` | 排列5 | 三层（按位结构→跨位形态→精选） | 4 人 |
| `qixingcai-picker` | 七星彩 | 四层（预筛选→按位结构→跨位形态→精选） | 4 人 |

对抗审查员（`.claude/agents/*.md`）：`trend-hunter` 频率趋势 · `gap-judge` 遗漏状态 ·
`struct-master` 结构合规 · `pattern-spy` 形态细节 · `game-theorist` 反共识度。

## 终裁改刀先例（2026140 首跑）

委员会对抗验证不是走流程——5 个审查员都拿 CSV 实算，谁算赢谁说了算。
以下是 2026-12-06 大乐透/双色球首跑里终裁实际采纳的改刀，供后续轮次参照：

| 彩种 | 改刀 | 谁赢的 | 理由 |
|------|------|--------|------|
| DLT | 单式① 前区 34→32 | 趋势猎手 📈 | 34 四窗口归零（f1=0/f4=4）；32 f1=3 📈 且为上期重号 |
| DLT | 单式① 后区 09→07 | 遗漏判官 ⚖️ | 09 近50期16次≈期望2倍过热；07 漏8 超跌 |
| DLT | 单式② 前区 35→11 | 结构大师 🏗️ + 形态spy 🔍 | 35 使跨度31偏大、012路(3,1,1)仅第3名、和值贴1σ上沿 |
| DLT | 胆码 17→27 | 博弈论者 🎭 | 17 连开3期是全场明牌、分票风险最高；27 漏9 同区无人追 |
| SSQ | 单式① 10→14 | 博弈论者 🎭 | 02/10/21 三热全上=教科书大众注；10 近10期零票 |
| SSQ | 单式② 01→08 | 形态spy 🔍 | ② 缺连号（66% 有1组），07-08 成连 |
| SSQ | 单式② 30→26 | 趋势猎手 📈 | 30 的 f1/f4=0.13 减速最狠 |
| SSQ | 单式③ 31→29 | 结构大师 🏗️ | 补路2号，修 012路 1:4:1 路1独占 |
| SSQ | 蓝球三注 04/12/08 | 趋势+博弈合议 | 04 大众避讳「死」反无人抢；08 f1=2 最强📈；12 漏2 超跌 |

**漏斗代理的 prompt 也会被审查员打脸**：首跑时漏斗 prompt 里「红球深遗漏」列误贴成
蓝球口径（01(45)/07(41)/06(30)…），趋势猎手和遗漏判官双双实算抓出，单式②的博冷
前提当场作废。教训：**给子代理的统计上下文必须自己复核列口径**——审查员会拿 CSV
重算，贴错藏不住。

**没改的也记一笔**：本期 DLT 与 SSQ 红球均**无深冻**（DLT 最深 22=15/32=0.47、
SSQ 红球最深 06=9/29=0.31，都不到历史最大×0.99）。「深冻只标记不排除」的回测结论
在终裁里继续生效，没有谁因为「该有深冻号」被翻案。

## 目录结构

| 路径 | 作用 |
|------|------|
| `.claude/skills/*/SKILL.md` | Skill 定义与 Workflow 入口 |
| `.claude/skills/*/scripts/workflow.js` | Claude Code 工作流脚本（其他工具按上表内联执行） |
| `.claude/agents/*.md` | 对抗审查员定义 |
| `data/processed/` | 规范化主数据（不含开奖日期列）+ `manifest.json` |
| `data/predictions/` | 预测归档 CSV（按需生成，非每期都有） |
| `data/raw/` | 原始抓取 / 回填存档（不可覆盖唯一原件） |
| `scripts/` | 数据管线 / 回测 / 模拟器 / 复盘 |
| `dashboard/` | 走势图前端 + `preprocess.py` 数据管线 |

## 数据约定

- processed CSV 仅 `lottery_type` + `period_id` + 号码列，不含开奖日期列
- 期号：SSQ/DLT/KL8/PL5 用 7 位 YYYYDDD；**QXC 用 5 位 YYNNN 且保留前导零**；
  排序与去重一律 `int` 比较（字符串比较会排错）
- 写入前校验：号码区间、去重、期号单调性
- 来源优先级：官方渠道 > 用户提供的可追溯文件 > 第三方交叉验证
- API Key / Cookie 放环境变量或 `.env`（已 gitignore），禁止明文入库

## 脚本清单

| 脚本 | 作用 |
|------|------|
| `scripts/sync_all_official.py` | 增量同步：官方 API 补缺失期号，只增不改已有行 |
| `scripts/verify_lottery_data.py` | 交叉验证：官方源全量逐期逐字段对比 |
| `scripts/backfill_qxc_history.py` | 七星彩新规则期回填（带 era 闸，`--dry-run` 先看缺口） |
| `scripts/_trim_qxc_old_rule.py` | 一次性：裁掉七星彩旧规则期，先备份到 `data/raw/` 再落 manifest（`--dry-run` 先看） |
| `scripts/backtest_all.py` | 五彩种全量回测（深冻 / 热冷 / 结构分层） |
| `scripts/backtest_indicators.py` | 18 指标全量回测 |
| `scripts/backtest_funnel.py` | 双色球漏斗方案对比 |
| `scripts/simulate_lottery.py` | 开奖模拟器（概率与返奖率口径验证） |
| `scripts/post_draw.py` | 单期复盘：结构快照 + 合规度 + 覆盖数 |
| `scripts/score_predictions.py` | 全量结算：逐注奖级 + 理论中奖率对照 |
| `scripts/_archive_prediction.py` | 预测归档到 `data/predictions/*.csv` |
| `dashboard/preprocess.py` | 面板数据生成（CSV → JSON） |

## 时间戳口径

`最后更新`、`预测生成时间` 统一使用**北京时间** ISO-8601（`+08:00`）。

## 环境备注（Windows）

- `python` 可能命中 Microsoft Store 空壳并报 `Python was not found`；用 `where python` 找真实解释器
- 控制台默认 GBK，脚本输出含 emoji，需 `PYTHONIOENCODING=utf-8`