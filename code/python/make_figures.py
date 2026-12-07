"""Step 5 - Publication figures (PNG 300 dpi + vector PDF)."""
import json
import numpy as np, pandas as pd, openpyxl
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import rns_config as C
from etap_summary import YEARS as EY

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Liberation Serif", "DejaVu Serif"], "font.size": 8.5,
    "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False,
    "axes.labelsize": 8.5, "axes.titlesize": 9, "legend.fontsize": 7.5, "legend.frameon": False,
    "xtick.labelsize": 8, "ytick.labelsize": 8, "xtick.direction": "out", "ytick.direction": "out",
    "lines.linewidth": 1.3, "figure.dpi": 150, "savefig.dpi": 300, "savefig.bbox": "tight", "mathtext.fontset": "stix"})
CB = dict(blue="#1f4e79", orange="#c55a11", green="#2e7d32", grey="#6b6b6b", red="#a61c1c", teal="#1b7f8c", gold="#b8860b", light="#9fb7d1")
C.FIGS.mkdir(exist_ok=True)


def save(fig, name):
    fig.savefig(C.FIGS / f"{name}.png"); fig.savefig(C.FIGS / f"{name}.pdf"); plt.close(fig)


from matplotlib.ticker import MaxNLocator


def yint(ax):
    ax.xaxis.set_major_locator(MaxNLocator(integer=True, nbins=6))


def panel(ax, s):
    ax.text(-0.02, 1.04, s, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="right")


def box(ax, x, y, w, h, txt, fc="#eef3f8", ec=CB["blue"], fs=7.6, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.015", fc=fc, ec=ec, lw=0.8))
    ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=fs, fontweight="bold" if bold else "normal", wrap=True)


def arrow(ax, x1, y1, x2, y2):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=9, lw=0.9, color=CB["grey"]))


# ----------------------------------------------------------------- Fig 1
def fig_framework():
    fig, ax = plt.subplots(figsize=(7.0, 2.7)); ax.axis("off"); ax.set_xlim(-0.02, 1.02); ax.set_ylim(0, 1)
    w, h = 0.20, 0.34
    xs = [0.0, 0.267, 0.534, 0.80]
    top = ["1  Data layer\nobserved anchors (2022 peak,\n2025 substation loads) and\npublic / utility drivers",
           "2  Reconstructed baseline\n2005-2025, monthly, 6 districts\n(calibrated, not measured)",
           "3  NARX-type projection\nenergy, load factor, sector\nshares + guard-rails, 2026-2055",
           "4  Scenario envelope\nlow / reference / high and\nload-factor sensitivity"]
    bot = ["8  Technical verdict\nvoltages, losses, transformer\nloading, upgrade years",
           "7  ETAP load-flow studies\n7 stages, 2025-2055\n(48 to 579 buses)",
           "6  Modular hybrid design\nPV blocks, 5 MW turbines,\nBESS at 33 kV busbars",
           "5  Renewable target path\n35 % (2030) to 72 % (2055)\nof annual energy"]
    for x, t in zip(xs, top): box(ax, x, 0.58, w, h, t, fs=6.3)
    for i, (x, t) in enumerate(zip(xs, bot)): box(ax, x, 0.08, w, h, t, fs=6.3, fc="#f3efe6" if i == 0 else "#eef3f8", ec=CB["orange"] if i == 0 else CB["blue"])
    for x in xs[:3]: arrow(ax, x + w + 0.004, 0.75, x + 0.267 - 0.004, 0.75)
    for x in xs[:3]: arrow(ax, x + 0.267 - 0.004, 0.25, x + w + 0.004, 0.25)
    arrow(ax, xs[3] + w / 2, 0.58, xs[3] + w / 2, 0.42)
    save(fig, "fig1_framework")


