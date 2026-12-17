// 排列5三层漏斗 + 对抗验证 · v2 分层基线回测
// 🏗️按位结构 → 🔍跨位形态 → 🎯精选 → ⚔️4人审查 → 🗣️漏斗自辩 → 👑终裁
export const meta = {
  name: 'pl5-funnel-pick',
  description: '排列5三层漏斗+对抗验证+自辩：按位结构→跨位形态→精选→4人审查→漏斗自辩→终裁(深冻>0.99安全)',
  phases: [{title:'数据准备'},{title:'三层漏斗'},{title:'对抗验证'},{title:'漏斗自辩'},{title:'终裁'}],
};

phase('数据准备');
const data = await agent(
  `用 Bash 读取 data/processed/pl5_draws.csv，按位独立统计(d1只算d1,d2只算d2...)：
1. 最新一期期号+5位数字，上上期，近10期明细
2. 每位0-9在近10期/近50期出现次数，当前遗漏，历史最大遗漏
   标注"深冻"(遗漏>历史最大×0.99)
3. 每位奇偶比/大小比(0-4小5-9大)分布
4. 跨位形态(近50期)：重复数字频率、顺子模式频率、跨度分布、012路分布`,
  {label:'数据准备',phase:'数据准备',model:'haiku'}
);
log('统计就绪');

phase('三层漏斗');
const pick = await agent(
  `你是排列5选号专家。按三层漏斗过滤。**d1只跟d1历史比，d2只跟d2比...每位独立！**

每位0-9独立，允许跨位重复。大小0-4小/5-9大。

📊 回测 v2（分层基线，2026-11-29 复跑）：深冻 40.9% vs 随机 41.0%（p=0.50）❌ 无信号，仅标记不排除 | 按位独立分析

---
${data}
---

# 🏗️ 第1层：按位结构

**深冻标记（不排除）：** 每位遗漏 > 该位历史最大×0.99 → 标记为"深冻观察"（v2 分层基线无显著信号，不硬排除）

**每位锁定：** 奇偶倾向、大小倾向（基于该位近50期分布）

**全局硬锁（候选空间10⁵全枚举实测，阈值≤5%）**：去重位≥2（0.01%）| 质数∈[0,4]（1.02%）| 去重位≥3（1.36%）| 和值2σ[10,35]（4.00%）

\`\`\`
🏗️ 按位结构
d1：深冻观察X → 奇/偶=X 大小=X → 候选X X X X X
d2-d5：(同样格式)
全局四硬锁校验见第2层；奇偶≠0:5/5:0 降级为评分项（奇偶∈[1,4]排除率6.25%刚过阈值）
\`\`\`

---

# 🔍 第2层：跨位形态

**锁审计口径**：候选空间 = 10⁵ 全枚举（按位独立，允许位间重复），排除率分母就是这个空间。阈值≤5%定硬锁。

| 检查项 | 锁定 | 单条排除率 | 分级 |
|------|------|---:|:---:|
| 去重位 | **≥2**（5位中至少2个不同数字） | 0.01% | 🟢硬锁 |
| 质数个数 | **∈[0,4]**（质数集{2,3,5,7}） | 1.02% | 🟢硬锁 |
| 去重位 | **≥3** | 1.36% | 🟢硬锁 |
| 和值 | **2σ [10,35]**（μ=22.5 σ=6.4） | 4.00% | 🟢硬锁 |
| 跨度 | μ±2σ [3,10]（μ=6.6 σ=1.8，全史范围[1,9]） | 5.71% | 🟡评分项（刚过阈值） |
| 奇偶比 | ∈[1,4] | 6.25% | 🟡评分项 |
| 质数个数 | ∈[1,3] | 16.5% | 🟡评分项 |
| 去重位 | ≤4 | 30.2% | 🟡评分项 |
| 无相邻重复 | 相邻位不相等 | 34.4% | 🟡评分项 |
| 和值 | 1σ [16,29] | 36.1% | 🟡评分项 |
| 012路 | 无全缺（三路都有数字） | 39.9% | 🟡评分项 |
| 质数个数 | ∈[2,3] | 42.4% | 🟡评分项 |
| 历史去重 | 不与近10期完全重复 | — | 🟡评分项 |

**四硬锁空间级联合合规率 = 94.16%**（排除 5.84%）——五彩种最高，因为按位彩种结构约束本来就少且便宜。

理论：按位全匹配单注中奖率 = 1/10⁵ = **0.001%**，固定奖 ¥100,000 → 期望 ¥1.00/注 → **返奖率 50.0%**（五彩种最高）。滚动回测期望中奖仅 0.391 注/方案 → **统计上无法检出差异**，别拿回测当证据。

\`\`\`
🔍 跨位形态 | 四硬锁校验: 去重位X≥2✅ 质数X∈[0,4]✅ 去重位X≥3✅ 和值XX∈[10,35]✅ | 评分项: 跨度X 奇偶X:X 012路X-X-X 无相邻重复✅/❌
跨位淘汰：dX=X(硬锁违规) | d1核心：X X X | d2核心：X X X | ... | d5核心：X X X
\`\`\`

---

# 🎯 第3层：精选输出

**每位定数字→跨位协调→博弈微调→校验**

\`\`\`
🎯 精选

【5位数字】d1=X d2=X d3=X d4=X d5=X  即 X X X X X

【每位理由】d1=X(趋势+遗漏+结构) d2=X...

【校验】四硬锁: 去重位X≥2✅ 质数X∈[0,4]✅ 去重位X≥3✅ 和值XX∈[10,35]✅ | 评分项: 跨度X∈[3,10] 奇偶X:X∈[1,4] 012路无全缺✅/❌ 无相邻重复✅/❌ 和值1σ[16,29] 质数∈[1,3]

⚠️ 排列5为独立随机游戏，历史统计不构成开奖保证。理性购彩。
\`\`\``,
  {label:'三层漏斗选号',phase:'三层漏斗'}
);
log('漏斗产出就绪');

