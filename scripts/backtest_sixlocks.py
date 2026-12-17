#!/usr/bin/env python3
"""六锁漏斗滚动回测 — 全史逐期用六硬锁空间+评分项精选K注, 对照实开结算奖级.
对照组: 锁空间内随机K注 / 全空间随机K注. 多seed聚合+配对z检验+理论期望对照.
用法: python3 scripts/backtest_sixlocks.py [--seeds 5] [--k 5]
"""

import csv, numpy as np
from itertools import combinations
rows=list(csv.DictReader(open("data/processed/dlt_draws.csv",encoding="utf-8")))
N=len(rows)
F=np.array([sorted(int(r[f"front_{j}"]) for j in range(1,6)) for r in rows])
B=np.array([sorted(int(r[f"back_{j}"]) for j in range(1,3)) for r in rows])
FA=np.array(list(combinations(range(1,36),5))); NF=len(FA)
BA=np.array(list(combinations(range(1,13),2)))
odd=(FA%2==1).sum(1); small=(FA<=17).sum(1); ssum=FA.sum(1); span=FA[:,-1]-FA[:,0]
r0=np.array([(FA%3==k).sum(1) for k in range(3)])
pr=np.isin(FA,np.array([2,3,5,7,11,13,17,19,23,29,31])).sum(1)
cons=((FA[:,1:]-FA[:,:-1])==1).any(1)
tail=FA%10; st=np.zeros(NF,int)
for t in range(10): st+=(((tail==t).sum(1))>1).astype(int)
z=np.array([((FA>=lo)&(FA<=hi)).sum(1) for lo,hi in [(1,12),(13,24),(25,35)]]); zmax=z.max(0)
LOCK=((ssum>=47)&(ssum<=136))&((span>=12)&(span<=36))&(zmax<=4)&(st<=2)
P3={'3:2','2:3','4:1'}; S3={'2:3','3:2','1:4'}
SCORE=np.array([f"{o}:{5-o}" in P3 for o in odd])*2+np.array([f"{sm}:{5-sm}" in S3 for sm in small])*2+((pr>=1)&(pr<=3))*1.5+((r0>=1).all(0)&(r0<=3).all(0))*1.5
PRIZE={(5,2):(None,0),(5,1):(None,0),(5,0):("三等奖",5000),(4,2):("三等奖",5000),(4,1):("四等奖",300),
       (4,0):("五等奖",150),(3,2):("五等奖",150),(3,1):("六等奖",15),(2,2):("六等奖",15),
       (3,0):("七等奖",5),(1,2):("七等奖",5),(2,1):("七等奖",5),(0,2):("七等奖",5)}
K=5;COST=2;n=N-1
def run(seed):
    rng=np.random.default_rng(seed)
    wa=np.zeros(n);wb=np.zeros(n);wc=np.zeros(n);ma=np.zeros(n);mb=np.zeros(n);mc=np.zeros(n)
    ta={};tb={};tc={}
    for i in range(1,N):
        prev=F[i-1];prevb=B[i-1];rep=(FA==prev).sum(1)
        cand=np.where(LOCK&(cons|(rep<=2)))[0]
        fA=FA[cand[np.argsort(-(SCORE[cand]+rng.random(len(cand))*0.01))][:K]]
        fB=FA[cand[rng.choice(len(cand),K,replace=False)]]
        fC=FA[rng.choice(NF,K,replace=False)]
        bo=(BA%2==1).sum(1);bs=(BA<=6).sum(1)
        bsc=(bo==1)*2+(bs==1)*2+rng.random(len(BA))*0.1
        bc=np.where((BA==prevb).sum(1)<=1)[0]
        bA=BA[bc[np.argsort(-bsc[bc])][:K]];bB=BA[bc[rng.choice(len(bc),K,replace=False)]];bC=BA[rng.choice(len(BA),K,replace=False)]
        af=F[i];ab=B[i]
        for ff,bb,w,m,ti in [(fA,bA,wa,ma,ta),(fB,bB,wb,mb,tb),(fC,bC,wc,mc,tc)]:
            for t in range(K):
                k=len(set(ff[t])&set(af));j=len(set(bb[t])&set(ab))
                if (k,j) in PRIZE:
                    w[i-1]+=1;nm,amt=PRIZE[(k,j)];ti[nm]=ti.get(nm,0)+1
                    if amt:m[i-1]+=amt
    return wa,wb,wc,ma,mb,mc,ta,tb,tc