# ----------------------------------------------------------------- Fig 2
def fig_baseline():
    b = pd.read_csv(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    p = b.groupby(["District", "Year"]).Peak_Load_MW.max().unstack(0)[C.DISTRICTS]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 2.8), gridspec_kw=dict(width_ratios=[1.35, 1]))
    cols = [CB["blue"], CB["teal"], CB["green"], CB["gold"], CB["orange"], CB["grey"]]
    a1.stackplot(p.index, p.T.values, labels=C.DISTRICTS, colors=cols, alpha=0.9, linewidth=0.3, edgecolor="white")
    a1.scatter([2022], [368.1], marker="D", s=26, fc="white", ec="black", zorder=5, label="Observed 2022 state peak (368.1 MW)")
    a1.set_xlabel("Year"); a1.set_ylabel("Sum of district annual peaks (MW)"); a1.set_xlim(2005, 2025); a1.set_xticks(range(2005, 2026, 5))
    a1.legend(ncol=2, loc="upper left", handlelength=1.2, columnspacing=1.0)
    panel(a1, "(a)")
    m = b[b.Year == 2025].groupby("Month").apply(lambda d: d.Total_Consumption_GWh.sum() * 1000 / (d.Peak_Load_MW.sum() * 24 * 30.4))
    st = b.groupby(["Year", "Month"])[["Peak_Load_MW", "Total_Consumption_GWh"]].sum().reset_index()
    s25 = st[st.Year == 2025]
    a2.bar(s25.Month, s25.Peak_Load_MW, color=CB["light"], ec=CB["blue"], lw=0.5)
    a2.set_xlabel("Month (2025)"); a2.set_ylabel("State coincident peak (MW)"); a2.set_xticks(range(1, 13))
    a2.set_ylim(300, s25.Peak_Load_MW.max() * 1.05)
    panel(a2, "(b)")
    fig.tight_layout(); save(fig, "fig2_baseline")


# ----------------------------------------------------------------- Fig 3
def fig_architecture():
    fig, ax = plt.subplots(figsize=(7.0, 3.0)); ax.axis("off"); ax.set_xlim(-0.02, 1.02); ax.set_ylim(0, 1)
    box(ax, 0.0, 0.17, 0.22, 0.70, "Inputs (19)\n\nE(t-1) ... E(t-12)\nCDD, HDD\nsin, cos of month\ntrend\npopulation\nelectrification rate", fs=6.8)
    labs = [("log E(t)", 0.70), ("logit LF(t)", 0.43), ("logit sector\nshares (3)", 0.16)]
    names = ["E-network", "LF-network", "SH-network"]
    for (lab, y), nm in zip(labs, names):
        box(ax, 0.32, y, 0.20, 0.19, "Hidden layer\n10-60 tanh units", fs=6.6, fc="#f3efe6", ec=CB["orange"])
        box(ax, 0.60, y, 0.17, 0.19, nm + "\n" + lab, fs=6.6)
        arrow(ax, 0.22, 0.52, 0.32, y + 0.095)
        arrow(ax, 0.52, y + 0.095, 0.60, y + 0.095)
        arrow(ax, 0.77, y + 0.095, 0.84, 0.52)
    box(ax, 0.84, 0.17, 0.16, 0.70, "Peak = E x 1000\n/ (LF x hours)\n\nsector energy\n= E x shares\n\nguard-rails:\n3-month median,\nYoY cap, LF band", fs=6.4, fc="#eef3f8")
    ax.annotate("", xy=(0.11, 0.17), xytext=(0.92, 0.09), arrowprops=dict(arrowstyle="-|>", lw=0.8, color=CB["grey"], ls="--"))
    ax.text(0.52, 0.045, "recursive feedback: predicted E re-enters the 12 lags", fontsize=6.6, ha="center", color=CB["grey"])
    save(fig, "fig3_architecture")


