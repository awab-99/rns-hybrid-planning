"""Step 3 - Summarise the ETAP load-flow reports (LF_2025 ... LF_2055, study case PeakNoon)."""
import pandas as pd, numpy as np, openpyxl
import rns_config as C

YEARS = [2025, 2030, 2035, 2040, 2045, 2050, 2055]


KV_SET = (0.69, 11.5, 33.0, 220.0, 500.0)


def _text_rows(path):
    d = pd.read_excel(path, engine="xlrd", header=None)
    out = []
    for i in range(len(d)):
        t = " ".join(str(v).strip() for v in d.iloc[i] if pd.notna(v) and str(v).strip() != "")
        if t:
            out.append(t)
    return out


def summarise_text(path, year):
    """Same KPIs from an ETAP 'report manager' export (single sheet of text rows) such as the corrected 2025 report."""
    import re
    R = _text_rows(path)
    num = lambda t: [float(x) for x in re.findall(r"-?\d+\.?\d*(?:e[-+]?\d+)?", t)]
    i = [k for k, t in enumerate(R) if t.startswith("Total Demand")][0]
    swing = num(R[i - 3])[0]; nonswing = num(R[i - 1])[0]; demand = num(R[i + 1])[0]
    loss = num(R[[k for k, t in enumerate(R) if t.startswith("Apparent Losses")][0] + 1])[0]
    nb = [t for t in R[:20] if t.startswith("Number of Buses")][0].split()
    buses = int(nb[-1])
    volt = {}
    for t in R:
        p = t.split()
        if len(p) >= 8:
            try:
                kv = float(p[1]); mag = float(p[2]); ang = float(p[3])
            except ValueError:
                continue
            if any(abs(kv - k) < 1e-6 for k in KV_SET) and 60 < mag < 130 and abs(ang) < 180:
                volt[p[0]] = (kv, mag)
    hv = [m for k, m in volt.values() if k >= 33]
    outside = sum(1 for k, m in volt.values() if m < 95 or m > 105)
    # transformer loadings: plant units "ID Transformer rating MVA % MVA %" and 3-winding units "ID 3W XFMR p|s|t rating MVA %"
    plant, grid = [], []
    cur = None
    for t in R[[k for k, t in enumerate(R) if t.startswith("Branch Loading Summary Report")][0]:]:
        m = re.match(r"^(\S+) Transformer ([\d.]+) ([\d.eE+-]+) ([\d.eE+-]+) ([\d.eE+-]+) ([\d.eE+-]+)$", t)
        if m:
            plant.append((m.group(1), float(m.group(4)))); continue
        m = re.match(r"^(\S+ TR\d+) 3W XFMR ([pst]) ([\d.]+) ([\d.eE+-]+) ([\d.eE+-]+)$", t)
        if m:
            cur = m.group(1); grid.append((f"{cur}-{m.group(2).upper()}", float(m.group(5)))); continue
        m = re.match(r"^3W XFMR ([pst]) ([\d.]+) ([\d.eE+-]+) ([\d.eE+-]+)$", t)
        if m and cur:
            grid.append((f"{cur}-{m.group(1).upper()}", float(m.group(4))))
    gtop = max(grid, key=lambda x: x[1]); pmax = max(plant, key=lambda x: x[1])[1] if plant else float("nan")
    load = demand - loss
    return dict(Year=year, Buses=buses, Load_MW=load, Generation_MW=demand, Loss_MW=loss, Loss_pct_of_load=100 * loss / load,
                Grid_import_MW=swing, Wind_MW_dispatched=0.0, Vmin_pct_33kV_and_above=min(hv), Vmax_pct_33kV_and_above=max(hv),
                Buses_outside_95_105=outside, Max_transformer_loading_pct=max(gtop[1], pmax),
                Transformers_above_100pct=sum(1 for _, v in grid + plant if v > 100),
                Grid_xfmr_elements=len(grid), Grid_xfmr_above_80=sum(1 for _, v in grid if v > 80), Grid_xfmr_above_100=sum(1 for _, v in grid if v > 100),
                Grid_xfmr_max_pct=gtop[1], Grid_xfmr_max_id=gtop[0], Plant_xfmr_elements=len(plant), Plant_xfmr_max_pct=pmax), volt, grid


