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

> **Junction 说明**：`.agents/skills` 是 Windows 目录链接（`mklink /J`），指向
> `.claude/skills`，让 Qoder 与 Claude Code 共用同一份 SKILL.md、不产生第二份副本
> （`.gitignore` 已忽略 `.agents/`，链接不入库）。**新机器克隆后需重建**：
>
> ```bat
> mkdir .agents && cmd /c mklink /J .agents\skills .claude\skills
> ```
>
> 重建前 Qoder 列表里看不到这些 skill，agent 仍可直读 `.claude/skills/*/SKILL.md` 执行。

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

**七星彩规则分界**：`period_id < 2020100` 为旧版 7 位定位（后区 0–9），`>= 2020100`
为 2020-10 新版（后区 0–14）。两期同列共存，**后区统计只算新规则期**。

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
| `model/`、`docs/pcie-host-model/` | 无关独立子项目（PCIe Host 行为模型） |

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
| `scripts/backfill_qxc_history.py` | 七星彩早期历史回填（`--dry-run` 先看缺口） |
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