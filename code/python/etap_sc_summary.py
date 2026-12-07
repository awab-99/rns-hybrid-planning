"""Step 3b - ETAP short-circuit (IEC 60909) and supply-loss load-flow summaries.

SC_2025 ... SC_2045.xls : stage models REV_2025 (transformers corrected) ... REV_2045, short-circuit results (IEC 60909)
SC_2055.xls  : REV_2055 input data only (no fault results); 2050 and 2055 are extrapolated from 2025-2045
superseded/  : earlier reports (Base, earlier REV_2025, REV_2035, REV_2055) kept for the record
NO_PV_LF_2055.xls / NO_WTG_LF_2055.xls : first-pass load flows (no network re-tuning) of the 2055 model with all PV out
               (night-type case, study case LF_PeakNight) and with all wind out (LF_PeakNoWTG).
"""
import re
import numpy as np, pandas as pd
import rns_config as C

MAIN = ["ATB500", "ATB220", "SHN220", "BRB220", "GBS220", "ABH220", "ATB33", "SHN33", "BRB33", "GBS33", "ABH33",
        "ATB11", "SHN11", "BRB11", "GBS11", "ABH11"]
BUS = re.compile(r"^(\S+)\s+(\d+(?:\.\d+)?)\s+(\S+)\s+Bus\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s*$")
CB = re.compile(r"^(?:(\S+)\s+)?(\d+(?:\.\d+)?)\s+(\S+)\s+CB\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)")


def text_rows(path):
    d = pd.read_excel(path, engine="xlrd", header=None)
    out = []
    for i in range(len(d)):
        t = " ".join(str(v).strip() for v in d.iloc[i] if pd.notna(v) and str(v).strip() != "")
        if t:
            out.append(t)
    return out


def sc_table(path):
    R = text_rows(path)
    bus, cb = {}, {}
    for t in R:
        m = BUS.match(t)
        if m:
            bus[m.group(1)] = dict(kV=float(m.group(2)), Ik=float(m.group(4)), ip=float(m.group(5)))
        m = CB.match(t)
        if m:
            try:
                cb[m.group(3)] = dict(pk_rat=float(m.group(4)), int_rat=float(m.group(5)), Ib=float(m.group(10)))
            except ValueError:
                pass
    mva = [t for t in R if t.startswith("MWP ")]
    return bus, cb, (mva[0] if mva else "")


def short_circuit():
    """Fault levels at the main buses for every stage model SC_<year>.xls (2025 ... 2045) that contains results, and a linear-trend
    extrapolation (OLS over the computed stages) to 2050 and 2055. Breaker ratings are those of each stage model."""
    comp = {}
    for y in (2025, 2030, 2035, 2040, 2045, 2050, 2055):
        p = C.ETAP / f"SC_{y}.xls"
        if p.exists():
            t = sc_table(p)
            if sum(m in t[0] for m in MAIN) >= 12:
                comp[y] = t
    cy = sorted(comp); ey = [y for y in (2050, 2055) if y not in comp]
    grid = comp[cy[0]][2]
    rows, brk = [], []
    for b in MAIN:
        v = np.array([comp[y][0][b]["Ik"] for y in cy])
        r = dict(Bus=b, kV=comp[cy[0]][0][b]["kV"])
        for y, x in zip(cy, v):
            r[f"Ik_{y}_kA"] = x
        # three simple extrapolations: OLS over all computed stages, OLS over the last three, persistence of the last interval
        p5 = np.polyfit(cy, v, 1); p3 = np.polyfit(cy[-3:], v[-3:], 1); sl = (v[-1] - v[-2]) / (cy[-1] - cy[-2])
        for y in ey:
            r[f"Ik_{y}_kA"] = float(np.polyval(p5, y))
            cand = [float(np.polyval(p5, y)), float(np.polyval(p3, y)), float(v[-1] + sl * (y - cy[-1]))]
            r[f"Lo_{y}_kA"], r[f"Hi_{y}_kA"] = min(cand), max(cand)
        last = cy[-1]
        d = f"{b}_CB"
        r["Rating_last_kA"] = comp[last][1][d]["int_rat"] if d in comp[last][1] else np.nan
        r[f"Duty_over_rating_{last}_pct"] = 100 * r[f"Ik_{last}_kA"] / r["Rating_last_kA"] if not np.isnan(r["Rating_last_kA"]) else np.nan
        rows.append(r)
        for y in cy:
            if d in comp[y][1]:
                rt = comp[y][1][d]["int_rat"]; ik = comp[y][0][b]["Ik"]
                brk.append(dict(Bus=b, Year=y, Duty_kA=ik, Rating_kA=rt, Duty_over_rating_pct=100 * ik / rt, Extrapolated=False))
        if d in comp[last][1]:
            for y in ey:
                brk.append(dict(Bus=b, Year=y, Duty_kA=r[f"Ik_{y}_kA"], Rating_kA=r["Rating_last_kA"], Duty_over_rating_pct=100 * r[f"Ik_{y}_kA"] / r["Rating_last_kA"], Extrapolated=True))
    df = pd.DataFrame(rows)
    df[f"Change_pct"] = 100 * (df[f"Ik_{cy[-1]}_kA"] / df["Ik_2025_kA"] - 1)
    meta = dict(grid_row=grid, years_computed=",".join(map(str, cy)), years_extrap=",".join(map(str, ey)), last_year=cy[-1])
    return df, pd.DataFrame(brk), meta