# ----------------------------------------------------------------- Fig 4
def fig_heldout():
    tp = pd.read_csv(C.DATA_OUT / "heldout_test_predictions.csv")
    g = tp.groupby(["Year", "Month"])[["obs_peak", "narx_peak", "naive_peak"]].sum().reset_index()
    t = g.Year + (g.Month - 1) / 12
    ev = pd.read_csv(C.DATA_OUT / "heldout_test_metrics_2022_2025.csv")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 2.7), gridspec_kw=dict(width_ratios=[1.25, 1]))
    a1.plot(t, g.obs_peak, color="black", lw=1.6, label="Reconstructed baseline")
    a1.plot(t, g.narx_peak, color=CB["orange"], ls="--", label="NARX (48-month recursive)")
    a1.plot(t, g.naive_peak, color=CB["blue"], ls=":", label="Seasonal-growth benchmark")
    a1.set_xlabel("Year"); a1.set_ylabel("State peak, sum of districts (MW)"); a1.legend(loc="upper left"); a1.set_xticks([2022, 2023, 2024, 2025, 2026]); a1.set_ylim(a1.get_ylim()[0], a1.get_ylim()[1] * 1.18)
    panel(a1, "(a)")
    x = np.arange(len(ev)); w = 0.38
    a2.bar(x - w / 2, ev.NARX_rec48_Peak_MAPE, w, color=CB["orange"], label="NARX")
    a2.bar(x + w / 2, ev.Naive_rec48_Peak_MAPE, w, color=CB["blue"], label="Benchmark")
    a2.set_xticks(x); a2.set_xticklabels(ev.District, rotation=35, ha="right"); a2.set_ylabel("Peak MAPE 2022-2025 (%)"); a2.legend()
    panel(a2, "(b)")
    fig.tight_layout(); save(fig, "fig4_heldout")


# ----------------------------------------------------------------- Fig 5
def fig_projection():
    sc = pd.read_csv(C.DATA_OUT / "demand_scenarios_2026_2055.csv", index_col=0)
    b = pd.read_csv(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    bp = b.groupby(["District", "Year"]).Peak_Load_MW.max().groupby("Year").sum()
    ml = pd.read_csv(C.DATA_ML / "rns_projection_all_districts_2026_2055.csv")
    dist = ml.groupby(["District", "Year"]).Peak_Load_MW.max().unstack(0)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 3.0), gridspec_kw=dict(width_ratios=[1.25, 1]))
    a1.plot(bp.index, bp.values, color="black", label="Reconstructed baseline")
    a1.fill_between(sc.index, sc.Low_peak_MW, sc.High_peak_MW, color=CB["light"], alpha=0.45, lw=0, label="Scenario envelope")
    a1.plot(sc.index, sc.Reference_peak_MW, color=CB["orange"], lw=1.6, label="Reference (NARX, MATLAB)")
    a1.plot(sc.index, sc.Low_peak_MW, color=CB["blue"], ls="--", label="Low (NARX, Python)")
    a1.plot(sc.index, sc.High_peak_MW, color=CB["red"], ls="--", label="High (ref. +1 pp/yr)")
    a1.plot(sc.index, sc.ConstGrowth_peak_MW, color=CB["grey"], ls=":", label="Constant 3.0 % growth")
    a1.axvline(2025.5, color="0.7", lw=0.6); yint(a1); a1.set_xlabel("Year"); a1.set_ylabel("Peak demand (MW)"); a1.legend(loc="upper left", fontsize=7)
    panel(a1, "(a)")
    cols = [CB["blue"], CB["teal"], CB["green"], CB["gold"], CB["orange"], CB["grey"]]
    for c, d in zip(cols, C.DISTRICTS):
        a2.plot(dist.index, dist[d], color=c, label=d)
    yint(a2); a2.set_xlabel("Year"); a2.set_ylabel("District annual peak (MW), reference"); a2.legend(ncol=2, fontsize=7, loc="upper left")
    panel(a2, "(b)")
    fig.tight_layout(); save(fig, "fig5_projection")


