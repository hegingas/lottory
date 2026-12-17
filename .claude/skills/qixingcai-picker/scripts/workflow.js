// 七星彩四层漏斗 + 对抗验证 · v2 分层基线回测
// 🔪预筛选(深冻0.97) → 🏗️按位结构 → 🔍跨位形态 → 🎯精选 → ⚔️4人审查 → 🗣️漏斗自辩 → 👑终裁
export const meta = {
  name: 'qxc-funnel-pick',
  description: '七星彩四层漏斗+对抗验证+自辩：预筛选→按位结构→跨位形态→精选→4人审查→漏斗自辩→终裁',
  phases: [{title:'数据准备'},{title:'四层漏斗'},{title:'对抗验证'},{title:'漏斗自辩'},{title:'终裁'}],
};

phase('数据准备');
const data = await agent(
  `用 Bash 读取 data/processed/qxc_draws.csv，按位独立统计：
1. 最新一期期号+前区d1-d6+后区special，上上期，近10期明细
2. 前区每位0-9+后区0-14在近10期/近50期出现次数，当前遗漏，历史最大遗漏
   标注"深冻"(遗漏>历史最大×0.97)
3. 前区每位奇偶比/大小比(0-4小5-9大)；后区special奇偶/大小(0-7小8-14大)/012路
4. 跨位形态(近50期)：前区重复频率、顺子/对称频率、跨度分布、奇偶/大小分布`,
  {label:'数据准备',phase:'数据准备',model:'haiku'}
);
log('统计就绪');

