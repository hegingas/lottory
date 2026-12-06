---
name: 选排列5
description: 排列5选号——三层漏斗：结构→形态→精选，按位独立分析（v2 分层基线回测）。
---

# 排列5选号（三层漏斗·按位独立·回测验证版）

## 回测参数（v2 分层基线）

| 规则 | 数据 | 判定 |
|------|------|:---:|
| 深冻排除(>0.99) | 40.9% vs 随机41.0%，p=0.50 | ❌ 无信号 → 仅标记 |
| 热/冷分类 | 样本不足 | ⚠️ |
| 按位奇偶/大小 | — | ○ 形态参考 |
| 跨位约束 | — | ○ 形态参考 |

> 结构/形态参数只描述历史分布，不改变下一期中奖概率。

## 架构

```
🏗️ 按位结构 → 🔍 跨位形态 → 🎯 精选
```

## 执行

**Claude Code**（有 Workflow API）：

```
Workflow({ scriptPath: ".claude/skills/pailie5-picker/scripts/workflow.js" })
```

**其他工具**（Qoder / zcode / workbuddy 等，无 Workflow API）：直接读
`scripts/workflow.js`，把 `phase()` / `agent(prompt, opts)` / `log()` 当作
阶段标记 / 子代理调用 / 进度输出，按 `meta.phases` 顺序执行；`model` 只是档位建议，
缺省用当前模型即可。API 映射见根目录 `AGENTS.md`「工作流的跨工具执行」。
