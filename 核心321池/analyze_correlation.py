"""TMT Stock Pool (2023-2026) Dual-Basis Price Correlation & Clustering Analysis.
Data source: 100% Wind (wind_weekly_close.csv from Wind Excel Add-in + 2026 daily from TMT日度涨跌幅.xlsx).
"""
import datetime as dt
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
import openpyxl
import pandas as pd
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.spatial.distance import squareform
from sklearn.metrics import silhouette_score

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
EXPORT_DIR = BASE_DIR / "exports"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
TMT_XLSX = BASE_DIR.parents[1] / "TMT日度涨跌幅.xlsx"


def load_universe():
    u = json.loads((DATA_DIR / "universe.json").read_text(encoding="utf-8"))
    stocks = u["stocks"]
    indices = u["indices"]
    meta = {s["code"]: s for s in stocks}
    return stocks, indices, meta


def load_weekly_returns(stock_codes, idx_codes):
    df = pd.read_csv(DATA_DIR / "wind_weekly_close.csv", index_col=0, parse_dates=True)
    df = df.sort_index()
    for c in df.columns:
        df[c] = pd.to_numeric(df[c], errors="coerce")
        df.loc[df[c] <= 0, c] = np.nan

    # Separate stocks and indices
    px = df[[c for c in stock_codes if c in df.columns]].copy()
    idx_px = df[[c for c in idx_codes if c in df.columns]].copy()

    # Detect full-market A-share holiday weeks (where >80% of active A-shares have exact 0 price change)
    a_cols = [c for c in px.columns if not c.endswith(".HK")]
    a_diff = px[a_cols].diff()
    active_a = px[a_cols].notna() & px[a_cols].shift(1).notna()
    zero_frac = ((a_diff == 0) & active_a).sum(axis=1) / active_a.sum(axis=1).replace(0, np.nan)
    holiday_weeks = zero_frac[zero_frac > 0.80].index.tolist()
    print(f"Detected {len(holiday_weeks)} A-share full-week holidays (dropped before pct_change): "
          f"{[d.strftime('%Y-%m-%d') for d in holiday_weeks]}")

    px_clean = px.drop(index=holiday_weeks)
    idx_clean = idx_px.drop(index=holiday_weeks)

    # Compute weekly percentage returns without forward-filling missing IPO dates
    ret = px_clean.pct_change(fill_method=None)
    idx_ret = idx_clean.pct_change(fill_method=None)

    # Trim first 2 return observations after IPO for stocks that IPO'd after 2023-02-01
    # (prevents first-week IPO limit-up / stabilization noise from distorting correlations)
    for c in ret.columns:
        first_valid = px_clean[c].first_valid_index()
        if first_valid is not None and first_valid > pd.Timestamp("2023-02-01"):
            valid_ret_dates = ret[c].dropna().index
            if len(valid_ret_dates) > 2:
                ret.loc[valid_ret_dates[:2], c] = np.nan

    # Drop the very first row (all NaN)
    ret = ret.iloc[1:]
    idx_ret = idx_ret.iloc[1:]

    # Winsorize extreme weekly returns (> +120% or < -60%) just for safety check — report if any exist
    extreme_cnt = int(((ret > 1.2) | (ret < -0.6)).sum().sum())
    if extreme_cnt > 0:
        print(f"Note: {extreme_cnt} stock-week observations outside [-60%, +120%], winsorizing to [-60%, +120%] for correlation robustness.")
        ret = ret.clip(lower=-0.60, upper=1.20)

    return ret, idx_ret, holiday_weeks


def load_2026_daily_returns(stock_codes):
    wb = openpyxl.load_workbook(TMT_XLSX, read_only=True, data_only=True)
    tables = {name: list(wb[name].values) for name in ("日收盘价", "日换手率")}
    wb.close()

    date_cols = {v.date(): i for i, v in enumerate(tables["日收盘价"][1]) if isinstance(v, dt.datetime)}
    turn_cols = {v.date(): i for i, v in enumerate(tables["日换手率"][1]) if isinstance(v, dt.datetime)}
    price_rows = {str(r[4]).strip(): r for r in tables["日收盘价"][2:] if r[4]}
    turn_rows = {str(r[4]).strip(): r for r in tables["日换手率"][2:] if r[4]}

    all_dates = sorted(date_cols.keys())
    data = {}
    for c in stock_codes:
        pr = price_rows.get(c)
        tr = turn_rows.get(c)
        if not pr or not tr:
            continue
        ser = {}
        for d in all_dates:
            pi = date_cols[d]
            ti = turn_cols.get(d)
            if ti is None:
                continue
            pv = pr[pi]
            tv = tr[ti]
            if isinstance(pv, (int, float)) and pv > 0 and isinstance(tv, (int, float)) and tv > 0:
                ser[pd.Timestamp(d)] = float(pv)
        if len(ser) >= 20:
            data[c] = pd.Series(ser)

    px_d = pd.DataFrame(data).sort_index()
    # Keep days where at least 50% of active A-shares traded
    a_cols = [c for c in px_d.columns if not c.endswith(".HK")]
    valid_days = px_d[a_cols].notna().sum(axis=1) >= (len(a_cols) * 0.5)
    px_d = px_d.loc[valid_days]
    ret_d = px_d.pct_change(fill_method=None).iloc[1:]
    print(f"Loaded 2026 Wind daily returns: {ret_d.shape[0]} trading days x {ret_d.shape[1]} stocks")
    return ret_d


