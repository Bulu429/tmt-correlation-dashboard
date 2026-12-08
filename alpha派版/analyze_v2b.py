"""v2 补充：口径稳健性与组合实现结果"""
import json, math
from pathlib import Path
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
P1062 = ROOT / "全量1062_TMT与跨行业"
EXP = BASE / "exports"
ANN = math.sqrt(52.0)

def load(csv, uni):
    df = pd.read_csv(csv, index_col=0, parse_dates=True).sort_index()
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce"); df.loc[df[c] <= 0, c] = np.nan
    u = json.loads(Path(uni).read_text(encoding="utf-8"))
    codes=[s["code"] for s in u["stocks"]]; ic=[x["code"] for x in u["indices"]]
    px=df[[c for c in codes if c in df.columns]].copy(); ipx=df[[c for c in ic if c in df.columns]].copy()
    a=[c for c in px.columns if not c.endswith(".HK")]
    d=px[a].diff(); act=px[a].notna()&px[a].shift(1).notna()
    zf=((d==0)&act).sum(axis=1)/act.sum(axis=1).replace(0,np.nan)
    hol=zf[zf>0.80].index.tolist()
    pxc=px.drop(index=hol); ipxc=ipx.drop(index=hol)
    r=pxc.pct_change(fill_method=None); ir=ipxc.pct_change(fill_method=None)
    for c in r.columns:
        fv=pxc[c].first_valid_index()
        if fv is not None and fv>pd.Timestamp("2023-02-01"):
            vd=r[c].dropna().index
            if len(vd)>2: r.loc[vd[:2],c]=np.nan
    return r.iloc[1:].clip(lower=-0.60,upper=1.20), ir.iloc[1:], u

r6, ir6, u6 = load(P1062/"data"/"wind_weekly_1062_close.csv", P1062/"data"/"universe_full.json")
d6 = json.loads((P1062/"data"/"analysis_full_results.json").read_text(encoding="utf-8"))
res = json.loads((EXP/"v2_results.json").read_text(encoding="utf-8"))

core = [c for c in [s["code"] for s in u6["stocks"]] if c in r6.columns and r6[c].notna().sum()>=100]
members = {cl["id"]: [m["code"] for m in cl["members"] if m.get("core",True)] for cl in d6["clusters"]}
fids = [cl["id"] for cl in d6["clusters"]]
names = {cl["id"]: cl["name"] for cl in d6["clusters"]}
market = ir6["881001.WI"].reindex(r6.index)

mv = pd.read_csv(P1062/"data"/"wind_mv_1062.csv")
norm = lambda s: s.split(".")[0].lstrip("0")
mvd = {norm(c): v for c, v in zip(mv["code"], mv["mv_yi"])}
mvser = pd.Series({c: mvd.get(norm(c), np.nan) for c in core}, dtype=float)

def ew(cols):
    cols=[c for c in cols if c in r6.columns]
    return r6[cols].mean(axis=1) if cols else pd.Series(np.nan,index=r6.index)

# ---- SMB 变体 ------------------------------------------------------
med = mvser.median()
smb_med = ew(mvser[mvser<=med].index) - ew(mvser[mvser>=med].index)
q1,q2 = mvser.quantile(1/3), mvser.quantile(2/3)
smb_ter = ew(mvser[mvser<=q1].index) - ew(mvser[mvser>=q2].index)
pool6 = r6.mean(axis=1)

def resid_on(facs):
    X = np.column_stack([np.ones(len(r6))]+[f.values for f in facs])
    out={}
    for c in core:
        y=r6[c].values; m=np.isfinite(y)&np.isfinite(X).all(axis=1)
        if m.sum()<30: continue
        b,*_=np.linalg.lstsq(X[m],y[m],rcond=None)
        s=pd.Series(np.nan,index=r6.index); s.loc[m]=y[m]-X[m]@b; out[c]=s
    return pd.DataFrame(out)

print("build variants...")
V = {
  "M1": resid_on([pool6]),
  "M2": resid_on([market]),
  "M3": resid_on([market, smb_ter]),
  "M3_med": resid_on([market, smb_med]),
  "M3g": resid_on([market, (ir6["399006.SZ"].reindex(r6.index)+ir6["000688.SH"].reindex(r6.index))/2]),
}
def cmat(df):
    s={k: df[[c for c in v if c in df.columns]].mean(axis=1) for k,v in members.items()}
    return pd.DataFrame(s)[fids].corr()
Cmats={k: cmat(v) for k,v in V.items()}

print("M3 variant check F5-F14:", round(float(Cmats["M3"].loc["F5","F14"]),3),
      "| median split:", round(float(Cmats["M3_med"].loc["F5","F14"]),3),
      "| growth:", round(float(Cmats["M3g"].loc["F5","F14"]),3))

# ---- 全 276 对：多头降波动 vs 多空对冲效果 -------------------------
def annvol(s): return float(s.std()*ANN)
def mddm(s):
    nav=(1+s.fillna(0)).cumprod(); return float((nav/nav.cummax()-1).min())

