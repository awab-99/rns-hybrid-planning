"""Step 4 - Demand scenarios and load-factor sensitivity of the renewable build-out.

Scenario definition (transparent, stylised):
  Reference : MATLAB NARX projection used to drive the ETAP studies
  Low       : independent Python re-implementation of the same model (saturating growth);
              it measures model-form uncertainty of the 30-year extrapolation
  High      : Reference growth rate + 1 percentage point per year from 2026
Energy needed from renewables = target share (Renewable_Plan) x annual energy.
Energy is derived from the peak through the load factor, so  E ~ LF : the sensitivity to
LF rescales the renewable energy requirement while leaving the peak (and hence the
load-flow studies) unchanged.
"""
import numpy as np, pandas as pd, openpyxl
import rns_config as C


def state_series(path):
    d = pd.read_csv(path)
    s = d.groupby(["Year", "Month"])[["Peak_Load_MW", "Total_Consumption_GWh"]].sum().reset_index()
    a = s.groupby("Year").agg(peak_coincident_MW=("Peak_Load_MW", "max"), energy_GWh=("Total_Consumption_GWh", "sum"))
    a["peak_noncoincident_MW"] = d.groupby(["District", "Year"]).Peak_Load_MW.max().groupby("Year").sum()
    return a


def load_plan():
    wb = openpyxl.load_workbook(C.DATA_IN / "RNS_Scenarios_Package.xlsx", data_only=True)
    r = list(wb["Renewable_Plan"].iter_rows(values_only=True))
    return pd.DataFrame(r[1:], columns=r[0])


def main():
    C.DATA_OUT.mkdir(parents=True, exist_ok=True)
    ref = state_series(C.DATA_ML / "rns_projection_state_aggregate_2026_2055.csv")
    ref_all = pd.read_csv(C.DATA_ML / "rns_projection_all_districts_2026_2055.csv")
    ref_nc = state_series(C.DATA_ML / "rns_projection_all_districts_2026_2055.csv")
    low = state_series(C.DATA_OUT / "projection_all_districts_2026_2055_python.csv")
    base = pd.read_csv(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    bs = state_series(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    p25 = bs.loc[2025, "peak_coincident_MW"]
    g_ref = (ref_nc.loc[2055, "peak_noncoincident_MW"] / p25) ** (1 / 30) - 1
    yrs = np.arange(2026, 2056)
    sc = pd.DataFrame(index=yrs)
    sc["Reference_peak_MW"] = ref_nc.loc[yrs, "peak_noncoincident_MW"].values
    sc["Reference_energy_GWh"] = ref.loc[yrs, "energy_GWh"].values
    sc["Low_peak_MW"] = low.loc[yrs, "peak_noncoincident_MW"].values
    sc["Low_energy_GWh"] = low.loc[yrs, "energy_GWh"].values
    f = ((1 + g_ref + 0.01) / (1 + g_ref)) ** (yrs - 2025)
    sc["High_peak_MW"] = sc.Reference_peak_MW * f
    sc["High_energy_GWh"] = sc.Reference_energy_GWh * f
    g_const = (bs.loc[2025, "peak_coincident_MW"] / bs.loc[2005, "peak_coincident_MW"]) ** (1 / 20) - 1
    sc["ConstGrowth_peak_MW"] = p25 * (1 + g_const) ** (yrs - 2025)
    sc.index.name = "Year"
    sc.to_csv(C.DATA_OUT / "demand_scenarios_2026_2055.csv")
    # implied annual renewable yields from the plan (least squares on cumulative MW)
    plan = load_plan()
    A = plan[["Cum_PV_MW", "Cum_Wind_MW"]].values
    yld, *_ = np.linalg.lstsq(A, plan.Req_Ren_GWh.values, rcond=None)
    resid = plan.Req_Ren_GWh.values - A @ yld
    cf = yld / 8.76
    pv55, w55 = plan.iloc[-1][["Cum_PV_MW", "Cum_Wind_MW"]]
    rows = []
    for name in ["Low", "Reference", "High"]:
        for lf in [0.35, 0.40, 0.45]:
            e = sc.loc[2055, f"{name}_energy_GWh"] * lf / C.LOAD_FACTOR
            ren = 0.72 * e
            k = ren / plan.iloc[-1].Req_Ren_GWh
            rows.append(dict(Scenario=name, LoadFactor=lf, Peak_2055_MW=sc.loc[2055, f"{name}_peak_MW"],
                             Energy_2055_GWh=e, Renewable_energy_GWh=ren,
                             PV_required_MW=pv55 * k, Wind_required_MW=w55 * k,
                             Total_required_MW=(pv55 + w55) * k,
                             Margin_vs_ref_plan_pct=100 * (1 / k - 1)))
    sens = pd.DataFrame(rows)
    sens.to_csv(C.DATA_OUT / "renewable_requirement_sensitivity_2055.csv", index=False)
    pd.DataFrame(dict(CF_pv=[cf[0]], CF_wind=[cf[1]], max_abs_resid_GWh=[np.abs(resid).max()],
                      g_ref_pct=[100 * g_ref], g_const_pct=[100 * g_const])).to_csv(C.DATA_OUT / "implied_yields.csv", index=False)
    print(sc.loc[[2030, 2040, 2055]].round(1).to_string())
    print(sens.round(1).to_string(index=False))
    print("implied CF PV/Wind:", cf.round(3), "resid", np.abs(resid).max().round(2), "g_ref %.2f%% g_const %.2f%%" % (100 * g_ref, 100 * g_const))


if __name__ == "__main__":
    main()
