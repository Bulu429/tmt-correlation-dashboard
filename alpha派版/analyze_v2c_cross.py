"""v2 跨行业部分：TMT 对外部行业的对冲能力（组合实现口径）"""
import json, math
from pathlib import Path
import numpy as np
import pandas as pd

B = Path(__file__).resolve().parent
ROOT = B.parent
P6 = ROOT / "全量1062_TMT与跨行业"
EXP = B / "exports"
ANN = math.sqrt(52.0)

SW = {
 "801010.SI":"农林牧渔","801030.SI":"基础化工","801040.SI":"钢铁","801050.SI":"有色金属",
 "801110.SI":"家用电器","801120.SI":"食品饮料","801130.SI":"纺织服饰","801140.SI":"轻工制造",
 "801150.SI":"医药生物","801160.SI":"公用事业","801170.SI":"交通运输","801180.SI":"房地产",
 "801200.SI":"商贸零售","801210.SI":"社会服务","801230.SI":"综合","801710.SI":"建筑材料",
 "801720.SI":"建筑装饰","801730.SI":"电力设备","801740.SI":"国防军工","801760.SI":"传媒",
 "801780.SI":"银行","801790.SI":"非银金融","801880.SI":"汽车","801890.SI":"机械设备",
 "801950.SI":"煤炭","801960.SI":"石油石化","801970.SI":"环保","801980.SI":"美容护理",
 "000922.CSI":"中证红利","000300.SH":"沪深300","000852.SH":"中证1000",
}

def load_stocks():
    df = pd.read_csv(P6/"data"/"wind_weekly_1062_close.csv", index_col=0, parse_dates=True).sort_index()
    u = json.loads((P6/"data"/"universe_full.json").read_text(encoding="utf-8"))
    codes=[s["code"] for s in u["stocks"]]
    for c in df.columns:
        df[c]=pd.to_numeric(df[c],errors="coerce"); df.loc[df[c]<=0,c]=np.nan
    px=df[[c for c in codes if c in df.columns]]
    a=[c for c in px.columns if not c.endswith(".HK")]
    d=px[a].diff(); act=px[a].notna()&px[a].shift(1).notna()
    zf=((d==0)&act).sum(axis=1)/act.sum(axis=1).replace(0,np.nan)
    hol=zf[zf>0.80].index.tolist()
    px=px.drop(index=hol); ipx=df[["881001.WI"]].drop(index=hol)
    r=px.pct_change(fill_method=None); ir=ipx.pct_change(fill_method=None)
    for c in r.columns:
        fv=px[c].first_valid_index()
        if fv is not None and fv>pd.Timestamp("2023-02-01"):
            vd=r[c].dropna().index
            if len(vd)>2: r.loc[vd[:2],c]=np.nan
    ir = ipx.pct_change(fill_method=None)
    return r.iloc[1:].clip(lower=-0.60,upper=1.20), ir.iloc[1:].iloc[:,0], hol, codes

r, allA, hols, codes = load_stocks()
idx = r.index
d6 = json.loads((P6/"data"/"analysis_full_results.json").read_text(encoding="utf-8"))
members = {cl["id"]: [m["code"] for m in cl["members"] if m.get("core",True)] for cl in d6["clusters"]}
macro = {g["id"]: [c for fid in g["sub_ids"] for c in members[fid]] for g in d6["macro"]["groups"]}

hard = pd.concat([r[[c for c in macro[k] if c in r.columns]].mean(axis=1) for k in ["M1","M2","M3"]], axis=1).mean(axis=1)

sw = pd.read_csv(P6/"data"/"wind_weekly_sw_indices.csv", index_col=0, parse_dates=True).sort_index()
sw = sw.apply(pd.to_numeric, errors="coerce").drop(index=[d for d in hols if d in sw.index])
rsw = sw.pct_change(fill_method=None).reindex(idx)

def res(y, x):
    m = y.notna() & x.notna()
    xv, yv = x[m].values, y[m].values
    xm, ym = xv.mean(), yv.mean()
    b = ((xv-xm)*(yv-ym)).sum()/((xv-xm)**2).sum()
    e = pd.Series(np.nan, index=y.index); e.loc[m] = yv-(ym-b*xm+b*xv)
    return e, float(b)

