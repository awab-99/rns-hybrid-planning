"""Shared constants for the River Nile State (RNS) planning study.

Every number below is an input assumption of the reconstructed baseline or of the
projection model.  Values are taken one-to-one from the original MATLAB scripts
(`river_nile_forecast_dataset.m`, `river_nile_forecast_narx.m`).
"""
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA_IN = ROOT / "data" / "inputs"
DATA_OUT = ROOT / "data" / "outputs_python"
DATA_ML = ROOT / "data" / "outputs_matlab_original"
ETAP = ROOT / "data" / "etap_reports"
FIGS = ROOT / "figures"

YEARS = np.arange(2005, 2026)
DISTRICTS = ["Atbara", "Shandi", "Al damer", "Berber", "Abuhamad", "Almatama"]
URBAN = {"Atbara", "Shandi", "Al damer"}

# ---- observed anchor ------------------------------------------------------
PEAK_STATE_2022_MW = 368.1          # observed maximum monthly state peak, 2022
S_2022_MVA, Q_2022_MVAR = 388.0, 122.7
PF_REF = PEAK_STATE_2022_MW / S_2022_MVA
TANPHI_REF = Q_2022_MVAR / PEAK_STATE_2022_MW

# ---- calibrated / assumed baseline parameters -----------------------------
SHARE_2022 = np.array([0.235, 0.395, 0.100, 0.165, 0.080, 0.025])
SHARE_2022 = SHARE_2022 / SHARE_2022.sum()
G_PEAK = np.array([0.030, 0.034, 0.030, 0.026, 0.024, 0.024])   # annual growth (assumed)
LOAD_FACTOR = 0.40                  # monthly load factor (assumed, checked vs Sep-Oct 2025)
POP_2005 = np.array([180e3, 140e3, 120e3, 100e3, 60e3, 70e3])
G_POP = np.array([0.025, 0.024, 0.023, 0.021, 0.020, 0.020])
ELEC_2005 = np.array([45, 40, 35, 28, 20, 22], float)
ELEC_2023 = np.array([78, 72, 68, 62, 55, 58], float)
ELEC_2025 = np.minimum(ELEC_2023 + np.array([2, 3, 3, 3, 3, 3]), 95)
SECT_2005_URBAN = np.array([0.44, 0.23, 0.28, 0.05])
SECT_2005_RURAL = np.array([0.60, 0.12, 0.18, 0.10])
D_SHARE_PER_YEAR = np.array([0.0, 0.0, 0.002, -0.002])

AVG_MAX = np.array([27, 30, 34, 38, 42, 45, 44, 43, 41, 38, 33, 28], float)
AVG_MIN = np.array([13, 16, 20, 24, 28, 30, 30, 29, 27, 23, 17, 14], float)

# ---- projection model settings -------------------------------------------
MAX_LAG = 12
LF_MIN, LF_MAX = 0.35, 0.70
YOY_CAP_EN, YOY_CAP_PK = 0.10, 0.12
HIDDEN_GRID = [10, 20, 30, 40, 50, 60]
FORECAST_START, FORECAST_END = (2026, 1), (2055, 12)
ELEC_CAP = 95.0

# ---- indicative adequacy and cost assumptions (2055 reference build-out) ----
BESS_RTE = 0.90                 # round-trip efficiency (assumption)
BESS_SOC_MIN, BESS_SOC_MAX = 0.05, 0.95
# unit costs, USD: PV and wind central values are the 2022 global weighted-average total installed costs
# reported by IRENA (876 USD/kW, 1,274 USD/kW); low/high and the storage cost are assumptions of this study
CAPEX = dict(pv=(700, 876, 1300), wind=(1000, 1274, 1900), bess_kwh=(200, 300, 450))   # (low, central, high)
NETWORK_ADDER = 0.15            # interconnection and network reinforcement, share of plant cost (assumption)
DISCOUNT, LIFE_Y = 0.10, 25     # capital-recovery factor inputs