rows=[]
for i in range(len(fids)):
    for j in range(i+1,len(fids)):
        a,b=fids[i],fids[j]
        A,B = ew(members[a]), ew(members[b])
        m = A.notna()&B.notna()&market.notna()
        A2,B2,Rm = A[m],B[m],market[m]
        rho = float(A2.corr(B2))
        vA,vB = annvol(A2),annvol(B2)
        p50 = 0.5*A2+0.5*B2
        # beta-neutral：以 A 为多头，用 B 做对冲，h=beta(A on B)
        h = float(np.cov(A2,B2)[0,1]/np.var(B2,ddof=1))
        spr = A2 - h*B2
        # 单因子市场对冲：A - beta_m*market
        bm = float(np.cov(A2,Rm)[0,1]/np.var(Rm,ddof=1))
        spr_m = A2 - bm*Rm
        rows.append(dict(a=a,b=b,raw=round(rho,3),
            r_m1=round(float(Cmats["M1"].loc[a,b]),3),
            r_m2=round(float(Cmats["M2"].loc[a,b]),3),
            r_m3=round(float(Cmats["M3"].loc[a,b]),3),
            vol_a=round(vA*100,2), vol_b=round(vB*100,2),
            vol50=round(annvol(p50)*100,2),
            red_pct=round((1-annvol(p50)/((vA+vB)/2))*100,1),
            mdd50=round(mddm(p50)*100,1),
            hedge_h=round(h,2),
            spr_vol=round(annvol(spr)*100,2),
            spr_cut=round((1-annvol(spr)/vA)*100,1),
            mkt_cut=round((1-annvol(spr_m)/vA)*100,1),
            impl_vol=round(math.sqrt(0.25*vA**2+0.25*vB**2+0.5*vA*vB*float(Cmats["M1"].loc[a,b]))*100,2)))
pdf=pd.DataFrame(rows)
pdf.to_csv(EXP/"all_pairs_v2.csv",index=False,encoding="utf-8-sig")

print("\n--- 多头组合：降波动最好的 10 对（50/50 等权多头）---")
for _,x in pdf.nlargest(10,"red_pct").iterrows():
    print(f"  {x.a}-{x.b}: raw {x.raw:+.3f} | 波动 {x.vol_a:.1f}/{x.vol_b:.1f}→{x.vol50:.1f} | 降 {x.red_pct:+.1f}%")

print("\n--- 多空对冲：对冲后波动最低的 10 对（A 多头、B 动态对冲）---")
for _,x in pdf.nsmallest(10,"spr_vol").iterrows():
    print(f"  {x.a}-{x.b}: raw {x.raw:+.3f} | A波动 {x.vol_a:.1f} → 对冲后 {x.spr_vol:.1f} | 削减 {x.spr_cut:.1f}% | h={x.hedge_h}")

print("\n--- 关键对照：F5-F14 ---")
x=pdf[(pdf.a=="F5")&(pdf.b=="F14")].iloc[0]
print(x.to_dict())

print("\n--- 口径分布 ---")
for k in ["r_m1","r_m2","r_m3"]:
    v=pdf[k].values
    print(f"  {k}: mean {v.mean():+.3f}, p5 {np.percentile(v,5):+.3f}, min {v.min():+.3f}, <=-0.30 的对数 {(v<=-0.30).sum()}, <=-0.50 的对数 {(v<=-0.50).sum()}")

# ---- 写回 ----------------------------------------------------------
res["robustness"] = {
    "F5_F14": {"M1": round(float(Cmats["M1"].loc["F5","F14"]),3),
               "M2": round(float(Cmats["M2"].loc["F5","F14"]),3),
               "M3": round(float(Cmats["M3"].loc["F5","F14"]),3),
               "M3_median_split": round(float(Cmats["M3_med"].loc["F5","F14"]),3),
               "M3_growth": round(float(Cmats["M3g"].loc["F5","F14"]),3)},
    "dist": {k: {"mean": round(float(pdf[k].mean()),3),
                 "p5": round(float(np.percentile(pdf[k],5)),3),
                 "min": round(float(pdf[k].min()),3),
                 "le_m30": int((pdf[k]<=-0.30).sum()),
                 "le_m50": int((pdf[k]<=-0.50).sum())} for k in ["r_m1","r_m2","r_m3"]},
    "best_long_only": [{"a":x.a,"b":x.b,"red":x.red_pct,"vol50":x.vol50} for _,x in pdf.nlargest(10,"red_pct").iterrows()],
    "best_hedge": [{"a":x.a,"b":x.b,"spr_vol":x.spr_vol,"cut":x.spr_cut,"raw":x.raw} for _,x in pdf.nsmallest(10,"spr_vol").iterrows()],
    "f5f14_detail": {k: (float(v) if isinstance(v,(int,float,np.floating)) else v) for k,v in x.to_dict().items()},
    "median_reduction": round(float(pdf["red_pct"].median()),1),
    "max_reduction": round(float(pdf["red_pct"].max()),1),
}
(EXP/"v2_results.json").write_text(json.dumps(res,ensure_ascii=False),encoding="utf-8")
print("\nsaved. median long-only vol reduction:", round(float(pdf["red_pct"].median()),1), "% | max:", round(float(pdf["red_pct"].max()),1), "%")
