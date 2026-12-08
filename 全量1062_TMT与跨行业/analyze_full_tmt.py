"""Expanded Full-TMT (1,062 stocks: 321 core pool + 741 SW Electronics/Telecom/Computer)
2023-2026 Dual-Basis Price Correlation & Finer Clustering Analysis.
Data source: 100% Wind Excel Add-in (S_DQ_Close).
"""
import datetime as dt
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from sklearn.metrics import silhouette_score

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
ORIG_CSV = BASE_DIR.parent / "correlation_2023_2026" / "data" / "wind_weekly_close.csv"
EXT_CSV = DATA_DIR / "wind_weekly_ext741_close.csv"


def main():
    u = json.loads((DATA_DIR / "universe_full.json").read_text(encoding="utf-8"))
    stocks = u["stocks"]
    indices = u["indices"]
    meta = {s["code"]: s for s in stocks}
    stock_codes = [s["code"] for s in stocks]
    idx_codes = [x["code"] for x in indices]

    df1 = pd.read_csv(ORIG_CSV, index_col=0, parse_dates=True)
    df2 = pd.read_csv(EXT_CSV, index_col=0, parse_dates=True)
    df = pd.concat([df1, df2], axis=1)
    df = df.loc[:, ~df.columns.duplicated()].sort_index()
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
        df.loc[df[c] <= 0, c] = np.nan

    df.index.name = "date"
    df.to_csv(DATA_DIR / "wind_weekly_1062_close.csv", encoding="utf-8-sig")

    px = df[[c for c in stock_codes if c in df.columns]].copy()
    idx_px = df[[c for c in idx_codes if c in df.columns]].copy()

    # Drop A-share full-week holidays
    a_cols = [c for c in px.columns if not c.endswith(".HK")]
    a_diff = px[a_cols].diff()
    active_a = px[a_cols].notna() & px[a_cols].shift(1).notna()
    zero_frac = ((a_diff == 0) & active_a).sum(axis=1) / active_a.sum(axis=1).replace(0, np.nan)
    holiday_weeks = zero_frac[zero_frac > 0.80].index.tolist()
    print(f"Dropped {len(holiday_weeks)} A-share full-week holidays: {[d.strftime('%Y-%m-%d') for d in holiday_weeks]}")

    px_clean = px.drop(index=holiday_weeks)
    idx_clean = idx_px.drop(index=holiday_weeks)
    ret_w = px_clean.pct_change(fill_method=None)
    idx_ret_w = idx_clean.pct_change(fill_method=None)

    # Trim first 2 IPO return weeks for post-2023-02 IPOs
    for c in ret_w.columns:
        fv = px_clean[c].first_valid_index()
        if fv is not None and fv > pd.Timestamp("2023-02-01"):
            vdates = ret_w[c].dropna().index
            if len(vdates) > 2:
                ret_w.loc[vdates[:2], c] = np.nan

    ret_w = ret_w.iloc[1:].clip(lower=-0.60, upper=1.20)
    idx_ret_w = idx_ret_w.iloc[1:]

    # Equal-weight Full-TMT pool factor & OLS residuals
    pool_ret = ret_w.mean(axis=1)
    resid_w = pd.DataFrame(index=ret_w.index, columns=ret_w.columns, dtype=float)
    betas, r2s = {}, {}
    for c in ret_w.columns:
        y = ret_w[c]
        mask = y.notna() & pool_ret.notna()
        if int(mask.sum()) < 15:
            betas[c] = None
            r2s[c] = None
            continue
        xv = pool_ret[mask].values
        yv = y[mask].values
        xm, ym = xv.mean(), yv.mean()
        vx = float(np.sum((xv - xm) ** 2))
        beta = float(np.sum((xv - xm) * (yv - ym)) / vx)
        alpha = float(ym - beta * xm)
        eps = yv - (alpha + beta * xv)
        ss_tot = float(np.sum((yv - ym) ** 2))
        r2 = 1.0 - float(np.sum(eps ** 2)) / ss_tot if ss_tot > 1e-12 else 0.0
        resid_w.loc[mask, c] = eps
        betas[c] = round(beta, 4)
        r2s[c] = round(max(0.0, r2), 4)

    idx_corr = {ix: round(float(pool_ret.corr(idx_ret_w[ix])), 4) for ix in idx_ret_w.columns}
    avg_r2 = round(float(np.nanmean([v for v in r2s.values() if v is not None])), 4)
    print("Full-TMT pool factor corr with benchmarks:", idx_corr, "| avg R^2:", avg_r2)

    valid_weeks = ret_w.notna().sum()
    core_codes = [c for c in stock_codes if c in valid_weeks and valid_weeks[c] >= 100]
    short_codes = [c for c in stock_codes if c in valid_weeks and 20 <= valid_weeks[c] < 100]
    tiny_codes = [c for c in stock_codes if c not in valid_weeks or valid_weeks[c] < 20]
    print(f"Split: Core(>=100w)={len(core_codes)}, Short(20-99w)={len(short_codes)}, Tiny(<20w)={len(tiny_codes)}")

    # Compute correlation matrices
    corr_raw = ret_w.corr(min_periods=20)
    corr_res = resid_w.corr(min_periods=20)
    notna_mat = ret_w.notna().astype(int).values
    overlap_df = pd.DataFrame(notna_mat.T @ notna_mat, index=ret_w.columns, columns=ret_w.columns)

    years = [2023, 2024, 2025, 2026]
    yr_res = {y: resid_w[resid_w.index.year == y].corr(min_periods=20) for y in years}

    # Ward clustering on core stocks (residual correlation distance)
    mat = corr_res.loc[core_codes, core_codes].values.copy()
    np.fill_diagonal(mat, 1.0)
    mat = np.clip(np.nan_to_num(mat, nan=0.0), -1.0, 1.0)
    dist = np.sqrt(np.clip(2.0 * (1.0 - mat), 0.0, 4.0))
    np.fill_diagonal(dist, 0.0)
    Z = linkage(squareform(dist, checks=False), method="ward")

    k_eval = {}
    for k in range(16, 29):
        labs = fcluster(Z, t=k, criterion="maxclust")
        sil = float(silhouette_score(dist, labs, metric="precomputed"))
        cnts = Counter(labs)
        # Also compute weighted avg intra-cluster residual corr
        intra_sum, w_sum = 0.0, 0
        for lab_id in set(labs):
            idxs = [i for i, l in enumerate(labs) if l == lab_id]
            if len(idxs) > 1:
                sub = mat[np.ix_(idxs, idxs)]
                iu = np.triu_indices(len(idxs), k=1)
                intra_sum += float(np.mean(sub[iu])) * len(idxs)
                w_sum += len(idxs)
        k_eval[k] = {
            "silhouette": round(sil, 4),
            "weighted_intra_res": round(intra_sum / w_sum, 4),
            "min_size": min(cnts.values()),
            "max_size": max(cnts.values()),
        }
    print("K evaluation (16..28):")
    for k, v in k_eval.items():
        print(f"  K={k}: sil={v['silhouette']}, intra_res={v['weighted_intra_res']}, min={v['min_size']}, max={v['max_size']}")

    # Select K in [20, 26] that maximizes silhouette while keeping min_size >= 10
    candidates = [k for k in range(20, 27) if k_eval[k]["min_size"] >= 10]
    if not candidates:
        candidates = list(range(20, 25))
    best_k = max(candidates, key=lambda k: k_eval[k]["silhouette"])
    print(f"Selected K = {best_k} (sil={k_eval[best_k]['silhouette']}, min_size={k_eval[best_k]['min_size']})")

    labels = fcluster(Z, t=best_k, criterion="maxclust")
    raw_clusters = {}
    for c, lab in zip(core_codes, labels):
        raw_clusters.setdefault(int(lab), []).append(c)

    cluster_list = []
    for old_id, members in raw_clusters.items():
        sub_res = corr_res.loc[members, members].values
        sub_raw = corr_raw.loc[members, members].values
        n = len(members)
        iu = np.triu_indices(n, k=1)
        mean_res = float(np.nanmean(sub_res[iu])) if n > 1 else 1.0
        mean_raw = float(np.nanmean(sub_raw[iu])) if n > 1 else 1.0

        cent = []
        for idx_m, c in enumerate(members):
            others = [j for j in range(n) if j != idx_m]
            cr = float(np.nanmean(sub_res[idx_m, others])) if others else 1.0
            cw = float(np.nanmean(sub_raw[idx_m, others])) if others else 1.0
            cent.append((c, cr, cw))
        cent.sort(key=lambda x: x[1], reverse=True)

        sw_cnt = Counter(meta[c]["sw_l1"] for c in members)
        in_321_cnt = sum(1 for c in members if meta[c]["in_core_321"])
        l2_321 = Counter(meta[c]["l2"] for c in members if meta[c]["in_core_321"] and meta[c]["l2"])

        cluster_list.append({
            "size": n,
            "in_321_cnt": in_321_cnt,
            "new_741_cnt": n - in_321_cnt,
            "in_321_pct": round(in_321_cnt / n * 100, 1),
            "mean_res_r": round(mean_res, 4),
            "mean_raw_r": round(mean_raw, 4),
            "sw_dist": dict(sw_cnt.most_common()),
            "l2_321_top": l2_321.most_common(3),
            "members_ranked": cent,
        })

    cluster_list.sort(key=lambda x: x["mean_res_r"], reverse=True)
    stock_to_cluster = {}
    for idx, cl in enumerate(cluster_list, start=1):
        cl["id"] = f"F{idx}"
        dom_sw = list(cl["sw_dist"].keys())[0]
        cl["name"] = f"{dom_sw}·集群{idx}"
        for c, cr, cw in cl["members_ranked"]:
            stock_to_cluster[c] = {"cluster_id": cl["id"], "is_core": True, "cent_res": round(cr, 4), "cent_raw": round(cw, 4)}

    # Cluster index series
    cl_ids = [cl["id"] for cl in cluster_list]
    cl_raw_df = pd.DataFrame({cl["id"]: ret_w[[m[0] for m in cl["members_ranked"]]].mean(axis=1) for cl in cluster_list})
    cl_res_df = pd.DataFrame({cl["id"]: resid_w[[m[0] for m in cl["members_ranked"]]].mean(axis=1) for cl in cluster_list})

    # Assign short-history stocks (20-99w)
    for c in short_codes:
        best_id, best_r = None, -2.0
        for cid in cl_ids:
            common = resid_w[c].dropna().index.intersection(cl_res_df[cid].dropna().index)
            if len(common) >= 20:
                r = float(resid_w.loc[common, c].corr(cl_res_df.loc[common, cid]))
                if r > best_r:
                    best_r, best_id = r, cid
        if best_id:
            common = ret_w[c].dropna().index.intersection(cl_raw_df[best_id].dropna().index)
            rw = float(ret_w.loc[common, c].corr(cl_raw_df.loc[common, best_id])) if len(common) >= 20 else None
            stock_to_cluster[c] = {"cluster_id": best_id, "is_core": False, "cent_res": round(best_r, 4),
                                   "cent_raw": round(rw, 4) if rw is not None else None}

    cl_corr_raw = cl_raw_df[cl_ids].corr()
    cl_corr_res = cl_res_df[cl_ids].corr()
    cl_yr_res = {y: cl_res_df[cl_res_df.index.year == y][cl_ids].corr() for y in years}

    # Negative cluster pairs
    neg_cl_pairs = []
    for i in range(len(cl_ids)):
        for j in range(i + 1, len(cl_ids)):
            c1, c2 = cl_ids[i], cl_ids[j]
            rr = float(cl_corr_res.loc[c1, c2])
            if rr <= -0.25:
                yv = {str(y): round(float(cl_yr_res[y].loc[c1, c2]), 3) for y in years}
                neg_yrs = sum(1 for v in yv.values() if v < -0.10)
                neg_cl_pairs.append({
                    "c1": c1, "c2": c2, "res_r": round(rr, 4), "raw_r": round(float(cl_corr_raw.loc[c1, c2]), 4),
                    "yearly": yv, "neg_years": neg_yrs,
                })
    neg_cl_pairs.sort(key=lambda x: x["res_r"])

    # Fast vectorized pair stats over all core pairs (>=120w)
    ov_core = overlap_df.loc[core_codes, core_codes].values
    rr_core = corr_res.loc[core_codes, core_codes].values
    rw_core = corr_raw.loc[core_codes, core_codes].values
    iu = np.triu_indices(len(core_codes), k=1)
    mask_120 = (ov_core[iu] >= 120) & np.isfinite(rr_core[iu]) & np.isfinite(rw_core[iu])
    rr_v = rr_core[iu][mask_120]
    rw_v = rw_core[iu][mask_120]
    i_idx = iu[0][mask_120]
    j_idx = iu[1][mask_120]
    ov_v = ov_core[iu][mask_120]

    dist_stats = {
        "total_core_pairs_ge120w": int(len(rr_v)),
        "raw": {
            "mean": round(float(np.mean(rw_v)), 4), "median": round(float(np.median(rw_v)), 4),
            "min": round(float(np.min(rw_v)), 4), "max": round(float(np.max(rw_v)), 4),
            "lt_0": int(np.sum(rw_v < 0)), "lt_neg0_1": int(np.sum(rw_v <= -0.10)),
        },
        "residual": {
            "mean": round(float(np.mean(rr_v)), 4), "median": round(float(np.median(rr_v)), 4),
            "min": round(float(np.min(rr_v)), 4), "max": round(float(np.max(rr_v)), 4),
            "lt_neg0_25": int(np.sum(rr_v <= -0.25)), "lt_neg0_30": int(np.sum(rr_v <= -0.30)),
            "lt_neg0_35": int(np.sum(rr_v <= -0.35)),
        },
    }
    print("Pairwise distribution (1062 full TMT):", json.dumps(dist_stats, ensure_ascii=False))

    def top_pairs_by(arr, n_top, ascending=True):
        order = np.argsort(arr)[:n_top] if ascending else np.argsort(arr)[-n_top:][::-1]
        out = []
        for idx_k in order:
            c1, c2 = core_codes[i_idx[idx_k]], core_codes[j_idx[idx_k]]
            same_ah = (meta[c1]["name"].replace("光缆", "") == meta[c2]["name"].replace("光缆", ""))
            yv = {str(y): (round(float(yr_res[y].loc[c1, c2]), 3) if pd.notna(yr_res[y].loc[c1, c2]) else None) for y in years}
            out.append({
                "c1": c1, "n1": meta[c1]["name"], "sw1": meta[c1]["sw_l1"], "cl1": stock_to_cluster[c1]["cluster_id"], "in321_1": meta[c1]["in_core_321"],
                "c2": c2, "n2": meta[c2]["name"], "sw2": meta[c2]["sw_l1"], "cl2": stock_to_cluster[c2]["cluster_id"], "in321_2": meta[c2]["in_core_321"],
                "ov": int(ov_v[idx_k]), "res_r": round(float(rr_v[idx_k]), 4), "raw_r": round(float(rw_v[idx_k]), 4),
                "yr_res": yv, "neg_yrs": sum(1 for v in yv.values() if v is not None and v < -0.05),
                "same_ah": same_ah,
            })
        return out

    top_neg_res = top_pairs_by(rr_v, 100, ascending=True)
    top_pos_raw = top_pairs_by(rw_v, 100, ascending=False)
    top_pos_res = top_pairs_by(rr_v, 100, ascending=False)

    # Per-stock top 12 pos/neg peers (compact for fast HTML)
    stock_peers = {}
    all_valid_codes = [c for c in stock_codes if c in corr_res.index and valid_weeks.get(c, 0) >= 20]
    for c in all_valid_codes:
        min_ov = min(60, max(20, int(0.7 * valid_weeks[c])))
        ovs = overlap_df.loc[c]
        rrs = corr_res.loc[c]
        rws = corr_raw.loc[c]
        mask = (ovs >= min_ov) & rrs.notna() & (ovs.index != c)
        cand = rrs[mask]
        if len(cand) == 0:
            continue
        pos12 = cand.nlargest(12)
        neg12 = cand.nsmallest(12)
        stock_peers[c] = {
            "pos": [[o, meta[o]["name"], meta[o]["sw_l1"], stock_to_cluster.get(o, {}).get("cluster_id", "-"),
                     round(float(pos12[o]), 3), round(float(rws[o]), 3), int(ovs[o])] for o in pos12.index],
            "neg": [[o, meta[o]["name"], meta[o]["sw_l1"], stock_to_cluster.get(o, {}).get("cluster_id", "-"),
                     round(float(neg12[o]), 3), round(float(rws[o]), 3), int(ovs[o])] for o in neg12.index],
        }

    # Print all clusters with top 12 stocks so we can inspect & name them accurately!
    print(f"\n=== ALL {len(cluster_list)} DISCOVERED CLUSTERS (1,062 FULL TMT) ===")
    for cl in cluster_list:
        top12 = ", ".join(meta[m[0]]["name"] for m in cl["members_ranked"][:12])
        print(f"  {cl['id']} | n={cl['size']} (原321占{cl['in_321_cnt']}只/{cl['in_321_pct']}%) | "
              f"res={cl['mean_res_r']:.3f} raw={cl['mean_raw_r']:.3f} | SW={cl['sw_dist']} | TOP12: {top12}")

    print("\n=== TOP 15 NEGATIVE CLUSTER PAIRS (RESIDUAL) ===")
    for p in neg_cl_pairs[:15]:
        print(f"  {p['c1']} <-> {p['c2']} | res={p['res_r']:.3f} raw={p['raw_r']:.3f} | {p['neg_years']}/4年负 | {p['yearly']}")

    # Save payload for naming + HTML dashboard
    clusters_json = []
    for cl in cluster_list:
        short_m = [c for c in short_codes if stock_to_cluster.get(c, {}).get("cluster_id") == cl["id"]]
        clusters_json.append({
            "id": cl["id"], "name": cl["name"], "size": cl["size"], "short_size": len(short_m),
            "in_321_cnt": cl["in_321_cnt"], "new_741_cnt": cl["new_741_cnt"], "in_321_pct": cl["in_321_pct"],
            "mean_res_r": cl["mean_res_r"], "mean_raw_r": cl["mean_raw_r"],
            "sw_dist": cl["sw_dist"], "l2_321_top": cl["l2_321_top"],
            "members": [
                {"code": c, "name": meta[c]["name"], "sw": meta[c]["sw_l1"], "l2": meta[c]["l2"],
                 "in321": meta[c]["in_core_321"], "w": int(valid_weeks[c]),
                 "cr": round(cr, 3), "cw": round(cw, 3), "beta": betas.get(c), "r2": r2s.get(c), "core": True}
                for c, cr, cw in cl["members_ranked"]
            ] + [
                {"code": c, "name": meta[c]["name"], "sw": meta[c]["sw_l1"], "l2": meta[c]["l2"],
                 "in321": meta[c]["in_core_321"], "w": int(valid_weeks[c]),
                 "cr": stock_to_cluster[c]["cent_res"], "cw": stock_to_cluster[c]["cent_raw"],
                 "beta": betas.get(c), "r2": r2s.get(c), "core": False}
                for c in short_m
            ],
        })

    payload = {
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "date_range": [ret_w.index[0].strftime("%Y-%m-%d"), ret_w.index[-1].strftime("%Y-%m-%d")],
        "weekly_periods": int(len(ret_w)),
        "universe_counts": {"total": len(stock_codes), "orig_321": 321, "ext_741": 741,
                            "core": len(core_codes), "short": len(short_codes), "tiny": len(tiny_codes)},
        "pool_factor": {"avg_r2": avg_r2, "benchmark_corr": idx_corr},
        "dist_stats": dist_stats,
        "k_eval": k_eval,
        "clusters": clusters_json,
        "cluster_matrix": {
            "ids": cl_ids,
            "names": [cl["name"] for cl in cluster_list],
            "res": [[round(float(cl_corr_res.loc[r, c]), 3) for c in cl_ids] for r in cl_ids],
            "raw": [[round(float(cl_corr_raw.loc[r, c]), 3) for c in cl_ids] for r in cl_ids],
        },
        "neg_cluster_pairs": neg_cl_pairs,
        "top_neg_res_pairs": top_neg_res,
        "top_pos_raw_pairs": top_pos_raw,
        "top_pos_res_pairs": top_pos_res,
        "stock_index": [
            {"code": s["code"], "name": s["name"], "sw": s["sw_l1"], "l2": s["l2"], "in321": s["in_core_321"],
             "w": int(valid_weeks.get(s["code"], 0)), "cl": stock_to_cluster.get(s["code"], {}).get("cluster_id", "-"),
             "beta": betas.get(s["code"]), "r2": r2s.get(s["code"])}
            for s in stocks
        ],
        "stock_peers": stock_peers,
    }
    (DATA_DIR / "analysis_full_results.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    # Export raw CSVs (will update cluster names after inspection)
    cl_corr_res.round(4).to_csv(EXPORT_DIR / "cluster_corr_residual_full.csv", encoding="utf-8-sig")
    cl_corr_raw.round(4).to_csv(EXPORT_DIR / "cluster_corr_raw_full.csv", encoding="utf-8-sig")
    pd.DataFrame(top_neg_res).to_csv(EXPORT_DIR / "top_negative_pairs_residual_full.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(top_pos_raw).to_csv(EXPORT_DIR / "top_positive_pairs_raw_full.csv", index=False, encoding="utf-8-sig")
    print("Saved analysis_full_results.json successfully.")


if __name__ == "__main__":
    main()