def supply_loss():
    rows = []
    for nm, f in [("No PV (night-type)", "NO_PV_LF_2055.xls"), ("No wind (noon)", "NO_WTG_LF_2055.xls")]:
        R = text_rows(C.ETAP / f)
        i = [k for k, t in enumerate(R) if t.startswith("Total Demand")][0]
        def nums(t): return [float(x) for x in re.findall(r"-?\d+\.?\d*(?:e-?\d+)?", t)]
        swing = nums(R[i - 3])[0]; nonswing = nums(R[i - 1])[0]; demand = nums(R[i + 1])[0]
        gl = [k for k, t in enumerate(R) if t.startswith("Total Generic Load")][0]; load = nums(R[gl + 1])[0]
        al = [k for k, t in enumerate(R) if t.startswith("Apparent Losses")][0]; loss = nums(R[al + 1])[0]
        st = [k for k, t in enumerate(R) if t.startswith("Total Static Load")][0]; stat_mvar = nums(R[st + 1])[1]
        nb = [t for t in R[:20] if t.startswith("Number of Buses")][0]
        k0 = [k for k, t in enumerate(R) if t.startswith("Alert Summary Report")][0]
        crit = sum(1 for t in R[k0:] if re.search(r"\s(Over Voltage|Under Voltage|Overload)\s", t)) 
        sect, cc, mm, vs = None, 0, 0, []
        for t in R[k0:]:
            if t.startswith("Critical Report"): sect = "C"; continue
            if t.startswith("Marginal Report"): sect = "M"; continue
            m = re.match(r"^(\S+) (.+?) (Over Voltage|Under Voltage|Overload) (\S+) (\S+) ([\d.]+) ([\d.]+)", t)
            if m and sect:
                if sect == "C": cc += 1
                else: mm += 1
                if "Voltage" in m.group(3):
                    vs.append(float(m.group(7)))
        rows.append(dict(Case=nm, Load_MW=load, Grid_swing_MW=swing, Nonswing_sources_MW=nonswing, Losses_MW=loss, Losses_pct_of_load=100 * loss / load,
                         Shunt_Mvar=stat_mvar, Critical_alerts=cc, Marginal_alerts=mm,
                         Vmin_alert_pct=min(vs) if vs else np.nan, Vmax_alert_pct=max(vs) if vs else np.nan,
                         Buses=int(nb.split()[-1])))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    C.DATA_OUT.mkdir(parents=True, exist_ok=True)
    if not (C.ETAP / "SC_2025.xls").exists():
        print("Raw ETAP reports are not included in this release: using the shipped short-circuit and supply-loss summaries"); raise SystemExit(0)
    sc, brk, meta = short_circuit(); sc.to_csv(C.DATA_OUT / "short_circuit_by_bus.csv", index=False)
    brk.to_csv(C.DATA_OUT / "breaker_duty_by_stage.csv", index=False)
    pd.Series(meta).to_csv(C.DATA_OUT / "short_circuit_meta.csv", header=["value"])
    sl = supply_loss(); sl.to_csv(C.DATA_OUT / "supply_loss_cases_2055.csv", index=False)
    print(sc.round(1).to_string(index=False)); print(meta); print(brk[brk.Bus.isin(["ATB11","SHN11","ATB33"])].round(1).to_string(index=False)); print(sl.round(2).to_string(index=False))