phase('四层漏斗');
const pick = await agent(
  `你是七星彩选号专家。按四层漏斗过滤。**每位独立：d1只跟d1比，special只跟special比。**

前区d1-d6每位0-9(允许重复)，后区special 0-14。大小：前区0-4小/5-9大，后区0-7小/8-14大。

📊 回测 v2（分层基线，2026-11-29 复跑）：深冻 12.7% vs 随机 14.0%（p=0.21）❌ 无信号，仅标记不排除

---
${data}
---

# 🔪 第1层：预筛选（仅标记，不排除）

v2 分层基线回测显示：深冻号码命中率与随机基线无显著差异，硬排除缺乏统计依据。

**标记（不排除）：** 每位遗漏 > 该位历史最大×0.97 → 标记为"深冻观察"

\`\`\`
🔪 预筛选
d1：深冻观察X → 候选X X X X X X X | d2：深冻观察X → 候选...
d3-d6：(同样) | special：深冻观察X → 候选X X X X X X X X X X
\`\`\`

---

# 🏗️ 第2层：按位结构

**每位锁定：** 奇偶倾向、大小倾向（基于该位近50期分布，仅作倾向参考不硬排除）

**全局硬锁（候选空间10⁶全枚举实测，阈值≤5%）**：前区奇偶∈[1,5]（排除率3.12%）| 和值2σ[14,40]（3.68%）| 跨度μ±2σ[4,10]（2.43%）| 质数∈[0,4]（4.10%）| 去重位≥3（0.28%）

\`\`\`
🏗️ 按位结构
d1锁定：奇/偶=X 大小=X → 晋级X X X X X
d2-d6：(同样) | special：均匀分布无锁可上（chi²=15.6/df14），仅多样性选择 → 晋级X X X X X X X X X X X X X X X
全局五硬锁校验见第3层
\`\`\`

---

# 🔍 第3层：跨位形态

**锁审计口径**：前区候选空间 = 10⁶ 全枚举（按位独立 0-9，允许重复），排除率分母就是这个空间。阈值≤5%定硬锁。后区 special 0-14 实测 chi²=15.6/df14 → **均匀无偏向**，旧 config 的 special_follow_d6=true 已废（跟随规律无信号），别拿 special 与 d6 的关联当依据。

| 检查 | 锁定 | 单条排除率 | 分级 |
|------|------|---:|:---:|
| 去重位 | **≥3** | 0.28% | 🟢硬锁 |
| 跨度 | **μ±2σ [4,10]**（μ=7.0 σ=1.6，全史范围[1,9]） | 2.43% | 🟢硬锁 |
| 奇偶比 | **∈[1,5]**（≠全奇/全偶） | 3.12% | 🟢硬锁 |
| 和值 | **2σ [14,40]**（μ=27.0 σ=6.7） | 3.68% | 🟢硬锁 |
| 质数个数 | **∈[0,4]**（质数集{2,3,5,7}） | 4.10% | 🟢硬锁 |
| 跨度μ±1.5σ | [5,9] | 7.3% | 🟡评分项 |
| 去重位 | ≤5 / ≥4 | 15.1% / 60.5% | 🟡评分项 |
| 奇偶比 | ∈[2,4] | 21.9% | 🟡评分项 |
| 质数个数 | ∈[1,3] | 22.6% | 🟡评分项 |
| 012路 | 无全缺 | 27.6% | 🟡评分项 |
| 和值 | 1σ [20,34] | 29.4% | 🟡评分项 |
| 无相邻重复 | 相邻位不相等 | 40.9% | 🟡评分项 |
| 顺子/对称 | 避免≥3位连续递增 | — | 🟡评分项 |

**五硬锁空间级联合合规率 = 88.34%**（排除 11.66%）。旧口径把 012路无全缺(27.6%)、无相邻重复(40.9%)、去重位≥4(60.5%) 全当硬锁叠一起 → 联合合规率仅 10.42%。

**奖金结构关键事实**：前区按位全匹配仅 1/10⁶=0.0001%，**绝大多数固定奖来自后区单码命中（1/15=6.67%）**——前0位+后中¥5占3.54%、前1位+后中¥5占2.36%。前区锁只影响那不到0.2%的前区匹配奖级；后区经实测均匀无锁可上。理论固定奖期望¥0.536/注→返奖率26.8%（五彩种最低）。滚动回测评分精选8.73% vs 理论8.15%（配对z+1.76，临界未显著，别当优势）。

\`\`\`
🔍 跨位形态 | 五硬锁校验: 去重位X≥3✅ 跨度X∈[4,10]✅ 奇偶X:X∈[1,5]✅ 和值XX∈[14,40]✅ 质数X∈[0,4]✅ | 评分项: 012路X-X-X 无相邻重复✅/❌ 去重位X 质数∈[1,3]✅/❌
跨位淘汰：dX=X(硬锁违规) | d1核心：X X X X | ... | d6核心：X X X X | special核心：X X X X X（均匀分布，无锁可上，仅多样性选择）
\`\`\`

---

# 🎯 第4层：精选输出

**每位定数字→跨位协调→博弈微调→校验**

\`\`\`
🎯 精选

【前6+后1】d1=X d2=X d3=X d4=X d5=X d6=X + X
即 X X X X X X + X

【每位理由】d1=X(趋势+遗漏+结构) d2=X...

【校验】五硬锁: 去重位X≥3✅ 跨度X∈[4,10]✅ 前区奇偶X:X∈[1,5]✅ 和值XX∈[14,40]✅ 质数X∈[0,4]✅ | 评分项: 大小X:X 012路X-X-X无全缺✅/❌ 无相邻重复✅/❌ 质数∈[1,3]✅/❌ 去重位≥4✅/❌ | 后区: special=X（均匀分布无锁可上）

⚠️ 七星彩为独立随机游戏，历史统计不构成开奖保证。理性购彩。
\`\`\``,
  {label:'四层漏斗选号',phase:'四层漏斗'}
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
      `你是选号审查委员会的**${a}**。审查以下七星彩漏斗产出${round>1?'（第'+round+'轮，聚焦未解决争议）':''}。
CSV路径: data/processed/qxc_draws.csv（如需具体数据请自行读取）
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
    `你是七星彩漏斗选号专家。第${round}轮审查意见如下，请逐条自辩：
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
裁决规则：1.漏斗最后认栽→采纳修正版 2.有理反驳未被再追击→驳回审查 3.结构硬伤（五硬锁违规：去重位≥3/跨度μ±2σ[4,10]/奇偶∈[1,5]/和值2σ[14,40]/质数∈[0,4]）→必须修正 4.维持原格式 5.**锁审计**——读 data/processed/qxc_draws.csv 末行拿最近一期前区6位+后区special，对五硬锁逐条判定通过/排除，输出【锁审计】表；任何硬锁的单条排除率>5%则标记建议降级为评分项
输出最终号码+裁决依据+锁审计表。明示：前区按位全匹配仅1/10⁶，绝大多数固定奖来自后区单码命中(1/15=6.67%)，后区经实测chi²=15.6/df14均匀无锁可上；理论固定奖期望¥0.536/注→返奖率26.8%（五彩种最低）；滚动回测评分精选8.73% vs 理论8.15%配对z+1.76临界未显著，别当优势用。⚠️ 七星彩为独立随机游戏，理性购彩。`,
  {label:'首席裁定',phase:'终裁',model:'sonnet'}
);

phase('存档');
await agent(
  `用 Bash 完成：
1. 读 data/processed/qxc_draws.csv 最后一行拿最新期号，算下一期(+1)
2. 从终裁输出提取：前区6位+后区1位、核心逻辑
3. 调用 python scripts/_archive_prediction.py qxc '{"period_id":"...","compound_front":"...","compound_back":"...","s1_front":"...","s1_back":"...","s2_front":"...","s2_back":"...","s3_front":"...","s3_back":"...","notes":"..."}' 归档

终裁输出：
${final}

号码空格分隔，notes保留核心逻辑(≤100字)。只输出归档结果。`,
  {label:'预测存档',phase:'存档',model:'haiku'}
);
log('✅ 完成');
return {funnelResult:pick, allReviews, final, phases:['预筛选','按位结构','跨位形态','精选','对抗验证-收敛循环','终裁','存档']};
