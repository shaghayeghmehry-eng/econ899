"""
Growth Incidence Curve (GIC): real consumption growth by household income
quintile, Canada. Path A = Survey of Household Spending (SHS) + CPI.

Usage (from the folder containing this file; in Jupyter use %run):
    python gic_canada.py explore        # compact checks of labels/concordance
    python gic_canada.py explore full   # also print every category label
    python gic_canada.py run            # single period BASE_YEAR -> END_YEAR
    python gic_canada.py multi          # all years: chained index + window GICs
    python gic_canada.py decompose      # own-basket CPI vs aggregate CPI
    python gic_canada.py quality        # StatCan quality flags on the data used
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import ROOT, RAW, CLEAN, RESULTS, YEARS
import io
import sys
import zipfile
from pathlib import Path

import pandas as pd
import requests

# ============================== CONFIG ==============================
BASE_YEAR = 2019
END_YEAR = 2023            # SHS years available: 2010-2017, 2019, 2021, 2023
GEO = "Canada"
SURVEY_YEARS = [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2017, 2019, 2021, 2023]

SHS_PID = "11100223"       # Household spending by household income quintile
CPI_PID = "18100004"       # CPI, monthly, not seasonally adjusted

# Column-name overrides (None = auto-detect)
QUINTILE_COL = None
CATEGORY_COL = None
CPI_PRODUCT_COL = None
STATISTIC_COL = None       # auto: column named "Statistic" if present

# Which value to use from the "Statistic" column. None = auto-pick the
# "average ... per household" statistic (script stops and lists the options
# if it cannot decide). Set it explicitly once you've seen the options.
STATISTIC_LABEL = None

# Nominal consumption aggregate to deflate (must exist in the SHS table)
TOTAL_CONSUMPTION_LABEL = "Total current consumption"

# SHS top-level category -> CPI product group (labels verified against the
# explore output). SHS items with no CPI counterpart (Games of chance,
# Miscellaneous expenditures, taxes, insurance, gifts) are left out of the
# weights on purpose.
CONCORDANCE = {
    "Food expenditures": "Food",
    "Shelter": "Shelter",
    "Household operations": "Household operations, furnishings and equipment",
    "Household furnishings and equipment": "Household operations, furnishings and equipment",
    "Clothing and accessories": "Clothing and footwear",
    "Transportation": "Transportation",
    "Health care": "Health and personal care",
    "Personal care": "Health and personal care",
    "Recreation": "Recreation, education and reading",
    "Education": "Recreation, education and reading",
    "Reading materials and other printed matter": "Recreation, education and reading",
    "Tobacco products and alcoholic beverages":
        "Alcoholic beverages, tobacco products and recreational cannabis",
    "Tobacco products, alcoholic beverages and cannabis for non-medical use":
        "Alcoholic beverages, tobacco products and recreational cannabis",
}

# Labels that are the same item under old/new wording. Only the first one
# with data in the base year is used (prevents double counting).
ALIAS_GROUPS = [[
    "Tobacco products and alcoholic beverages",
    "Tobacco products, alcoholic beverages and cannabis for non-medical use",
]]

ALL_LABEL = "All quintiles"
AGG_CPI_LABEL = "All-items"   # aggregate CPI used as the common deflator

# Windows (start, end) for the multi-year GIC figure. Must be years that
# exist in the SHS table (2010-2017, 2019, 2021, 2023).
WINDOWS = [(2010, 2019), (2019, 2023), (2010, 2023)]
DATA_DIR = CLEAN
OUT_DIR = RESULTS / "intermediate"
# ====================================================================

URL = "https://www150.statcan.gc.ca/n1/tbl/csv/{pid}-eng.zip"


def download_table(pid: str) -> pd.DataFrame:
    """Download a full StatCan table (cached in ./data) as a DataFrame."""
    DATA_DIR.mkdir(exist_ok=True)
    cache = DATA_DIR / f"{pid}.csv"
    if cache.exists():
        return pd.read_csv(cache, low_memory=False)
    raise FileNotFoundError(cache)
    print(f"Downloading table {pid} ...")
    r = requests.get(URL.format(pid=pid), timeout=300)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        with z.open(f"{pid}.csv") as f:
            df = pd.read_csv(f, low_memory=False)
    df.to_csv(cache, index=False)
    return df


def find_col(df, override, keywords, exclude=()):
    if override:
        return override
    for c in df.columns:
        lc = c.lower()
        if any(k in lc for k in keywords) and not any(e in lc for e in exclude):
            return c
    raise KeyError(f"Could not auto-detect column with keywords {keywords}. "
                   f"Columns: {list(df.columns)}. Set the override in CONFIG.")


def pick_statistic(df):
    """Keep only one statistic (e.g. average expenditure per household)."""
    col = STATISTIC_COL or ("Statistic" if "Statistic" in df.columns else None)
    if col is None:
        return df
    labels = df[col].dropna().unique().tolist()
    if STATISTIC_LABEL:
        chosen = STATISTIC_LABEL
    else:
        cands = [l for l in labels
                 if "average" in l.lower()
                 and not any(x in l.lower() for x in ("reporting", "error", "standard"))]
        if len(cands) != 1:
            raise ValueError("Cannot auto-pick the statistic. Options:\n  - "
                             + "\n  - ".join(labels)
                             + "\nSet STATISTIC_LABEL in CONFIG.")
        chosen = cands[0]
    print("Using statistic:", chosen)
    return df[df[col] == chosen]


# ------------------------- core computations -------------------------
def quintile_weights(shs, q_col, c_col, base_year):
    """Base-year expenditure shares by quintile over concordance categories."""
    w = shs[(shs["REF_DATE"] == base_year) & (shs[c_col].isin(CONCORDANCE))]
    w = w[[q_col, c_col, "VALUE"]].dropna()
    for group in ALIAS_GROUPS:
        present = [l for l in group
                   if ((w[c_col] == l) & (w["VALUE"] > 0)).any()]
        for extra in present[1:]:
            w = w[w[c_col] != extra]
    w["cpi_component"] = w[c_col].map(CONCORDANCE)
    w["weight"] = w["VALUE"] / w.groupby(q_col)["VALUE"].transform("sum")
    return w


def coverage_check(shs, w, q_col, c_col, base_year):
    """Share of 'total current consumption' covered by the weighted items."""
    tot = shs[(shs["REF_DATE"] == base_year)
              & (shs[c_col] == TOTAL_CONSUMPTION_LABEL)].set_index(q_col)["VALUE"]
    cov = w.groupby(q_col)["VALUE"].sum() / tot
    print("\nCoverage of total current consumption by weighted items "
          f"({base_year}); should be ~85-100%, never above 100%:")
    print((cov * 100).round(1).to_string())


def cpi_annual(cpi, p_col, years):
    cpi = cpi.copy()
    cpi["year"] = pd.to_datetime(cpi["REF_DATE"]).dt.year
    cpi = cpi[cpi["year"].isin(years)]
    return cpi.groupby([p_col, "year"])["VALUE"].mean().unstack("year")


def quintile_price_index(weights, cpi_ann, q_col, base_year, end_year):
    """Laspeyres price relative P_end/P_base per quintile (base-year weights)."""
    rel = (cpi_ann[end_year] / cpi_ann[base_year]).rename("price_relative")
    m = weights.merge(rel, left_on="cpi_component", right_index=True, how="left")
    missing = sorted(m.loc[m["price_relative"].isna(), "cpi_component"].unique())
    if missing:
        print("WARNING - CPI components not found (fix CONCORDANCE):", missing)
        m = m.dropna(subset=["price_relative"])
        m["weight"] = m["weight"] / m.groupby(q_col)["weight"].transform("sum")
    return (m.assign(x=m["weight"] * m["price_relative"])
              .groupby(q_col)["x"].sum().rename("price_index"))


def real_growth(shs, q_col, c_col, pidx, base_year, end_year):
    tot = shs[shs[c_col] == TOTAL_CONSUMPTION_LABEL]
    tot = tot.pivot_table(index=q_col, columns="REF_DATE", values="VALUE")
    out = pd.DataFrame({"nominal_base": tot[base_year],
                        "nominal_end": tot[end_year]})
    out["nominal_growth_pct"] = (out.nominal_end / out.nominal_base - 1) * 100
    out = out.join(pidx)
    out["real_growth_pct"] = (out.nominal_end / out.price_index
                              / out.nominal_base - 1) * 100
    return out


def order_quintiles(df):
    rank = {"lowest": 1, "second": 2, "third": 3, "fourth": 4, "highest": 5}
    def key(label):
        for k, v in rank.items():
            if k in str(label).lower():
                return v
        return 99
    return df.loc[sorted(df.index, key=key)]


def plot_gic(res, overall_real, base_year, end_year, path):
    import matplotlib.pyplot as plt
    labels = [f"Q{i+1}" for i in range(len(res))]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(labels, res["real_growth_pct"], marker="o", lw=2,
            label="Real (quintile-specific CPI)")
    ax.plot(labels, res["nominal_growth_pct"], marker="s", ls=":", color="grey",
            label="Nominal")
    if overall_real is not None:
        ax.axhline(overall_real, ls="--", color="firebrick",
                   label=f"All households, real ({overall_real:.1f}%)")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xlabel("Before-tax household income quintile (Q1 = lowest)")
    ax.set_ylabel("Consumption growth (%)")
    ax.set_title(f"Growth Incidence Curve, Canada, {base_year}-{end_year}")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=300)
    print("Saved", path)


# ----------------------------- commands -----------------------------
def explore(full=False):
    shs = download_table(SHS_PID)
    q_col = find_col(shs, QUINTILE_COL, ["quintile"])
    c_col = find_col(shs, CATEGORY_COL, ["expenditure", "categor", "spending"],
                     exclude=["quintile"])
    st_col = STATISTIC_COL or ("Statistic" if "Statistic" in shs.columns else None)
    if st_col:
        print("\n=== Statistic options (column '%s') ===" % st_col)
        for s in shs[st_col].dropna().unique():
            print("   -", s)
    print("\nUOM:", shs["UOM"].dropna().unique().tolist())
    print("Years:", sorted(int(y) for y in shs["REF_DATE"].unique()))
    print("Quintile labels:", shs[q_col].unique().tolist())

    cpi = download_table(CPI_PID)
    p_col = find_col(cpi, CPI_PRODUCT_COL, ["product"])

    shs_labels, cpi_labels = set(shs[c_col].unique()), set(cpi[p_col].unique())
    print("\n=== Concordance validation ===")
    print("Total label present:", TOTAL_CONSUMPTION_LABEL in shs_labels)
    print("SHS labels MISSING:", [k for k in CONCORDANCE if k not in shs_labels])
    print("CPI labels MISSING:",
          sorted({v for v in CONCORDANCE.values() if v not in cpi_labels}))

    if full:
        print("\n=== All SHS categories ===")
        for lab in shs[c_col].unique():
            print("   -", lab)
        print("\n=== All CPI product groups ===")
        for lab in cpi[p_col].unique():
            print("   -", lab)
    print("\nNext:  python gic_canada.py run")


def run():
    OUT_DIR.mkdir(exist_ok=True)
    shs = download_table(SHS_PID)
    cpi = download_table(CPI_PID)
    q_col = find_col(shs, QUINTILE_COL, ["quintile"])
    c_col = find_col(shs, CATEGORY_COL, ["expenditure", "categor", "spending"],
                     exclude=["quintile"])
    p_col = find_col(cpi, CPI_PRODUCT_COL, ["product"])

    shs = pick_statistic(shs)
    shs = shs[(shs["GEO"] == GEO)
              & (shs["REF_DATE"].isin([BASE_YEAR, END_YEAR]))]
    cpi = cpi[cpi["GEO"] == GEO]

    w = quintile_weights(shs, q_col, c_col, BASE_YEAR)
    coverage_check(shs, w, q_col, c_col, BASE_YEAR)
    ca = cpi_annual(cpi, p_col, [BASE_YEAR, END_YEAR])
    pidx = quintile_price_index(w, ca, q_col, BASE_YEAR, END_YEAR)
    res = real_growth(shs, q_col, c_col, pidx, BASE_YEAR, END_YEAR)

    overall = res.loc[ALL_LABEL, "real_growth_pct"] if ALL_LABEL in res.index else None
    res = order_quintiles(res.drop(index=ALL_LABEL, errors="ignore"))
    print("\n", res.round(2).to_string())
    if overall is not None:
        print(f"\nAll households, real growth: {overall:.2f}%")
    res.to_csv(OUT_DIR / "gic_results.csv")
    plot_gic(res, overall, BASE_YEAR, END_YEAR, OUT_DIR / "gic_canada.png")


def _group_key(label):
    rank = {"lowest": 1, "second": 2, "third": 3, "fourth": 4, "highest": 5}
    for k, v in rank.items():
        if k in str(label).lower():
            return v
    return 99


def multi():
    """All available SHS years: chained real-consumption index by quintile,
    consecutive-period results, and annualized GICs for WINDOWS."""
    import matplotlib.pyplot as plt
    OUT_DIR.mkdir(exist_ok=True)
    shs = download_table(SHS_PID)
    cpi = download_table(CPI_PID)
    q_col = find_col(shs, QUINTILE_COL, ["quintile"])
    c_col = find_col(shs, CATEGORY_COL, ["expenditure", "categor", "spending"],
                     exclude=["quintile"])
    p_col = find_col(cpi, CPI_PRODUCT_COL, ["product"])

    shs = pick_statistic(shs)
    shs = shs[(shs["GEO"] == GEO) & shs["REF_DATE"].isin(SURVEY_YEARS)]
    cpi = cpi[cpi["GEO"] == GEO]
    years = sorted(int(y) for y in shs["REF_DATE"].unique())
    print("Years used:", years)
    ca = cpi_annual(cpi, p_col, years)

    # --- consecutive periods, chained (weights = start-year of each pair) ---
    rows, factors, cover = [], {}, {}
    for a, b in zip(years[:-1], years[1:]):
        w = quintile_weights(shs, q_col, c_col, a)
        tot = shs[(shs["REF_DATE"] == a) & (shs[c_col] == TOTAL_CONSUMPTION_LABEL)
                  ].set_index(q_col)["VALUE"]
        cover[a] = (w.groupby(q_col)["VALUE"].sum() / tot * 100)
        pidx = quintile_price_index(w, ca, q_col, a, b)
        r = real_growth(shs, q_col, c_col, pidx, a, b)
        factors[(a, b)] = 1 + r["real_growth_pct"] / 100
        for g_, rr in r.iterrows():
            rows.append({"start": a, "end": b, "group": g_,
                         "nominal_growth_pct": rr["nominal_growth_pct"],
                         "price_index": rr["price_index"],
                         "real_growth_pct": rr["real_growth_pct"]})
    pairs = pd.DataFrame(rows)
    pairs.to_csv(OUT_DIR / "multi_pairs.csv", index=False)

    cov = pd.DataFrame(cover).T
    print("\nCoverage of total current consumption by weighted items (% by base year)")
    print(cov.agg(["min", "max"]).T.round(1).T.to_string())
    if (cov.max().max() > 100) or (cov.min().min() < 80):
        print("WARNING: coverage outside 80-100% in some year; check label changes.")

    # --- chained real-consumption index (first year = 100) ---
    groups = sorted(factors[(years[0], years[1])].index, key=_group_key)
    idx = pd.DataFrame(index=years, columns=groups, dtype=float)
    idx.loc[years[0]] = 100.0
    for a, b in zip(years[:-1], years[1:]):
        idx.loc[b] = idx.loc[a] * factors[(a, b)][groups]
    idx.to_csv(OUT_DIR / "real_index_chained.csv")
    print("\nChained real consumption index (%d = 100):" % years[0])
    print(idx.round(1).to_string())

    quint = [g_ for g_ in groups if g_ != ALL_LABEL]
    labels = [f"Q{i+1}" for i in range(len(quint))]

    # --- Figure 1: index over time ---
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for g_, lab in zip(quint, labels):
        ax.plot(idx.index, idx[g_], marker="o", lw=2, label=lab)
    if ALL_LABEL in idx:
        ax.plot(idx.index, idx[ALL_LABEL], ls="--", color="black", lw=1.5,
                label="All households")
    ax.axhline(100, color="grey", lw=0.8)
    ax.set_xlabel("Year (survey years only; 2018, 2020, 2022 not available)")
    ax.set_ylabel(f"Real consumption index ({years[0]} = 100)")
    ax.set_title("Real household consumption by income quintile, Canada")
    ax.legend(ncol=3)
    fig.tight_layout()
    fig.savefig(OUT_DIR / "real_index_chained.png", dpi=300)
    plt.close(fig)

    # --- Figure 2: annualized GIC per window ---
    wrows = []
    fig, ax = plt.subplots(figsize=(8, 5))
    for s, e in WINDOWS:
        if s not in idx.index or e not in idx.index:
            print(f"Skipping window {s}-{e}: year not available")
            continue
        ann = ((idx.loc[e] / idx.loc[s]) ** (1 / (e - s)) - 1) * 100
        ax.plot(labels, ann[quint].values, marker="o", lw=2, label=f"{s}-{e}")
        for g_ in groups:
            wrows.append({"window": f"{s}-{e}", "group": g_,
                          "cumulative_real_growth_pct":
                              (idx.loc[e, g_] / idx.loc[s, g_] - 1) * 100,
                          "annualized_real_growth_pct": ann[g_]})
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xlabel("Before-tax household income quintile (Q1 = lowest)")
    ax.set_ylabel("Annualized real consumption growth (%)")
    ax.set_title("Growth Incidence Curves by period, Canada")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT_DIR / "gic_windows.png", dpi=300)
    plt.close(fig)
    wdf = pd.DataFrame(wrows)
    wdf.to_csv(OUT_DIR / "gic_windows.csv", index=False)
    print("\nWindow results:")
    print(wdf.round(2).to_string(index=False))
    print("\nSaved to", OUT_DIR.resolve())


def _load_for_panel():
    shs = download_table(SHS_PID)
    cpi = download_table(CPI_PID)
    q_col = find_col(shs, QUINTILE_COL, ["quintile"])
    c_col = find_col(shs, CATEGORY_COL, ["expenditure", "categor", "spending"],
                     exclude=["quintile"])
    p_col = find_col(cpi, CPI_PRODUCT_COL, ["product"])
    shs = pick_statistic(shs)
    shs = shs[(shs["GEO"] == GEO) & shs["REF_DATE"].isin(SURVEY_YEARS)]
    cpi = cpi[cpi["GEO"] == GEO]
    return shs, cpi, q_col, c_col, p_col


def decompose():
    """Real growth with each quintile's own-basket price index vs the
    aggregate CPI (All-items). The difference is the price (basket) channel."""
    import matplotlib.pyplot as plt
    OUT_DIR.mkdir(exist_ok=True)
    shs, cpi, q_col, c_col, p_col = _load_for_panel()
    years = sorted(int(y) for y in shs["REF_DATE"].unique())
    ca = cpi_annual(cpi, p_col, years)
    if AGG_CPI_LABEL not in ca.index:
        raise KeyError(f"'{AGG_CPI_LABEL}' not found in CPI table; set AGG_CPI_LABEL.")
    agg = ca.loc[AGG_CPI_LABEL]

    own_px, own_real, agg_real = {}, {}, {}
    for a, b in zip(years[:-1], years[1:]):
        w = quintile_weights(shs, q_col, c_col, a)
        pidx = quintile_price_index(w, ca, q_col, a, b)
        r = real_growth(shs, q_col, c_col, pidx, a, b)
        nom = r["nominal_end"] / r["nominal_base"]
        own_px[(a, b)] = r["price_index"]
        own_real[(a, b)] = nom / r["price_index"]
        agg_real[(a, b)] = nom / (agg[b] / agg[a])

    groups = sorted(own_px[(years[0], years[1])].index, key=_group_key)

    def chain(d):
        df = pd.DataFrame(index=years, columns=groups, dtype=float)
        df.loc[years[0]] = 1.0
        for a, b in zip(years[:-1], years[1:]):
            df.loc[b] = df.loc[a] * d[(a, b)][groups]
        return df

    px_own, re_own, re_agg = chain(own_px), chain(own_real), chain(agg_real)

    rows = []
    for s, e in WINDOWS:
        if s not in px_own.index or e not in px_own.index:
            print(f"Skipping window {s}-{e}: year not available")
            continue
        n = e - s
        for g_ in groups:
            ro = ((re_own.loc[e, g_] / re_own.loc[s, g_]) ** (1 / n) - 1) * 100
            ra = ((re_agg.loc[e, g_] / re_agg.loc[s, g_]) ** (1 / n) - 1) * 100
            rows.append({
                "window": f"{s}-{e}", "group": g_,
                "inflation_own_pct": (px_own.loc[e, g_] / px_own.loc[s, g_] - 1) * 100,
                "inflation_allitems_pct": (agg[e] / agg[s] - 1) * 100,
                "real_ann_own_pct": ro,
                "real_ann_aggCPI_pct": ra,
                "price_channel_pp_per_yr": ro - ra,
            })
    df = pd.DataFrame(rows)
    df.to_csv(OUT_DIR / "decomposition.csv", index=False)
    print("\nPrice-channel decomposition (annualized real growth, % per year).")
    print("price_channel_pp_per_yr < 0 means the quintile faced MORE inflation than average.\n")
    print(df.round(2).to_string(index=False))

    quint = [g_ for g_ in groups if g_ != ALL_LABEL]
    labels = [f"Q{i+1}" for i in range(len(quint))]
    fig, ax = plt.subplots(figsize=(8, 5))
    for win, sub in df.groupby("window", sort=False):
        sub = sub.set_index("group").loc[quint]
        ax.plot(labels, sub["price_channel_pp_per_yr"].values, marker="o", lw=2,
                label=win)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xlabel("Before-tax household income quintile (Q1 = lowest)")
    ax.set_ylabel("Own-basket minus aggregate-CPI real growth (pp / year)")
    ax.set_title("Price (basket) channel by quintile, Canada")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT_DIR / "price_channel.png", dpi=300)
    plt.close(fig)
    print("\nSaved to", OUT_DIR.resolve())


def quality():
    """Show StatCan quality flags (STATUS / SYMBOL) on the cells we use."""
    OUT_DIR.mkdir(exist_ok=True)
    shs = download_table(SHS_PID)
    q_col = find_col(shs, QUINTILE_COL, ["quintile"])
    c_col = find_col(shs, CATEGORY_COL, ["expenditure", "categor", "spending"],
                     exclude=["quintile"])
    shs = pick_statistic(shs)
    shs = shs[(shs["GEO"] == GEO) & shs["REF_DATE"].isin(SURVEY_YEARS)]
    for col in ("STATUS", "SYMBOL"):
        if col in shs.columns:
            print(f"\n=== {col} values (whole table, {GEO}) ===")
            print(shs[col].value_counts(dropna=False).to_string())
    if "STATUS" not in shs.columns:
        print("No STATUS column in this table.")
        return
    rel = shs[shs[c_col].isin(list(CONCORDANCE) + [TOTAL_CONSUMPTION_LABEL])].copy()
    rel["flag"] = rel["STATUS"].fillna("").astype(str).str.strip()
    flagged = rel[rel["flag"] != ""]
    print(f"\nCells used in the analysis: {len(rel)}; with a STATUS flag: {len(flagged)}")

    tot = rel[rel[c_col] == TOTAL_CONSUMPTION_LABEL]
    piv = tot.pivot_table(index=q_col, columns="REF_DATE", values="flag",
                          aggfunc="first").fillna("")
    piv = piv.replace("", "-")
    print(f"\nFlags on '{TOTAL_CONSUMPTION_LABEL}' (rows: quintile, cols: year; '-' = no flag):")
    print(piv.to_string())

    print("\nFlagged cells per year (all categories used):")
    print(flagged.groupby("REF_DATE").size().to_string() or "none")
    flagged[["REF_DATE", q_col, c_col, "VALUE", "flag"]].sort_values(
        ["REF_DATE", q_col]).to_csv(OUT_DIR / "quality_flags.csv", index=False)
    print("\nFull list saved to", (OUT_DIR / "quality_flags.csv").resolve())
    print("Look up the meaning of the codes in the table's footnotes on the "
          "StatCan page (typically E = use with caution, F = too unreliable).")


if __name__ == "__main__":
    RESULTS.mkdir(exist_ok=True)
    multi()
    decompose()
    quality()