def summarise():
    rows = []
    for y in YEARS:
        f = C.ETAP / f"LF_{y}.xls"
        if "General" not in pd.ExcelFile(f).sheet_names:      # text-format export (corrected 2025 report)
            rows.append(summarise_text(f, y)[0]); continue
        g = pd.read_excel(f, sheet_name="General", header=None).set_index(0)[1]
        bus = pd.read_excel(f, sheet_name="Bus")
        br = pd.read_excel(f, sheet_name="Branch")
        src = pd.read_excel(f, sheet_name="Source")
        tr = br[br.Type.str.contains("Transf")]
        hv = bus[bus["Nominal kV"] >= 33]
        plant = tr.ID.str.contains("_PV|_WTG|_BESS|MASS|ESS|PCS", regex=True)
        gt = tr[~plant]
        gtop = gt.sort_values("% Loading", ascending=False).iloc[0]
        wtg = src[src.ID.str.contains("WTG")].MW.sum()
        grid = src[src.ID == "MWP"].MW.sum()
        load, gen, loss = float(g["Load-MW"]), float(g["Generation-MW"]), float(g["Loss-MW"])
        rows.append(dict(Year=y, Buses=len(bus), Load_MW=load, Generation_MW=gen, Loss_MW=loss,
                         Loss_pct_of_load=100 * loss / load, Grid_import_MW=grid, Wind_MW_dispatched=wtg,
                         Vmin_pct_33kV_and_above=hv.Voltage.min(), Vmax_pct_33kV_and_above=hv.Voltage.max(),
                         Buses_outside_95_105=int(((bus.Voltage < 95) | (bus.Voltage > 105)).sum()),
                         Max_transformer_loading_pct=tr["% Loading"].max(),
                         Transformers_above_100pct=int((tr["% Loading"] > 100).sum()),
                         Grid_xfmr_elements=len(gt), Grid_xfmr_above_80=int((gt["% Loading"] > 80).sum()), Grid_xfmr_above_100=int((gt["% Loading"] > 100).sum()),
                         Grid_xfmr_max_pct=float(gtop["% Loading"]), Grid_xfmr_max_id=str(gtop["ID"]),
                         Plant_xfmr_elements=int(plant.sum()), Plant_xfmr_max_pct=float(tr[plant]["% Loading"].max()) if plant.any() else float("nan")))
    return pd.DataFrame(rows)


def installations():
    wb = openpyxl.load_workbook(C.DATA_IN / "RNS_Scenarios_Package.xlsx", data_only=True)
    rows = list(wb["ETAP_Installations_By_Year"].iter_rows(values_only=True))
    d = pd.DataFrame(rows[1:], columns=rows[0])
    return d


if __name__ == "__main__":
    C.DATA_OUT.mkdir(parents=True, exist_ok=True)
    if (C.ETAP / "LF_2025.xls").exists():
        s = summarise(); s.to_csv(C.DATA_OUT / "etap_kpis_by_year.csv", index=False)
        print(s.round(2).to_string(index=False))
    else:
        print("Raw ETAP reports are not included in this release: using the shipped etap_kpis_by_year.csv")
    d = installations()
    inst = d.groupby(["Year", "Tech"]).Add_MW.sum().unstack().fillna(0)
    inst.to_csv(C.DATA_OUT / "installations_by_year_MW.csv")
    print(inst.cumsum().round(1))
    print("BESS energy MWh by year:", d[d.Tech == "BESS"].groupby("Year").Energy_MWh.sum().cumsum().round(0).to_dict())
