"""Step 5b - Indicative adequacy studies (2055 reference build-out) and capital-cost envelope.

(1) Monthly renewable energy balance: PV and wind monthly yields follow the monthly solar and wind
    climatology of the baseline file, scaled to the annual capacity factors implied by the renewable plan.
(2) Peak-day adequacy: 24-h linear programme that minimises the peak import from the national grid on the
    peak day of the peak month, with the battery as the only controllable resource (no export; curtailment allowed).
(3) Capital-cost envelope with explicit unit-cost assumptions (rns_config.CAPEX).
These are planning-level illustrations built on assumed profiles; they complement, and do not replace,
the ETAP peak-noon snapshots.
"""
import json, calendar
import numpy as np, pandas as pd, openpyxl
from scipy.optimize import linprog
import rns_config as C

MON = [calendar.monthrange(2055, m)[1] for m in range(1, 13)]


def inputs():
    ml = pd.read_csv(C.DATA_ML / "rns_projection_all_districts_2026_2055.csv")
    y = ml[ml.Year == 2055]
    st = y.groupby("Month")[["Total_Consumption_GWh", "Peak_Load_MW", "Residential_GWh", "Commercial_GWh", "Industrial_GWh", "Agricultural_GWh"]].sum()
    b = pd.read_csv(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    clim = b[(b.District == "Atbara") & (b.Year == 2025)].sort_values("Month")
    prof = pd.read_excel(C.DATA_IN / "RNS_Scenarios_Package_v1_with_profiles.xlsx", sheet_name="Profiles_24h")
    yl = pd.read_csv(C.DATA_OUT / "implied_yields.csv").iloc[0]
    plan = pd.read_excel(C.DATA_IN / "RNS_Scenarios_Package.xlsx", sheet_name="Renewable_Plan").iloc[-1]
    inst = pd.read_csv(C.DATA_OUT / "installations_by_year_MW.csv", index_col=0).cumsum().loc[2055]
    d = pd.read_excel(C.DATA_IN / "RNS_Scenarios_Package.xlsx", sheet_name="ETAP_Installations_By_Year")
    mwh = float(d[d.Tech == "BESS"].Energy_MWh.sum())
    return st, clim, prof, yl, plan, inst, mwh


def monthly_balance(st, clim, yl, plan):
    pv_cap, w_cap = float(plan.Cum_PV_MW), float(plan.Cum_Wind_MW)
    days = np.array(MON)
    sol = clim.PV_Potential_kWh_m2_day.values
    cf_pv_m = yl.CF_pv * sol / np.sum(sol * days) * np.sum(days)
    w3 = clim.Wind_Speed_100m_m_s.values ** 3
    cf_w_m = np.minimum(yl.CF_wind * w3 / np.sum(w3 * days) * np.sum(days), 0.70)
    pv = pv_cap * cf_pv_m * days * 24 / 1000
    wd = w_cap * cf_w_m * days * 24 / 1000
    E = st.Total_Consumption_GWh.values
    used = np.minimum(pv + wd, E)
    df = pd.DataFrame(dict(Month=range(1, 13), Demand_GWh=E, PV_GWh=pv, Wind_GWh=wd, Renewable_GWh=pv + wd,
                           Share_pct=100 * used / E, CF_pv=cf_pv_m, CF_wind=cf_w_m))
    return df


def peak_day(st, prof, pvmult, windmult, month, cf_pv_m, cf_w_m, plan, inst, mwh, daylf=None):
    pv_cap, w_cap = float(plan.Cum_PV_MW), float(plan.Cum_Wind_MW)
    sh = st.loc[month, ["Residential_GWh", "Commercial_GWh", "Industrial_GWh", "Agricultural_GWh"]].values
    sh = sh / sh.sum()
    shape = sh[0] * prof.Residential + sh[1] * prof.Commercial + sh[2] * prof.Industrial + sh[3] * prof.Agricultural
    shape = (shape / shape.max()).values
    if daylf is not None:                      # sharpen the shape so that mean/max equals the target day load factor
        from scipy.optimize import brentq
        k = brentq(lambda q: np.mean(shape ** q) - daylf, 1.0, 40.0)
        shape = shape ** k
    D = st.loc[month, "Peak_Load_MW"] * shape
    h = np.arange(24)
    bell = np.clip(np.sin(np.pi * (h + 0.5 - 6) / 12), 0, None) ** 1.2
    pv = pvmult * pv_cap * cf_pv_m * 24 * bell / bell.sum()
    pv = np.minimum(pv, pv_cap)
    w = np.full(24, min(windmult * cf_w_m, 1.0) * w_cap)
    P, Ecap = float(inst.BESS), mwh
    eta = np.sqrt(C.BESS_RTE)
    # variables: ch[24], dis[24], soc[25], cur[24], G
    n = 24; iC, iD, iS, iU, iG = 0, 24, 48, 73, 97
    nv = 98
    c = np.zeros(nv); c[iG] = 1
    Aub, bub, Aeq, beq = [], [], [], []
    for t in range(n):
        # G_t >= D - pv - w + cur - dis + ch   ->  -G + (-dis) + ch + cur <= -(D-pv-w)... written as: D - pv - w + cur - dis + ch - G <= 0
        r = np.zeros(nv); r[iU + t] = 1; r[iD + t] = -1; r[iC + t] = 1; r[iG] = -1; Aub.append(r); bub.append(-(D[t] - pv[t] - w[t]))
        # G_t >= 0 handled by bounds; net import must be >=0:  D - pv - w + cur - dis + ch >= 0
        r = np.zeros(nv); r[iU + t] = -1; r[iD + t] = 1; r[iC + t] = -1; Aub.append(r); bub.append(D[t] - pv[t] - w[t])
        r = np.zeros(nv); r[iS + t + 1] = 1; r[iS + t] = -1; r[iC + t] = -eta; r[iD + t] = 1 / eta; Aeq.append(r); beq.append(0)
    r = np.zeros(nv); r[iS] = 1; r[iS + 24] = -1; Aeq.append(r); beq.append(0)
    bnds = [(0, P)] * 24 + [(0, P)] * 24 + [(C.BESS_SOC_MIN * Ecap, C.BESS_SOC_MAX * Ecap)] * 25 + [(0, None)] * 24 + [(0, None)]
    res = linprog(c, A_ub=np.array(Aub), b_ub=bub, A_eq=np.array(Aeq), b_eq=beq, bounds=bnds, method="highs")
    x = res.x
    ch, dis, cur = x[iC:iC + 24], x[iD:iD + 24], x[iU:iU + 24]
    G = D - pv - w + cur - dis + ch
    G0 = np.maximum(D - pv - w, 0)
    return dict(D=D, pv=pv, w=w, ch=ch, dis=dis, cur=cur, G=G, G0=G0, gpk=float(G.max()), gpk0=float(G0.max()),
                peak_hour=int(np.argmax(D)), ren_share=float(100 * (pv.sum() + w.sum() - cur.sum()) / D.sum()),
                throughput_MWh=float(dis.sum()), daylf=float(D.mean() / D.max()), demand_peak=float(D.max()))


def capex(inst, mwh):
    out = []
    for k, nm in enumerate(["Low", "Central", "High"]):
        pv = inst.PV * 1000 * C.CAPEX["pv"][k] / 1e6
        wd = inst.Wind * 1000 * C.CAPEX["wind"][k] / 1e6
        be = mwh * 1000 * C.CAPEX["bess_kwh"][k] / 1e6
        plant = pv + wd + be
        tot = plant * (1 + C.NETWORK_ADDER)
        crf = C.DISCOUNT * (1 + C.DISCOUNT) ** C.LIFE_Y / ((1 + C.DISCOUNT) ** C.LIFE_Y - 1)
        out.append(dict(Case=nm, PV_MUSD=pv, Wind_MUSD=wd, BESS_MUSD=be, Network_MUSD=plant * C.NETWORK_ADDER, Total_MUSD=tot,
                        Annualised_MUSD=tot * crf, CRF=crf))
    return pd.DataFrame(out)


def main():
    st, clim, prof, yl, plan, inst, mwh = inputs()
    mb = monthly_balance(st, clim, yl, plan)
    mb.to_csv(C.DATA_OUT / "monthly_energy_balance_2055.csv", index=False)
    month = int(st.Peak_Load_MW.idxmax())
    cases = {"Low-resource day": (0.85, 0.5), "Typical day": (1.0, 1.0), "Windy day": (1.0, 1.5)}
    shapes = {"Workbook profile": None, "Baseline-consistent profile": 1.15 * C.LOAD_FACTOR}
    rows, store = [], {}
    for sn, dl in shapes.items():
      for nm, (pm, wm) in cases.items():
        r = peak_day(st, prof, pm, wm, month, mb.CF_pv[month - 1], mb.CF_wind[month - 1], plan, inst, mwh, daylf=dl)
        store[(sn, nm)] = r
        rows.append(dict(Shape=sn, Day_LF=r["daylf"], Case=nm, PV_mult=pm, Wind_mult=wm, Demand_peak_MW=r["demand_peak"], Import_peak_no_BESS_MW=r["gpk0"],
                         Import_peak_with_BESS_MW=r["gpk"], Reduction_MW=r["gpk0"] - r["gpk"], Reduction_pct=100 * (r["gpk0"] - r["gpk"]) / r["gpk0"],
                         Renewable_share_day_pct=r["ren_share"], BESS_throughput_MWh=r["throughput_MWh"], Curtailed_MWh=float(r["cur"].sum())))
    pd.DataFrame(rows).to_csv(C.DATA_OUT / "peak_day_adequacy_2055.csv", index=False)
    pd.DataFrame({f"{k[0]} | {k[1]}": pd.Series({**{f"{q}_{h}": v[q][h] for q in ["D", "pv", "w", "ch", "dis", "G", "G0"] for h in range(24)}}) for k, v in store.items()}).to_csv(C.DATA_OUT / "peak_day_hourly_2055.csv")
    cx = capex(inst, mwh); cx.to_csv(C.DATA_OUT / "capex_envelope_2055.csv", index=False)
    json.dump(dict(month=month, **{sn: {k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in store[(sn, "Typical day")].items()} for sn in shapes}), open(C.DATA_OUT / "peak_day_typical.json", "w"))
    print(mb.round(2).to_string(index=False)); print("annual share %.1f%%" % (100 * np.minimum(mb.Renewable_GWh, mb.Demand_GWh).sum() / mb.Demand_GWh.sum()))
    print(pd.DataFrame(rows).round(1).to_string(index=False)); print(cx.round(1).to_string(index=False)); print("peak month", month)


if __name__ == "__main__":
    main()