seeds=[1,7,42,2026,1217]
agg={k:[] for k in ["rA","rB","rC","mA","mB","mC","zAC","zAB","zBC"]}
tiers={"A":{}, "B":{}, "C":{}}
for s in seeds:
    wa,wb,wc,ma,mb,mc,ta,tb,tc=run(s)
    rA,rB,rC=wa.sum()/(n*K),wb.sum()/(n*K),wc.sum()/(n*K)
    agg["rA"].append(rA);agg["rB"].append(rB);agg["rC"].append(rC)
    agg["mA"].append(ma.sum()/(n*K));agg["mB"].append(mb.sum()/(n*K));agg["mC"].append(mc.sum()/(n*K))
    for key,x,y in [("zAC",wa,wc),("zAB",wa,wb),("zBC",wb,wc)]:
        d=x-y;agg[key].append(d.mean()/(d.std(ddof=1)/np.sqrt(n)))
    for k,v in ta.items(): tiers["A"][k]=tiers["A"].get(k,0)+v
    for k,v in tb.items(): tiers["B"][k]=tiers["B"].get(k,0)+v
    for k,v in tc.items(): tiers["C"][k]=tiers["C"].get(k,0)+v
PT=0.066705; SE=np.sqrt(PT*(1-PT)/(n*K))
print(f"全史 {n} 期 × 每期 {K} 注 = {n*K} 注/方案, {len(seeds)} 个独立 seed\n")
print(f"{'方案':18s} {'每注中奖率(均值±跨seed SD)':28s} {'vs理论6.6705%':>14s} {'固定奖/注':>10s} {'净/注':>8s}")
for lab,rk,mk in [("六锁+评分精选","rA","mA"),("六锁空间内随机","rB","mB"),("全空间随机","rC","mC")]:
    r=np.array(agg[rk]);m=np.array(agg[mk])
    z=(r.mean()-PT)/SE
    print(f"{lab:18s} {r.mean():.4%} ±{r.std(ddof=1):.4%}{'':10s} z={z:+.2f}{'显著' if abs(z)>1.96 else '不显著':>4s}  ¥{m.mean():.3f}   ¥{m.mean()-COST:+.3f}")
print(f"\n配对z检验(同2961期同实开号, 跨seed均值):")
for lab,key in [("六锁+评分 − 全空间随机","zAC"),("六锁+评分 − 锁内随机","zAB"),("锁内随机 − 全空间随机","zBC")]:
    z=np.array(agg[key]).mean()
    print(f"  {lab:28s} z={z:+.2f} {'显著' if abs(z)>1.96 else '不显著'}")
print(f"\n奖级分布(5 seed合计, 每方案 {5*n*K} 注):")
for lab,ti in [("六锁+评分",tiers["A"]),("锁内随机",tiers["B"]),("全空间随机",tiers["C"])]:
    tot=sum(ti.values())
    print(f"  {lab:12s} 中奖{tot}注({tot/(5*n*K):.3%}) | "+" ".join(f"{k}={v}" for k,v in sorted(ti.items(),key=lambda t:-t[1])))
print(f"\n理论参照: 每注任意奖级 6.6705% | 固定奖期望 ¥0.555/注(返奖率27.8%, 不含浮动奖一二等)")
print(f"理论每注净: ¥{0.555-COST:+.3f}")
