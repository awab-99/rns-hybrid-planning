"""Step 6 - Collect every number used in the manuscript tables into one JSON file."""
import json, numpy as np, pandas as pd, openpyxl
import rns_config as C
from etap_summary import installations

o = {}
b = pd.read_csv(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
st = b.groupby(["Year", "Month"])[["Peak_Load_MW", "Total_Consumption_GWh"]].sum().reset_index()
o["baseline_state"] = {int(y): dict(peak=float(g.Peak_Load_MW.max()), gwh=float(g.Total_Consumption_GWh.sum())) for y, g in st.groupby("Year")}
rows = []
for i, d in enumerate(C.DISTRICTS):
    bd = b[b.District == d]
    rows.append(dict(district=d, share2022=float(100 * C.SHARE_2022[i]), g=float(100 * C.G_PEAK[i]),
                     peak2022=float(bd[bd.Year == 2022].Peak_Load_MW.max()), peak2025=float(bd[bd.Year == 2025].Peak_Load_MW.max()),
                     pop2005=float(C.POP_2005[i] / 1e3), gpop=float(100 * C.G_POP[i]), pop2025=float(bd[bd.Year == 2025].Population_Total.iloc[0] / 1e3),
                     e2005=float(C.ELEC_2005[i]), e2023=float(C.ELEC_2023[i]), e2025=float(C.ELEC_2025[i])))
o["baseline_districts"] = rows
o["heldout"] = pd.read_csv(C.DATA_OUT / "heldout_test_metrics_2022_2025.csv").round(4).to_dict("records")
o["matlab_val"] = pd.read_csv(C.DATA_ML / "validation_rmse_as_reported_by_matlab.csv").round(5).to_dict("records")
o["selected"] = pd.read_csv(C.DATA_OUT / "selected_hyperparameters.csv").round(5).to_dict("records")
ml = pd.read_csv(C.DATA_ML / "rns_projection_all_districts_2026_2055.csv")
dist = ml.groupby(["District", "Year"]).Peak_Load_MW.max().unstack(0)
o["ref_district"] = {int(y): {d: float(dist.loc[y, d]) for d in C.DISTRICTS} for y in [2026, 2030, 2035, 2040, 2045, 2050, 2055]}
s = ml.groupby(["Year", "Month"])[["Peak_Load_MW", "Total_Consumption_GWh"]].sum().reset_index()
o["ref_state"] = {int(y): dict(coinc=float(g.Peak_Load_MW.max()), gwh=float(g.Total_Consumption_GWh.sum()),
                               noncoinc=float(dist.loc[y].sum())) for y, g in s.groupby("Year")}
o["scen"] = pd.read_csv(C.DATA_OUT / "demand_scenarios_2026_2055.csv", index_col=0).round(2).loc[[2030, 2035, 2040, 2045, 2050, 2055]].reset_index().to_dict("records")
o["yields"] = pd.read_csv(C.DATA_OUT / "implied_yields.csv").iloc[0].to_dict()
o["sens"] = pd.read_csv(C.DATA_OUT / "renewable_requirement_sensitivity_2055.csv").round(2).to_dict("records")
o["etap"] = pd.read_csv(C.DATA_OUT / "etap_kpis_by_year.csv").round(3).to_dict("records")
wb = openpyxl.load_workbook(C.DATA_IN / "RNS_Scenarios_Package.xlsx", data_only=True)
r = list(wb["Renewable_Plan"].iter_rows(values_only=True)); o["plan"] = pd.DataFrame(r[1:], columns=r[0]).to_dict("records")
r = list(wb["Transformer_Upgrade_Check"].iter_rows(values_only=True)); o["xfmr"] = [dict(id=x[0], cap=x[1], thr=x[2], year=x[3]) for x in r[1:]]
d = installations()
cum = d.groupby(["Year", "Tech"]).Add_MW.sum().unstack().fillna(0).cumsum()
o["cum_inst"] = {int(y): {k: float(v) for k, v in cum.loc[y].items()} for y in cum.index}
bess = d[d.Tech == "BESS"].groupby("Year")[["Add_MW", "Energy_MWh"]].sum()
bess["dur"] = bess.Energy_MWh / bess.Add_MW
o["bess_steps"] = {int(y): dict(mw=float(r.Add_MW), mwh=float(r.Energy_MWh), dur=float(r.dur)) for y, r in bess.iterrows()}
o["bess_cum_mwh"] = {int(y): float(v) for y, v in bess.Energy_MWh.cumsum().items()}
sub = d.groupby(["Substation", "Tech"]).Add_MW.sum().unstack().fillna(0)
sub["BESS_MWh"] = d[d.Tech == "BESS"].groupby("Substation").Energy_MWh.sum()
o["by_sub"] = {k: {kk: float(vv) for kk, vv in v.items()} for k, v in sub.fillna(0).iterrows()}
pv_blocks = d[d.Tech == "PV"].PV_Blocks_4MW.sum(); wtg = d[d.Tech == "Wind"].WTG_4MW.sum(); pcs = d[d.Tech == "BESS"].PCS_5MW.sum()
o["units"] = dict(pv_blocks=float(pv_blocks), wtg=float(wtg), pcs=float(pcs))
o["monthly"] = pd.read_csv(C.DATA_OUT / "monthly_energy_balance_2055.csv").round(3).to_dict("records")
o["peakday"] = pd.read_csv(C.DATA_OUT / "peak_day_adequacy_2055.csv").round(2).to_dict("records")
o["capex"] = pd.read_csv(C.DATA_OUT / "capex_envelope_2055.csv").round(2).to_dict("records")
_sc = pd.read_csv(C.DATA_OUT / "short_circuit_by_bus.csv").round(3).astype(object)
o["sc"] = _sc.where(_sc.notna(), None).to_dict("records")
o["brk"] = pd.read_csv(C.DATA_OUT / "breaker_duty_by_stage.csv").round(3).to_dict("records")
o["scmeta"] = pd.read_csv(C.DATA_OUT / "short_circuit_meta.csv", index_col=0).iloc[:, 0].to_dict()
o["supply"] = pd.read_csv(C.DATA_OUT / "supply_loss_cases_2055.csv").round(3).to_dict("records")
o["classes"] = pd.read_csv(C.DATA_OUT / "dataset_class_counts.csv", index_col=0).iloc[:, 0].to_dict()
json.dump(o, open(C.ROOT / "paper" / "numbers.json", "w"), indent=1, default=float)
print(json.dumps({k: o[k] for k in ["yields", "units", "by_sub", "bess_steps"]}, indent=1, default=float)[:1800])
print(o["baseline_state"][2022], o["baseline_state"][2025], o["ref_state"][2055])
print(pd.DataFrame(o["heldout"])[["District","NARX_rec48_E_MAPE","NARX_rec48_Peak_MAPE","NARX_rec48_Peak_RMSE_MW","NARX_rec48_Peak_maxAPE","Naive_rec48_Peak_MAPE"]])
print(pd.DataFrame(o["matlab_val"]).to_string())