def compute_residuals(ret: pd.DataFrame):
    """Regress each stock's return on the equal-weighted TMT pool return R_pool(t)."""
    pool_ret = ret.mean(axis=1)
    resid = pd.DataFrame(index=ret.index, columns=ret.columns, dtype=float)
    betas = {}
    r2s = {}
    for c in ret.columns:
        y = ret[c]
        mask = y.notna() & pool_ret.notna()
        n = int(mask.sum())
        if n < 15:
            betas[c] = np.nan
            r2s[c] = np.nan
            continue
        xv = pool_ret[mask].values
        yv = y[mask].values
        xm, ym = xv.mean(), yv.mean()
        var_x = np.sum((xv - xm) ** 2)
        if var_x <= 1e-12:
            betas[c] = np.nan
            r2s[c] = np.nan
            continue
        beta = float(np.sum((xv - xm) * (yv - ym)) / var_x)
        alpha = float(ym - beta * xm)
        pred = alpha + beta * xv
        eps = yv - pred
        ss_tot = float(np.sum((yv - ym) ** 2))
        ss_res = float(np.sum(eps ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 1e-12 else 0.0
        resid.loc[mask, c] = eps
        betas[c] = round(beta, 4)
        r2s[c] = round(max(0.0, r2), 4)
    return pool_ret, resid, betas, r2s


def cluster_core_stocks(corr_res: pd.DataFrame, corr_raw: pd.DataFrame, meta: dict):
    """Hierarchical clustering on core stocks using Ward linkage on residual correlation distance."""
    codes = list(corr_res.columns)
    mat = corr_res.loc[codes, codes].values.copy()
    np.fill_diagonal(mat, 1.0)
    mat = np.nan_to_num(mat, nan=0.0)
    mat = np.clip(mat, -1.0, 1.0)
    # Euclidean distance on correlation sphere: d = sqrt(2 * (1 - r))
    dist = np.sqrt(np.clip(2.0 * (1.0 - mat), 0.0, 4.0))
    np.fill_diagonal(dist, 0.0)
    condensed = squareform(dist, checks=False)
    Z = linkage(condensed, method="ward")

    # Evaluate K from 8 to 16 via silhouette score on precomputed distance
    scores = {}
    for k in range(8, 17):
        labels = fcluster(Z, t=k, criterion="maxclust")
        sil = float(silhouette_score(dist, labels, metric="precomputed"))
        # Also check cluster size balance (avoid tiny 1-2 stock clusters dominating)
        cnts = Counter(labels)
        min_sz = min(cnts.values())
        scores[k] = {"silhouette": round(sil, 4), "min_size": min_sz, "sizes": sorted(cnts.values(), reverse=True)}
    print("Clustering K evaluation:", json.dumps(scores, ensure_ascii=False))

    # Pick K in [10, 14] maximizing silhouette (with reasonable granularity for 280+ TMT stocks)
    best_k = max(range(10, 15), key=lambda k: scores[k]["silhouette"])
    print(f"Selected K = {best_k} (silhouette = {scores[best_k]['silhouette']})")
    labels = fcluster(Z, t=best_k, criterion="maxclust")

    # Build cluster profiles
    clusters = {}
    for code, lab in zip(codes, labels):
        clusters.setdefault(int(lab), []).append(code)

    # Sort clusters by intra-cluster mean residual correlation descending
    cluster_list = []
    for old_id, members in clusters.items():
        sub_res = corr_res.loc[members, members].values
        sub_raw = corr_raw.loc[members, members].values
        n = len(members)
        if n > 1:
            iu = np.triu_indices(n, k=1)
            mean_res = float(np.nanmean(sub_res[iu]))
            mean_raw = float(np.nanmean(sub_raw[iu]))
        else:
            mean_res = 1.0
            mean_raw = 1.0

        l1_cnt = Counter(meta[c]["l1"] for c in members)
        l2_cnt = Counter(meta[c]["l2"] for c in members if meta[c]["l2"])
        l3_cnt = Counter(meta[c]["l3"] for c in members if meta[c]["l3"])
        top_l1 = l1_cnt.most_common(2)
        top_l2 = l2_cnt.most_common(3)
        top_l3 = l3_cnt.most_common(3)

        # Rank members by their average residual correlation to other members in the same cluster (centrality)
        member_centrality = []
        for idx_m, c in enumerate(members):
            if n > 1:
                others = [j for j in range(n) if j != idx_m]
                cent_res = float(np.nanmean(sub_res[idx_m, others]))
                cent_raw = float(np.nanmean(sub_raw[idx_m, others]))
            else:
                cent_res, cent_raw = 1.0, 1.0
            member_centrality.append((c, cent_res, cent_raw))
        member_centrality.sort(key=lambda x: x[1], reverse=True)

        # Auto-generate descriptive cluster name
        dom_l1 = top_l1[0][0] if top_l1 else "综合"
        dom_l2_names = [x[0] for x in top_l2[:2]]
        dom_l3_names = [x[0] for x in top_l3[:2]]
        if dom_l2_names:
            label_tag = "/".join(dom_l2_names)
        elif dom_l3_names:
            label_tag = "/".join(dom_l3_names)
        else:
            label_tag = dom_l1

        cluster_list.append({
            "old_id": old_id,
            "dom_l1": dom_l1,
            "label_tag": label_tag,
            "size": n,
            "mean_res_r": round(mean_res, 4),
            "mean_raw_r": round(mean_raw, 4),
            "l1_dist": dict(l1_cnt),
            "l2_top": top_l2,
            "l3_top": top_l3,
            "members_ranked": member_centrality,
        })

    cluster_list.sort(key=lambda x: x["mean_res_r"], reverse=True)
    # Assign clean IDs C1..CK and disambiguate duplicate label_tags
    used_names = Counter()
    for idx, cl in enumerate(cluster_list, start=1):
        cl["id"] = f"C{idx}"
        base_name = f"{cl['dom_l1']}·{cl['label_tag']}"
        used_names[base_name] += 1
        if used_names[base_name] > 1:
            # Add top L3 or top stock to disambiguate
            extra = cl["l3_top"][0][0] if cl["l3_top"] else meta[cl["members_ranked"][0][0]]["name"]
            cl["name"] = f"{base_name}({extra})"
        else:
            cl["name"] = base_name

    return cluster_list, scores


def main():
    stocks, indices, meta = load_universe()
    stock_codes = [s["code"] for s in stocks]
    idx_codes = [x["code"] for x in indices]

    ret_w, idx_ret_w, holiday_weeks = load_weekly_returns(stock_codes, idx_codes)
    ret_d26 = load_2026_daily_returns(stock_codes)

    # Compute weekly pool factor & residuals
    pool_ret_w, resid_w, betas_w, r2s_w = compute_residuals(ret_w)
    pool_ret_d26, resid_d26, betas_d26, r2s_d26 = compute_residuals(ret_d26)

    # Check pool factor correlation with benchmark indices
    idx_corr = {}
    for ix in idx_ret_w.columns:
        common = pool_ret_w.dropna().index.intersection(idx_ret_w[ix].dropna().index)
        idx_corr[ix] = round(float(pool_ret_w.loc[common].corr(idx_ret_w.loc[common, ix])), 4)
    print("TMT equal-weight pool weekly return correlation with benchmarks:", idx_corr)
    print(f"Average R^2 explained by TMT pool factor (weekly): {np.nanmean(list(r2s_w.values())):.3f}")

    # Partition stocks by valid weekly count
    valid_weeks = ret_w.notna().sum()
    core_codes = [c for c in stock_codes if c in valid_weeks and valid_weeks[c] >= 100]
    short_codes = [c for c in stock_codes if c in valid_weeks and 20 <= valid_weeks[c] < 100]
    tiny_codes = [c for c in stock_codes if c not in valid_weeks or valid_weeks[c] < 20]
    print(f"Universe split: Core(>=100w)={len(core_codes)}, Short(20-99w)={len(short_codes)}, Tiny(<20w)={len(tiny_codes)}")

    # Full pairwise correlation matrices (min_periods=20 for general lookup)
    corr_raw_all = ret_w.corr(min_periods=20)
    corr_res_all = resid_w.corr(min_periods=20)
    corr_raw_d26 = ret_d26.corr(min_periods=40)
    corr_res_d26 = resid_d26.corr(min_periods=40)

    # Yearly sub-period correlation matrices (2023, 2024, 2025, 2026)
    years = [2023, 2024, 2025, 2026]
    yr_raw = {}
    yr_res = {}
    for y in years:
        sub_r = ret_w[ret_w.index.year == y]
        sub_e = resid_w[resid_w.index.year == y]
        yr_raw[y] = sub_r.corr(min_periods=20)
        yr_res[y] = sub_e.corr(min_periods=20)

    # Overlap counts matrix
    notna_mat = ret_w.notna().astype(int).values
    overlap_mat = notna_mat.T @ notna_mat
    overlap_df = pd.DataFrame(overlap_mat, index=ret_w.columns, columns=ret_w.columns)

    # Cluster core stocks
    core_corr_res = corr_res_all.loc[core_codes, core_codes]
    core_corr_raw = corr_raw_all.loc[core_codes, core_codes]
    clusters, k_eval = cluster_core_stocks(core_corr_res, core_corr_raw, meta)

    # Map each core stock to its cluster
    stock_to_cluster = {}
    for cl in clusters:
        for c, cent_res, cent_raw in cl["members_ranked"]:
            stock_to_cluster[c] = {
                "cluster_id": cl["id"],
                "cluster_name": cl["name"],
                "is_core": True,
                "cent_res_r": round(cent_res, 4),
                "cent_raw_r": round(cent_raw, 4),
            }

    # Compute cluster equal-weighted raw & residual return series
    cl_raw_df = pd.DataFrame({cl["id"]: ret_w[[m[0] for m in cl["members_ranked"]]].mean(axis=1) for cl in clusters})
    cl_res_df = pd.DataFrame({cl["id"]: resid_w[[m[0] for m in cl["members_ranked"]]].mean(axis=1) for cl in clusters})
    cl_raw_d26_df = pd.DataFrame({cl["id"]: ret_d26[[m[0] for m in cl["members_ranked"] if m[0] in ret_d26.columns]].mean(axis=1) for cl in clusters})
    cl_res_d26_df = pd.DataFrame({cl["id"]: resid_d26[[m[0] for m in cl["members_ranked"] if m[0] in resid_d26.columns]].mean(axis=1) for cl in clusters})

    # Assign short-history stocks (20-99 weeks) to their nearest cluster by residual correlation with cluster index
    for c in short_codes:
        best_cl = None
        best_r = -2.0
        for cl in clusters:
            s1 = resid_w[c]
            s2 = cl_res_df[cl["id"]]
            common = s1.dropna().index.intersection(s2.dropna().index)
            if len(common) >= 20:
                r = float(s1.loc[common].corr(s2.loc[common]))
                if r > best_r:
                    best_r = r
                    best_cl = cl
        if best_cl is not None:
            s_raw = ret_w[c]
            s_cl_raw = cl_raw_df[best_cl["id"]]
            common = s_raw.dropna().index.intersection(s_cl_raw.dropna().index)
            r_raw = float(s_raw.loc[common].corr(s_cl_raw.loc[common])) if len(common) >= 20 else np.nan
            stock_to_cluster[c] = {
                "cluster_id": best_cl["id"],
                "cluster_name": best_cl["name"],
                "is_core": False,
                "cent_res_r": round(best_r, 4),
                "cent_raw_r": round(r_raw, 4) if pd.notna(r_raw) else None,
            }

    # Cluster-vs-Cluster correlation matrices (raw & residual, weekly & 2026 daily)
    cl_ids = [cl["id"] for cl in clusters]
    cl_corr_raw = cl_raw_df[cl_ids].corr()
    cl_corr_res = cl_res_df[cl_ids].corr()
    cl_corr_res_d26 = cl_res_d26_df[cl_ids].corr()
    cl_corr_raw_d26 = cl_raw_d26_df[cl_ids].corr()

    # Yearly cluster-vs-cluster residual correlations for stability check
    cl_yr_res = {y: cl_res_df[cl_res_df.index.year == y][cl_ids].corr() for y in years}

    # Identify Negative-Correlated Cluster Pairs (Seesaw Groups!)
    cl_by_id = {cl["id"]: cl for cl in clusters}
    neg_cluster_pairs = []
    pos_cluster_pairs = []
    for i in range(len(cl_ids)):
        for j in range(i + 1, len(cl_ids)):
            c1, c2 = cl_ids[i], cl_ids[j]
            r_res = float(cl_corr_res.loc[c1, c2])
            r_raw = float(cl_corr_raw.loc[c1, c2])
            r_res_d26 = float(cl_corr_res_d26.loc[c1, c2])
            yr_vals = {str(y): round(float(cl_yr_res[y].loc[c1, c2]), 3) for y in years}
            neg_years = sum(1 for v in yr_vals.values() if v < -0.10)
            pos_years = sum(1 for v in yr_vals.values() if v > 0.15)
            rec = {
                "c1": c1, "c1_name": cl_by_id[c1]["name"], "c1_size": cl_by_id[c1]["size"],
                "c2": c2, "c2_name": cl_by_id[c2]["name"], "c2_size": cl_by_id[c2]["size"],
                "res_r": round(r_res, 4),
                "raw_r": round(r_raw, 4),
                "res_r_d26": round(r_res_d26, 4),
                "yearly_res_r": yr_vals,
                "neg_years": neg_years,
                "pos_years": pos_years,
            }
            if r_res <= -0.20:
                neg_cluster_pairs.append(rec)
            elif r_res >= 0.25:
                pos_cluster_pairs.append(rec)
    neg_cluster_pairs.sort(key=lambda x: x["res_r"])
    pos_cluster_pairs.sort(key=lambda x: x["res_r"], reverse=True)

    # L2 Sub-sector correlation matrix (sectors with >= 4 core stocks)
    l2_groups = {}
    for c in core_codes:
        l2 = meta[c]["l2"] or meta[c]["l1"]
        l2_groups.setdefault(l2, []).append(c)
    major_l2 = [k for k, v in sorted(l2_groups.items(), key=lambda x: -len(x[1])) if len(v) >= 4]
    l2_raw_df = pd.DataFrame({k: ret_w[l2_groups[k]].mean(axis=1) for k in major_l2})
    l2_res_df = pd.DataFrame({k: resid_w[l2_groups[k]].mean(axis=1) for k in major_l2})
    l2_corr_raw = l2_raw_df.corr()
    l2_corr_res = l2_res_df.corr()

    # Extract Top Positive & Top Negative Stock Pairs (Core pool, overlap >= 120 weeks)
    def safe_val(df, a, b):
        if a in df.index and b in df.columns:
            v = df.loc[a, b]
            return round(float(v), 4) if pd.notna(v) else None
        return None

    pair_records = []
    n_core = len(core_codes)
    for i in range(n_core):
        c1 = core_codes[i]
        for j in range(i + 1, n_core):
            c2 = core_codes[j]
            ov = int(overlap_df.loc[c1, c2])
            if ov < 120:
                continue
            r_raw = float(corr_raw_all.loc[c1, c2])
            r_res = float(corr_res_all.loc[c1, c2])
            if math.isnan(r_raw) or math.isnan(r_res):
                continue
            pair_records.append((c1, c2, ov, r_raw, r_res))

    # Distribution stats across all core pairs
    all_raw_vals = np.array([p[3] for p in pair_records])
    all_res_vals = np.array([p[4] for p in pair_records])
    dist_stats = {
        "total_core_pairs_ge120w": len(pair_records),
        "raw": {
            "mean": round(float(np.mean(all_raw_vals)), 4),
            "median": round(float(np.median(all_raw_vals)), 4),
            "p10": round(float(np.percentile(all_raw_vals, 10)), 4),
            "p90": round(float(np.percentile(all_raw_vals, 90)), 4),
            "min": round(float(np.min(all_raw_vals)), 4),
            "max": round(float(np.max(all_raw_vals)), 4),
            "gt_0_6": int(np.sum(all_raw_vals >= 0.6)),
            "gt_0_7": int(np.sum(all_raw_vals >= 0.7)),
            "lt_0": int(np.sum(all_raw_vals < 0.0)),
            "lt_neg0_1": int(np.sum(all_raw_vals <= -0.1)),
        },
        "residual": {
            "mean": round(float(np.mean(all_res_vals)), 4),
            "median": round(float(np.median(all_res_vals)), 4),
            "p10": round(float(np.percentile(all_res_vals, 10)), 4),
            "p90": round(float(np.percentile(all_res_vals, 90)), 4),
            "min": round(float(np.min(all_res_vals)), 4),
            "max": round(float(np.max(all_res_vals)), 4),
            "gt_0_5": int(np.sum(all_res_vals >= 0.5)),
            "lt_neg0_25": int(np.sum(all_res_vals <= -0.25)),
            "lt_neg0_30": int(np.sum(all_res_vals <= -0.30)),
        },
    }
    print("Pairwise correlation distribution:", json.dumps(dist_stats, ensure_ascii=False, indent=2))

    def enrich_pair(p):
        c1, c2, ov, r_raw, r_res = p
        # Exclude A/H dual-listed same company from "interesting pairs" flag (still mark it!)
        same_company = (meta[c1]["name"].replace("光缆", "") == meta[c2]["name"].replace("光缆", ""))
        yr_r_res = {str(y): safe_val(yr_res[y], c1, c2) for y in years}
        yr_r_raw = {str(y): safe_val(yr_raw[y], c1, c2) for y in years}
        neg_yrs = sum(1 for v in yr_r_res.values() if v is not None and v < -0.05)
        pos_yrs = sum(1 for v in yr_r_res.values() if v is not None and v > 0.20)
        return {
            "c1": c1, "n1": meta[c1]["name"], "l1_1": meta[c1]["l1"], "l2_1": meta[c1]["l2"], "cl1": stock_to_cluster[c1]["cluster_id"],
            "c2": c2, "n2": meta[c2]["name"], "l1_2": meta[c2]["l1"], "l2_2": meta[c2]["l2"], "cl2": stock_to_cluster[c2]["cluster_id"],
            "overlap_w": ov,
            "raw_r": round(r_raw, 4),
            "res_r": round(r_res, 4),
            "raw_r_d26": safe_val(corr_raw_d26, c1, c2),
            "res_r_d26": safe_val(corr_res_d26, c1, c2),
            "yr_res": yr_r_res,
            "yr_raw": yr_r_raw,
            "neg_yrs": neg_yrs,
            "pos_yrs": pos_yrs,
            "same_company_ah": same_company,
        }

    top_pos_raw = [enrich_pair(p) for p in sorted(pair_records, key=lambda x: x[3], reverse=True)[:80]]
    top_pos_res = [enrich_pair(p) for p in sorted(pair_records, key=lambda x: x[4], reverse=True)[:80]]
    top_neg_res = [enrich_pair(p) for p in sorted(pair_records, key=lambda x: x[4])[:80]]
    top_neg_raw = [enrich_pair(p) for p in sorted(pair_records, key=lambda x: x[3])[:50]]

    # Per-stock top 15 positive & top 15 negative peers (for interactive dashboard stock lookup!)
    stock_peers = {}
    for c in stock_codes:
        if c not in corr_res_all.index or valid_weeks.get(c, 0) < 20:
            continue
        # Require overlap >= min(60, 0.7 * valid_weeks[c])
        min_ov = min(60, max(20, int(0.7 * valid_weeks[c])))
        ovs = overlap_df.loc[c]
        valid_others = [o for o in corr_res_all.columns if o != c and ovs[o] >= min_ov and pd.notna(corr_res_all.loc[c, o])]
        rows_res = [(o, float(corr_res_all.loc[c, o]), float(corr_raw_all.loc[c, o]), int(ovs[o])) for o in valid_others]
        pos_res_top = sorted(rows_res, key=lambda x: x[1], reverse=True)[:15]
        neg_res_top = sorted(rows_res, key=lambda x: x[1])[:15]
        pos_raw_top = sorted(rows_res, key=lambda x: x[2], reverse=True)[:15]
        stock_peers[c] = {
            "pos_res": [{"code": o, "name": meta[o]["name"], "l1": meta[o]["l1"], "l2": meta[o]["l2"],
                         "cl": stock_to_cluster.get(o, {}).get("cluster_id", "-"),
                         "res_r": round(rr, 3), "raw_r": round(rw, 3), "ov": ov,
                         "res_d26": safe_val(corr_res_d26, c, o)} for o, rr, rw, ov in pos_res_top],
            "neg_res": [{"code": o, "name": meta[o]["name"], "l1": meta[o]["l1"], "l2": meta[o]["l2"],
                         "cl": stock_to_cluster.get(o, {}).get("cluster_id", "-"),
                         "res_r": round(rr, 3), "raw_r": round(rw, 3), "ov": ov,
                         "res_d26": safe_val(corr_res_d26, c, o)} for o, rr, rw, ov in neg_res_top],
            "pos_raw": [{"code": o, "name": meta[o]["name"], "l1": meta[o]["l1"], "l2": meta[o]["l2"],
                         "cl": stock_to_cluster.get(o, {}).get("cluster_id", "-"),
                         "res_r": round(rr, 3), "raw_r": round(rw, 3), "ov": ov,
                         "raw_d26": safe_val(corr_raw_d26, c, o)} for o, rr, rw, ov in pos_raw_top],
        }

    # Weekly vs 2026 Daily consistency check across all core pairs
    w26_vals, d26_vals = [], []
    for c1, c2, ov, _, _ in pair_records[:5000]:
        v1 = safe_val(yr_res[2026], c1, c2)
        v2 = safe_val(corr_res_d26, c1, c2)
        if v1 is not None and v2 is not None:
            w26_vals.append(v1)
            d26_vals.append(v2)
    wd_consistency = round(float(np.corrcoef(w26_vals, d26_vals)[0, 1]), 4) if len(w26_vals) > 50 else None
    print(f"2026 Weekly vs 2026 Daily residual correlation consistency (5000 pairs): r = {wd_consistency}")

    # ── Export CSVs ──────────────────────────────────────────────────────────
    # 1. Stock cluster assignments
    stock_rows = []
    for s in stocks:
        c = s["code"]
        cl_info = stock_to_cluster.get(c, {})
        vw = int(valid_weeks.get(c, 0))
        status = "核心聚类(>=100周)" if vw >= 100 else ("次新归属(20-99周)" if vw >= 20 else "样本不足(<20周)")
        stock_rows.append({
            "代码": c,
            "名称": s["name"],
            "一级目录": s["l1"],
            "二级目录": s["l2"],
            "三级目录": s["l3"],
            "有效周数": vw,
            "样本状态": status,
            "所属强相关组ID": cl_info.get("cluster_id", ""),
            "所属强相关组名": cl_info.get("cluster_name", ""),
            "组内残差中心度": cl_info.get("cent_res_r", ""),
            "组内原始中心度": cl_info.get("cent_raw_r", ""),
            "对科技池Beta": betas_w.get(c, ""),
            "科技池因子解释度R2": r2s_w.get(c, ""),
        })
    pd.DataFrame(stock_rows).to_csv(EXPORT_DIR / "stock_clusters.csv", index=False, encoding="utf-8-sig")

    # 2. Cluster summary
    cl_summary_rows = []
    for cl in clusters:
        reps = [f"{meta[m[0]]['name']}({m[0]})" for m in cl["members_ranked"][:6]]
        cl_summary_rows.append({
            "组ID": cl["id"],
            "组名": cl["name"],
            "主导一级目录": cl["dom_l1"],
            "核心成员数": cl["size"],
            "组内平均残差相关": cl["mean_res_r"],
            "组内平均原始相关": cl["mean_raw_r"],
            "代表龙头": "、".join(reps),
            "主要二级目录": " / ".join(f"{k}({v})" for k, v in cl["l2_top"]),
        })
    pd.DataFrame(cl_summary_rows).to_csv(EXPORT_DIR / "cluster_summary.csv", index=False, encoding="utf-8-sig")

    # 3. Cluster-vs-Cluster correlation matrices
    cl_corr_res.round(4).to_csv(EXPORT_DIR / "cluster_corr_residual.csv", encoding="utf-8-sig")
    cl_corr_raw.round(4).to_csv(EXPORT_DIR / "cluster_corr_raw.csv", encoding="utf-8-sig")

    # 4. Top Negative & Positive pairs CSV
    def pairs_to_df(plist):
        rows = []
        for p in plist:
            rows.append({
                "股票1代码": p["c1"], "股票1名称": p["n1"], "股票1一级": p["l1_1"], "股票1二级": p["l2_1"], "股票1分组": p["cl1"],
                "股票2代码": p["c2"], "股票2名称": p["n2"], "股票2一级": p["l1_2"], "股票2二级": p["l2_2"], "股票2分组": p["cl2"],
                "重叠周数": p["overlap_w"], "残差相关(23-26周)": p["res_r"], "原始相关(23-26周)": p["raw_r"],
                "残差相关(26日校验)": p["res_r_d26"], "原始相关(26日校验)": p["raw_r_d26"],
                "2023残差r": p["yr_res"]["2023"], "2024残差r": p["yr_res"]["2024"],
                "2025残差r": p["yr_res"]["2025"], "2026残差r": p["yr_res"]["2026"],
                "负相关年数": p["neg_yrs"], "同公司AH": p["same_company_ah"],
            })
        return pd.DataFrame(rows)

    pairs_to_df(top_neg_res).to_csv(EXPORT_DIR / "top_negative_pairs_residual.csv", index=False, encoding="utf-8-sig")
    pairs_to_df(top_pos_raw).to_csv(EXPORT_DIR / "top_positive_pairs_raw.csv", index=False, encoding="utf-8-sig")
    pairs_to_df(top_pos_res).to_csv(EXPORT_DIR / "top_positive_pairs_residual.csv", index=False, encoding="utf-8-sig")
    pairs_to_df(top_neg_raw).to_csv(EXPORT_DIR / "top_negative_pairs_raw.csv", index=False, encoding="utf-8-sig")

    # 5. Full JSON payload for HTML dashboard & report writing
    clusters_json = []
    for cl in clusters:
        short_members = [c for c in short_codes if stock_to_cluster.get(c, {}).get("cluster_id") == cl["id"]]
        clusters_json.append({
            "id": cl["id"],
            "name": cl["name"],
            "dom_l1": cl["dom_l1"],
            "size": cl["size"],
            "short_size": len(short_members),
            "mean_res_r": cl["mean_res_r"],
            "mean_raw_r": cl["mean_raw_r"],
            "l1_dist": cl["l1_dist"],
            "l2_top": cl["l2_top"],
            "l3_top": cl["l3_top"],
            "members": [
                {
                    "code": c, "name": meta[c]["name"], "l1": meta[c]["l1"], "l2": meta[c]["l2"], "l3": meta[c]["l3"],
                    "weeks": int(valid_weeks[c]), "cent_res": round(cr, 3), "cent_raw": round(cw, 3),
                    "beta": betas_w.get(c), "r2": r2s_w.get(c), "is_core": True,
                }
                for c, cr, cw in cl["members_ranked"]
            ] + [
                {
                    "code": c, "name": meta[c]["name"], "l1": meta[c]["l1"], "l2": meta[c]["l2"], "l3": meta[c]["l3"],
                    "weeks": int(valid_weeks[c]),
                    "cent_res": stock_to_cluster[c]["cent_res_r"],
                    "cent_raw": stock_to_cluster[c]["cent_raw_r"],
                    "beta": betas_w.get(c), "r2": r2s_w.get(c), "is_core": False,
                }
                for c in short_members
            ],
        })

    payload = {
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "data_source": "Wind 官方复权行情（2023-2026周频 S_DQ_Close + 2026日频 TMT日度涨跌幅.xlsx）",
        "date_range_weekly": [ret_w.index[0].strftime("%Y-%m-%d"), ret_w.index[-1].strftime("%Y-%m-%d")],
        "weekly_periods": int(len(ret_w)),
        "daily_2026_periods": int(len(ret_d26)),
        "holiday_weeks_dropped": [d.strftime("%Y-%m-%d") for d in holiday_weeks],
        "universe_counts": {
            "total": len(stock_codes),
            "core_ge100w": len(core_codes),
            "short_20_99w": len(short_codes),
            "tiny_lt20w": len(tiny_codes),
        },
        "pool_factor": {
            "avg_r2_weekly": round(float(np.nanmean(list(r2s_w.values()))), 4),
            "benchmark_corr": idx_corr,
            "weekly_vs_daily26_consistency": wd_consistency,
        },
        "dist_stats": dist_stats,
        "clusters": clusters_json,
        "cluster_matrix": {
            "ids": cl_ids,
            "names": [cl_by_id[i]["name"] for i in cl_ids],
            "res": [[round(float(cl_corr_res.loc[r, c]), 3) for c in cl_ids] for r in cl_ids],
            "raw": [[round(float(cl_corr_raw.loc[r, c]), 3) for c in cl_ids] for r in cl_ids],
            "res_d26": [[round(float(cl_corr_res_d26.loc[r, c]), 3) for c in cl_ids] for r in cl_ids],
            "raw_d26": [[round(float(cl_corr_raw_d26.loc[r, c]), 3) for c in cl_ids] for r in cl_ids],
        },
        "l2_matrix": {
            "names": major_l2,
            "counts": [len(l2_groups[k]) for k in major_l2],
            "res": [[round(float(l2_corr_res.loc[r, c]), 3) for c in major_l2] for r in major_l2],
            "raw": [[round(float(l2_corr_raw.loc[r, c]), 3) for c in major_l2] for r in major_l2],
        },
        "neg_cluster_pairs": neg_cluster_pairs,
        "pos_cluster_pairs": pos_cluster_pairs,
        "top_neg_res_pairs": top_neg_res,
        "top_neg_raw_pairs": top_neg_raw,
        "top_pos_raw_pairs": top_pos_raw,
        "top_pos_res_pairs": top_pos_res,
        "stock_index": [
            {
                "code": s["code"], "name": s["name"], "l1": s["l1"], "l2": s["l2"], "l3": s["l3"],
                "weeks": int(valid_weeks.get(s["code"], 0)),
                "cl": stock_to_cluster.get(s["code"], {}).get("cluster_id", "-"),
                "cl_name": stock_to_cluster.get(s["code"], {}).get("cluster_name", "样本不足"),
                "beta": betas_w.get(s["code"]),
                "r2": r2s_w.get(s["code"]),
            }
            for s in stocks
        ],
        "stock_peers": stock_peers,
    }
    (DATA_DIR / "analysis_results.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    # Print executive summary to stdout
    print("\n=== DISCOVERED STRONG POSITIVE CLUSTERS ===")
    for cl in clusters_json:
        reps = ", ".join(m["name"] for m in cl["members"][:5])
        print(f"  {cl['id']} | {cl['name']} (n={cl['size']}+{cl['short_size']}次新) | "
              f"mean_res_r={cl['mean_res_r']:.3f} | mean_raw_r={cl['mean_raw_r']:.3f} | 龙头: {reps}")

    print("\n=== TOP NEGATIVE-CORRELATED CLUSTER PAIRS (SEESAW / RESIDUAL) ===")
    for p in neg_cluster_pairs[:12]:
        print(f"  {p['c1']}({p['c1_name']}) <-> {p['c2']}({p['c2_name']}) | "
              f"res_r={p['res_r']:.3f} | raw_r={p['raw_r']:.3f} | 26日={p['res_r_d26']:.3f} | "
              f"逐年={p['yearly_res_r']} ({p['neg_years']}/4年负)")

    print("\n=== TOP 10 NEGATIVE-CORRELATED STOCK PAIRS (RESIDUAL, >=120w) ===")
    for p in top_neg_res[:10]:
        print(f"  {p['n1']}({p['c1']},{p['l2_1']}) <-> {p['n2']}({p['c2']},{p['l2_2']}) | "
              f"res_r={p['res_r']:.3f} | raw_r={p['raw_r']:.3f} | 26日={p['res_r_d26']} | 负年数={p['neg_yrs']}/4")


if __name__ == "__main__":
    main()