def annvol(s): return float(s.std()*ANN)
def mdd(s):
    nav=(1+s.fillna(0)).cumprod(); return float((nav/nav.cummax()-1).min())

hard_res, hard_beta = res(hard, allA)
down = hard < -0.03
print("hard-tech weeks:", int(down.sum()), "| vol %.1f%% | MDD %.1f%%"%(annvol(hard)*100, mdd(hard)*100))

rows=[]
for code, nm in SW.items():
    if code not in rsw.columns: continue
    s = rsw[code].dropna()
    common = s.index.intersection(hard.dropna().index)
    if len(common) < 100: continue
    s, h = s.loc[common], hard.loc[common]
    sr, beta = res(s, allA.loc[common])
    r_raw = float(s.corr(h))
    r_res = float(sr.corr(hard_res.loc[common]))
    v_s = annvol(s)
    # 30% 配置：70% 硬科技 + 30% 行业
    mix = 0.7*h + 0.3*s
    v_mix = annvol(mix); dd_mix = mdd(mix)
    v_cash = 0.7*annvol(h); dd_cash = mdd(0.7*h)
    dr = (0.7*annvol(h)+0.3*v_s)/v_mix if v_mix else np.nan
    dn = h < -0.03
    rows.append(dict(code=code, name=nm, raw=r_raw, res=r_res, beta=beta, vol=v_s*100,
        vol30=v_mix*100, vol_cash30=v_cash*100, vol_gain=round((v_cash-v_mix)*100,2),
        mdd30=dd_mix*100, mdd_cash30=dd_cash*100, mdd_gain=round((dd_mix-dd_cash)*100,1),
        dr=dr, crash=float(s[dn].mean()*100), crash_up=float((s[dn]>0).mean()*100)))
df = pd.DataFrame(rows)
df.to_csv(EXP/"cross_sector_v2.csv", index=False, encoding="utf-8-sig")

print("\n验证原表：银行 / 中证红利 / 交通运输")
for k in ["银行","中证红利","交通运输"]:
    x=df[df.name==k].iloc[0]
    print(f"  {k}: 原始 {x.raw:+.3f} 残差 {x.res:+.3f} | 我算的 vs 原表(-0.148/-0.525, +0.052/-0.689, +0.254/-0.677)")

print("\n=== 70% 硬科技 + 30% 行业：按对冲后最大回撤改善排序 ===")
print(f"{'行业':<8}{'原始r':>7}{'残差r':>7}{'行业波动':>8}{'组合波动':>8}{'现金对照':>8}{'回撤':>8}{'现金回撤':>8}{'回撤改善':>9}{'大跌周均':>8}")
for _,x in df.sort_values("mdd_gain",ascending=False).head(12).iterrows():
    print(f"{x['name']:<8}{x.raw:+7.3f}{x.res:+7.3f}{x.vol:8.1f}{x.vol30:8.1f}{x.vol_cash30:8.1f}{x.mdd30:8.1f}{x.mdd_cash30:8.1f}{x.mdd_gain:+9.1f}{x.crash:+8.2f}")

print("\n=== 按分散化比率（DR）排序：波动改善是否超过降仓本身 ===")
for _,x in df.sort_values("dr",ascending=False).head(8).iterrows():
    print(f"  {x['name']:<6} DR={x.dr:.3f} 组合波动{x.vol30:.1f} vs 现金对照{x.vol_cash30:.1f}（改善{x.vol_gain:+.2f}pp）原始r{x.raw:+.3f}")

print("\nDR 中位数 %.3f | 最好 %.3f"%(df.dr.median(), df.dr.max()))

res6 = json.loads((EXP/"v2_results.json").read_text(encoding="utf-8"))
res6["cross"] = {
  "hard_vol": round(annvol(hard)*100,1), "hard_mdd": round(mdd(hard)*100,1), "n_down": int(down.sum()),
  "sectors": [{k:(round(v,3) if isinstance(v,float) else v) for k,v in x.items()} for x in rows],
  "median_dr": round(float(df.dr.median()),3), "max_dr": round(float(df.dr.max()),3),
}
(EXP/"v2_results.json").write_text(json.dumps(res6,ensure_ascii=False),encoding="utf-8")
print("\nsaved")