# ----------------------------------------------------------------- Fig 6
def fig_buildout():
    inst = pd.read_csv(C.DATA_OUT / "installations_by_year_MW.csv", index_col=0).cumsum()
    plan = pd.read_excel(C.DATA_IN / "RNS_Scenarios_Package.xlsx", sheet_name="Renewable_Plan")
    d = pd.read_excel(C.DATA_IN / "RNS_Scenarios_Package.xlsx", sheet_name="ETAP_Installations_By_Year")
    mwh = d[d.Tech == "BESS"].groupby("Year").Energy_MWh.sum().cumsum()
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.0, 2.8))
    x = np.arange(len(inst)); w = 0.26
    a1.bar(x - w, inst.PV, w, color=CB["gold"], label="PV (new)")
    a1.bar(x, inst.Wind, w, color=CB["teal"], label="Wind")
    a1.bar(x + w, inst.BESS, w, color=CB["blue"], label="BESS power")
    a1.set_xticks(x); a1.set_xticklabels(inst.index); a1.set_ylabel("Cumulative new capacity (MW)"); a1.legend(loc="upper left")
    panel(a1, "(a)")
    a2.plot(plan.Year, 100 * plan.Target, "o-", color=CB["orange"], label="Renewable share target (%)")
    a2.set_ylabel("Share of annual energy (%)", color=CB["orange"]); a2.set_ylim(0, 80); a2.set_xlabel("Year")
    ax2 = a2.twinx(); ax2.spines["right"].set_visible(True)
    ax2.bar(mwh.index, mwh.values, width=2.6, color=CB["light"], ec=CB["blue"], lw=0.5, label="BESS energy (MWh)")
    ax2.set_ylabel("Cumulative BESS energy (MWh)"); ax2.set_zorder(0); a2.set_zorder(2); a2.patch.set_visible(False)
    panel(a2, "(b)")
    fig.tight_layout(); save(fig, "fig6_buildout")


# ----------------------------------------------------------------- Fig 7
def fig_etap():
    k = pd.read_csv(C.DATA_OUT / "etap_kpis_by_year.csv")
    fig, axs = plt.subplots(1, 3, figsize=(7.0, 2.55))
    a = axs[0]
    a.bar(k.Year, k.Load_MW, width=3.6, color=CB["light"], ec=CB["blue"], lw=0.5)
    a.set_ylabel("Served load (MW)"); a.set_xlabel("Stage year"); a2 = a.twinx(); a2.spines["right"].set_visible(True)
    a2.plot(k.Year, k.Loss_pct_of_load, "o-", color=CB["orange"], ms=3.5); a2.set_ylabel("Losses (% of load)", color=CB["orange"]); a2.set_ylim(0, 6)
    panel(a, "(a)")
    a = axs[1]
    a.axhspan(95, 105, color="0.92", lw=0); a.plot(k.Year, k.Vmin_pct_33kV_and_above, "o-", color=CB["blue"], ms=3.5, label="min")
    a.plot(k.Year, k.Vmax_pct_33kV_and_above, "s-", color=CB["red"], ms=3.5, label="max")
    a.axhline(95, color="0.5", lw=0.6, ls="--"); a.axhline(105, color="0.5", lw=0.6, ls="--")
    a.set_ylim(93, 107); a.set_ylabel("Bus voltage, >=33 kV (%)"); a.set_xlabel("Stage year"); a.legend(loc="lower right", ncol=2)
    panel(a, "(b)")
    a = axs[2]
    a.axhline(100, color=CB["red"], lw=0.8, ls="--"); a.plot(k.Year, k.Max_transformer_loading_pct, "o-", color=CB["teal"], ms=3.5)
    a.set_ylim(70, 110); a.set_ylabel("Max transformer loading (%)"); a.set_xlabel("Stage year")
    panel(a, "(c)")
    fig.tight_layout(); save(fig, "fig7_etap")


