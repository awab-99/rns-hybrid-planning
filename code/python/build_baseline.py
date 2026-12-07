"""Step 1 - Reconstructed baseline (2005-2025).

Re-implements `river_nile_forecast_dataset.m`.  The baseline is NOT an archive of
measurements: it is a calibrated reconstruction anchored on the observed 2022 state
peak (368.1 MW), with monthly energy derived from the peak through the load factor
(0.40) and calendar hours, sectoral shares drifting slowly, and demographic /
climatic drivers compiled from public sources and utility estimates.

Running this file regenerates the baseline and verifies it against the CSV that was
used in the study (data/inputs/rns_reconstructed_baseline_2005_2025.csv).
"""
import calendar
import numpy as np
import pandas as pd
import rns_config as C


def season_profile():
    m = np.arange(1, 13)
    s = 1.0 + 0.12 * np.sin(2 * np.pi * (m - 7) / 12) + 0.03 * np.sin(4 * np.pi * (m - 2) / 12)
    return s / s.mean()


def build_baseline() -> pd.DataFrame:
    nD, nY = len(C.DISTRICTS), len(C.YEARS)
    season = season_profile()
    # district peak in 2022 (maximum month) -> mean-month base -> back-cast to 2005
    peak2022_max = C.PEAK_STATE_2022_MW * C.SHARE_2022
    base2022_mean = peak2022_max / season.max()
    base2005 = base2022_mean / (1 + C.G_PEAK) ** (2022 - 2005)
    yrs = C.YEARS - 2005
    peak_mean = base2005[:, None] * (1 + C.G_PEAK)[:, None] ** yrs[None, :]      # [nD,nY]
    pop = C.POP_2005[:, None] * (1 + C.G_POP)[:, None] ** yrs[None, :]
    # electrification: 2005 -> 2023 -> 2025 (piece-wise linear)
    elec = np.zeros((nD, nY))
    for j, y in enumerate(C.YEARS):
        if y <= 2023:
            t = (y - 2005) / (2023 - 2005)
            elec[:, j] = C.ELEC_2005 + t * (C.ELEC_2023 - C.ELEC_2005)
        else:
            t = (y - 2023) / (2025 - 2023)
            elec[:, j] = C.ELEC_2023 + t * (C.ELEC_2025 - C.ELEC_2023)
    rows = []
    for d, name in enumerate(C.DISTRICTS):
        base = C.SECT_2005_URBAN if name in C.URBAN else C.SECT_2005_RURAL
        for j, y in enumerate(C.YEARS):
            sh = base + (y - 2005) * C.D_SHARE_PER_YEAR
            sh = np.where(sh < 0, 0.01, sh)
            sh = sh / sh.sum()
            for mi in range(1, 13):
                P = peak_mean[d, j] * season[mi - 1]
                hrs = calendar.monthrange(y, mi)[1] * 24
                E = C.LOAD_FACTOR * P * hrs / 1000.0
                rows.append(dict(
                    Year=y, Month=mi, State="River Nile", District=name,
                    Total_Consumption_GWh=E, Peak_Load_MW=P,
                    Residential_GWh=E * sh[0], Commercial_GWh=E * sh[1],
                    Industrial_GWh=E * sh[2], Agricultural_GWh=E * sh[3],
                    Avg_Temp_C=(C.AVG_MAX[mi - 1] + C.AVG_MIN[mi - 1]) / 2,
                    Avg_Max_Temp_C=C.AVG_MAX[mi - 1], Avg_Min_Temp_C=C.AVG_MIN[mi - 1],
                    Population_Total=pop[d, j], Electrification_Rate_percent=elec[d, j]))
    df = pd.DataFrame(rows).sort_values(["Year", "Month", "District"]).reset_index(drop=True)
    return df


def verify(df: pd.DataFrame, ref_path) -> pd.DataFrame:
    ref = pd.read_csv(ref_path).sort_values(["Year", "Month", "District"]).reset_index(drop=True)
    cols = ["Total_Consumption_GWh", "Peak_Load_MW", "Residential_GWh", "Commercial_GWh",
            "Industrial_GWh", "Agricultural_GWh", "Avg_Max_Temp_C", "Avg_Min_Temp_C",
            "Population_Total", "Electrification_Rate_percent"]
    out = []
    for c in cols:
        rel = np.max(np.abs(df[c].values - ref[c].values) / np.maximum(np.abs(ref[c].values), 1e-9))
        out.append(dict(column=c, max_rel_diff=rel))
    return pd.DataFrame(out)


if __name__ == "__main__":
    df = build_baseline()
    C.DATA_OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(C.DATA_OUT / "baseline_rebuilt_python.csv", index=False)
    chk = verify(df, C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    print(chk.to_string(index=False))
    st = df[df.Year == 2022].groupby("Month").Peak_Load_MW.sum().max()
    print(f"State maximum monthly peak 2022 = {st:.1f} MW (anchor 368.1 MW)")
    chk.to_csv(C.DATA_OUT / "baseline_reproduction_check.csv", index=False)