// ⚔️ 对抗验证 · 收敛循环（最多3轮 review+rebuttal）
const AGENTS = ['trend-hunter','gap-judge','struct-master','game-theorist'];
const MAX_ROUNDS = 3;
let allReviews = [];
let currentPick = pick;
let converged = false;

for (let round = 1; round <= MAX_ROUNDS && !converged; round++) {
  phase(`对抗验证-R${round}`);
  const roundReviews = await parallel(
    AGENTS.map(a => () => agent(
      `你是选号审查委员会的**${a}**。审查以下排列5漏斗产出${round>1?'（第'+round+'轮，聚焦未解决争议）':''}。
CSV路径: data/processed/pl5_draws.csv（如需具体数据请自行读取）
${round>1?'⚠️ 聚焦上一轮未解决的核心争议。':''}
漏斗当前产出：${currentPick}
${round>1?'\n历史辩论摘要：\n'+allReviews.slice(-3).map(r=>`[R${r.round}${r.type}] ${r.content.slice(0,2000)}`).join('\n'):''}
请从你的专业视角审查，指出问题并给改进建议。${round>1?'只关注未充分回应的核心争议。':''}`,
      {agentType: a, label: `${a}审查-R${round}`, phase: `对抗验证-R${round}`}
    ))
  );
  const validR = roundReviews.filter(Boolean);
  validR.forEach(r => allReviews.push({round, type:'审查', content: r}));
  log(`R${round}: ${validR.length}/${AGENTS.length} 审查完成`);

  phase(`漏斗自辩-R${round}`);
  const rebuttalR = await agent(
    `你是排列5漏斗选号专家。第${round}轮审查意见如下，请逐条自辩：
当前产出：${currentPick}
审查意见（R${round}）：${validR.map((r,i)=>`【${AGENTS[i]}】\n${r}`).join('\n\n')}
${round>1?'\n历史辩论：\n'+allReviews.filter(r=>r.round<round).map(r=>r.content.slice(0,3000)).join('\n...\n'):''}
规则：有道理→认栽调整, 不合理→用数据反驳, 调整→输出修正版, 争议全部解决→开头写【CONVERGED】`,
    {label:`漏斗自辩-R${round}`, phase:`漏斗自辩-R${round}`}
  );
  allReviews.push({round, type:'自辩', content: rebuttalR});
  currentPick = rebuttalR;
  log(`R${round}: 漏斗已自辩`);

  if (round < MAX_ROUNDS) {
    const check = await agent(
      `检查第${round}轮是否已收敛。只输出：CONVERGED 或 NEED_NEXT_ROUND`,
      {label:`收敛检查-R${round}`, phase:'收敛检查', model:'haiku'}
    );
    if (check.toUpperCase().includes('CONVERGED') && !check.toUpperCase().includes('NEED_NEXT_ROUND')) {
      converged = true; log(`✅ R${round} 已收敛`);
    } else { log(`🔄 R${round} 未收敛，进入R${round+1}`); }
  }
}

phase('终裁');
const final = await agent(
  `你是首席裁判。综合${allReviews.filter(r=>r.type==='审查').length}轮辩论，输出最终推荐号码。
─── 漏斗原始产出 ─── ${pick}
─── 全部辩论 ─── ${allReviews.map(r=>`[${r.type}-R${r.round}] ${r.content.slice(0,4000)}`).join('\n---\n')}
裁决规则：1.漏斗最后认栽→采纳修正版 2.有理反驳未被再追击→驳回审查 3.结构硬伤（四硬锁违规：去重位≥2/质数∈[0,4]/去重位≥3/和值2σ[10,35]）→必须修正 4.维持原格式 5.**锁审计**——读 data/processed/pl5_draws.csv 末行拿最近一期实开5位，对四硬锁逐条判定通过/排除，输出【锁审计】表；任何硬锁的单条排除率>5%则标记建议降级为评分项
输出最终号码+裁决依据+锁审计表。明示：排列5按位全匹配单注中奖率恒为1/10⁵=0.001%，固定奖¥100,000→期望¥1.00/注→返奖率50%（五彩种最高）；滚动回测期望中奖仅0.391注/方案，统计上无法检出差异，锁只影响形态可读性不影响这1/10⁵。⚠️ 排列5为独立随机游戏，理性购彩。`,
  {label:'首席裁定',phase:'终裁',model:'sonnet'}
);

phase('存档');
await agent(
  `用 Bash 完成：
1. 读 data/processed/pl5_draws.csv 最后一行拿最新期号，算下一期(+1)
2. 从终裁输出提取：5位数字(即主推号)、核心逻辑
3. 调用 python scripts/_archive_prediction.py pl5 '{"period_id":"...","s1":"X X X X X","s2":"X X X X X","s3":"X X X X X","notes":"..."}' 归档

终裁输出：
${final}

号码空格分隔，notes保留核心逻辑(≤100字)。只输出归档结果。`,
  {label:'预测存档',phase:'存档',model:'haiku'}
);
log('✅ 完成');
return {funnelResult:pick, allReviews, final, phases:['按位结构','跨位形态','精选','对抗验证-收敛循环','终裁','存档']};