# ----------------------------------------------------------------- Fig 9
def fig_sensitivity():
    s = pd.read_csv(C.DATA_OUT / "renewable_requirement_sensitivity_2055.csv")
    fig, ax = plt.subplots(figsize=(7.0, 2.7))
    scen = ["Low", "Reference", "High"]; lfs = [0.35, 0.40, 0.45]; w = 0.26
    cols = [CB["light"], CB["blue"], CB["orange"]]
    for j, lf in enumerate(lfs):
        v = [s[(s.Scenario == sc) & (np.isclose(s.LoadFactor, lf))].Total_required_MW.iloc[0] for sc in scen]
        ax.bar(np.arange(3) + (j - 1) * w, v, w, color=cols[j], label=f"LF = {lf:.2f}", ec="white", lw=0.4)
        for i, vv in enumerate(v): ax.text(i + (j - 1) * w, vv + 12, f"{vv:.0f}", ha="center", fontsize=6.8)
    ax.axhline(902.8, color=CB["red"], ls="--", lw=0.9); ax.text(-0.42, 925, "reference plan: 903 MW", color=CB["red"], fontsize=7, ha="left")
    ax.set_xticks(range(3)); ax.set_xticklabels([f"{x} demand" for x in scen]); ax.set_ylabel("Renewable capacity required in 2055 (MW)")
    ax.set_ylim(0, 1500); ax.legend(ncol=3, loc="upper left")
    fig.tight_layout(); save(fig, "fig9_sensitivity")


# ----------------------------------------------------------------- Fig 7b / 7c (adequacy)
def fig_monthly_balance():
    mb = pd.read_csv(C.DATA_OUT / "monthly_energy_balance_2055.csv")
    fig, ax = plt.subplots(figsize=(7.0, 2.8))
    x = mb.Month.values
    ax.bar(x, mb.PV_GWh, color=CB["gold"], label="PV", width=0.7)
    ax.bar(x, mb.Wind_GWh, bottom=mb.PV_GWh, color=CB["teal"], label="Wind", width=0.7)
    ax.plot(x, mb.Demand_GWh, "o-", color="black", ms=3.5, label="Demand")
    ax.set_xticks(x); ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    ax.set_ylabel("Energy (GWh/month)"); ax.set_ylim(0, 380)
    a2 = ax.twinx(); a2.spines["right"].set_visible(True)
    a2.plot(x, mb.Share_pct, "s--", color=CB["orange"], ms=3.2, lw=1.0, label="Renewable share (right)")
    a2.set_ylim(0, 110); a2.set_ylabel("Share of monthly demand (%)", color=CB["orange"])
    h1, l1 = ax.get_legend_handles_labels(); h2, l2 = a2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.16))
    fig.tight_layout(); save(fig, "fig7_monthly_balance")


def fig_peakday():
    j = json.load(open(C.DATA_OUT / "peak_day_typical.json"))
    fig, axs = plt.subplots(1, 2, figsize=(7.0, 3.0), sharey=True)
    h = np.arange(24)
    for ax, key, tt, lab in zip(axs, ["Workbook profile", "Baseline-consistent profile"], ["Workbook sector profiles", "Baseline-consistent profile"], ["(a)", "(b)"]):
        r = {k: np.array(v) for k, v in j[key].items() if isinstance(v, list)}
        ax.stackplot(h, r["pv"], r["w"], r["dis"], r["G"] , colors=[CB["gold"], CB["teal"], CB["blue"], "#d9d9d9"],
                     labels=["PV", "Wind", "BESS discharge", "National grid (incl. BESS charging)"], lw=0)
        ax.plot(h, r["D"], color="black", lw=1.4, label="Demand")
        ax.plot(h, r["G0"], color=CB["red"], lw=1.0, ls="--", label="Grid import without BESS")
        ax.set_xlim(0, 23); ax.set_xticks(range(0, 24, 4)); ax.set_xlabel("Hour of day"); ax.set_title(tt, fontsize=8.5)
        panel(ax, lab)
    axs[0].set_ylabel("Power (MW)")
    hh, ll = axs[1].get_legend_handles_labels()
    fig.legend(hh, ll, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.12), fontsize=7)
    fig.tight_layout(); save(fig, "fig8_peakday")


if __name__ == "__main__":
    fig_framework(); fig_baseline(); fig_architecture(); fig_heldout(); fig_projection(); fig_buildout(); fig_etap()
    fig_sensitivity(); fig_monthly_balance(); fig_peakday()
