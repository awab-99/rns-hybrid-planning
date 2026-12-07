# River Nile State Hybrid Power System Planning (2025–2055) — Reproducible Research Package

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24910771.svg)](https://doi.org/10.5281/zenodo.24910771)
[![Code License: MIT](https://img.shields.io/badge/Code_License-MIT-blue.svg)](LICENSE)
[![Data License: CC BY 4.0](https://img.shields.io/badge/Data_License-CC_BY_4.0-lightgrey.svg)](LICENSE-DATA.md)

Companion code, open dataset, and result-reproduction package for the manuscript:

> **Scenario-Based Demand Projection, Adequacy and Load-Flow Verification of a Decentralised PV–Wind–BESS Hybrid System for a Data-Scarce, Post-Conflict Grid: River Nile State, Sudan, 2025–2055**
>
> Awab Hashim Ahmed Abbas\*, Esraa Haj Ahmed Siddig Mohamed, Omnia Hamid Alamin Ali, Alzubair Hassan Karamallah Aldabi, and Mashaair Elsir Rabbah  
> *Department of Electrical and Electronic Engineering, Faculty of Engineering and Technology, Nile Valley University, Atbara, Sudan*  
> \*Corresponding author: Awab H. A. Abbas (`awabhashim2468@gmail.com`)

- **Zenodo archive (v1.0.0):** https://doi.org/10.5281/zenodo.24910771 *(Concept DOI — all versions: https://doi.org/10.5281/zenodo.24910770)*
- **GitHub repository:** https://github.com/awab-99/rns-hybrid-planning

---

## 1. Data Status (Read First)

`data/inputs/rns_reconstructed_baseline_2005_2025.csv` is a **calibrated reconstruction**, not an archive of measured historical records (the national control centre's historical archive was lost during the conflict).

- **Observed utility inputs:** (i) the 2022 state maximum peak (368.1 MW), (ii) observed 2025 peak loads across the ten substation busbars (used for spatial shares), and (iii) load-factor checks against observed demand across three two-month periods (September–October 2025 documented numerically at 0.39–0.41; December 2025–January 2026 and March–April 2026 confirming consistency).
- **Derived/assumed inputs:** district growth rates, fixed seasonal profile, constant annual load factor (0.40), sector shares, approximate population/electrification paths, and rounded state-wide climatology. Every column's provenance is documented in `data/dictionary/rns_baseline_data_dictionary.csv` and `code/python/rns_config.py`.
- **Do not cite or analyse this dataset as measured historical utility data.**

---

## 2. Repository Structure

```text
├── paper/                         # Manuscript (.docx, .pdf) and Node.js builder (build_paper.js)
├── code/
│   ├── python/                    # End-to-end verified Python pipeline (run_all.py)
│   └── matlab/                    # Cleaned MATLAB scripts + original_unmodified/ reference scripts
├── data/
│   ├── inputs/                    # Reconstructed 2005–2025 baseline & scenario workbooks
│   ├── dictionary/                # Column provenance dictionary & cleaned core-column release
│   ├── outputs_matlab_original/   # Original MATLAB reference projections (basis of ETAP studies)
│   ├── outputs_python/            # Python re-implementation, held-out test, adequacy, sensitivity & ETAP CSV summaries
│   └── etap_reports/              # Restricted utility data notice (README_RESTRICTED.txt)
├── figures/                       # Publication figures used in the manuscript (300 dpi PNG + PDF)
├── CITATION.cff                   # Machine-readable citation metadata
├── LICENSE                        # MIT licence (code)
└── LICENSE-DATA.md                # CC BY 4.0 licence (data)
```

---

## 3. Reproducing the Analysis and Figures

```bash
cd code/python
pip install -r requirements.txt
python run_all.py
```

`run_all.py` executes the full workflow (~2–4 minutes):
1. Rebuilds the 2005–2025 baseline from observed anchors (`build_baseline.py`, verified to ~5 × 10⁻¹⁵ relative difference against the study file).
2. Generates the column provenance dictionary and cleaned core-column release (`build_data_dictionary.py`).
3. Runs the independent Python NARX projection and 48-month chronological held-out test (`narx_projection.py`).
4. Loads the shipped ETAP load-flow, short-circuit, and supply-loss CSV summaries (`etap_summary.py`, `etap_sc_summary.py` — both automatically use the archived summaries in `data/outputs_python/` when restricted raw ETAP `.xls` files are absent).
5. Computes the scenario envelope, load-factor sensitivity, indicative monthly balance, 24-hour peak-day LP dispatch, and CAPEX envelope (`scenarios_sensitivity.py`, `indicative_adequacy.py`).
6. Regenerates all manuscript figures (`make_figures.py`) and JSON summary numbers (`paper_numbers.py`).

To rebuild the Word manuscript from the generated outputs (requires Node.js and `npm install docx`):

```bash
cd paper
node build_paper.js
```

---

## 4. Methodological Notes

- **Dual NARX implementations & scenario envelope:** `code/matlab/narx_projection.m` (Bayesian-regularised) produced the reference projection (1,067 MW sum of district peaks in 2055) driving the ETAP models (`data/outputs_matlab_original/`). `code/python/narx_projection.py` (L-BFGS with chronological split: train ≤ 2019, select 2020–2021, held-out test 2022–2025) yields 673 MW in 2055. This extrapolation divergence motivates the scenario envelope (673–1,424 MW) presented in the paper.
- **Original MATLAB RMSE correction:** `data/outputs_matlab_original/validation_rmse_as_reported_by_matlab.csv` contains an earlier `RMSE_Peak` metric computed using *observed* rather than predicted energy; it understates peak error and is not used in the manuscript. The cleaned `code/matlab/narx_projection.m` computes `RMSE_Peak` and `MAPE_Peak_pct` strictly from predicted energy.
- **ETAP network data restriction:** Raw ETAP models and full `.xls` reports contain confidential transmission-utility parameters and are not publicly distributed (see `data/etap_reports/README_RESTRICTED.txt`). All extracted tables underlying Section 8 (`etap_kpis_by_year.csv`, `short_circuit_by_bus.csv`, `breaker_duty_by_stage.csv`, and `supply_loss_cases_2055.csv`) are included in `data/outputs_python/`. Raw reports may be requested via the corresponding author subject to utility approval.
- **Note on scenario workbook sheet:** The sheet `Transformer_Upgrade_Check` in `RNS_Scenarios_Package.xlsx` compares busbar MW against a single transformer rating and is not consistent with ETAP branch loadings; the manuscript relies strictly on the ETAP winding loadings (`Table 11`).

---

## 5. Scope and Limitations

- Load-flow studies cover seven steady-state peak-noon build-out stages (2025–2055, up to 579 buses) plus two untuned 2055 supply-loss cases (all-PV out and all-wind out).
- IEC 60909 three-phase short-circuit levels are computed in ETAP for 2025–2045 (assuming a 4,360 MVA, X/R = 40 national-grid source at 500 kV) and linearly extrapolated to 2050 and 2055.
- Monthly energy balance, 24-hour peak-day BESS dispatch, and the USD 1.1–2.3 billion CAPEX envelope are indicative planning-grade checks. Full 8,760-hour chronological operation, N−1 transformer/line outages, dynamic/transient stability, and islanded operation are outside the scope of this study.
- The Atbara district trajectory plateaus at 277.9 MW (2042–2054) due to the projection guard-rails; state-level scenarios are the recommended planning basis.

---

## 6. Licence and Citation

- **Code:** MIT Licence ([`LICENSE`](LICENSE))
- **Data:** Creative Commons Attribution 4.0 International ([`LICENSE-DATA.md`](LICENSE-DATA.md))

If you use this code or dataset, please cite it via [`CITATION.cff`](CITATION.cff) or the following reference:

```bibtex
@dataset{abbas_2026_rns_hybrid,
  author       = {Abbas, Awab Hashim Ahmed and Mohamed, Esraa Haj Ahmed Siddig and Ali, Omnia Hamid Alamin and Aldabi, Alzubair Hassan Karamallah and Rabbah, Mashaair Elsir},
  title        = {River Nile State PV-wind-BESS planning: reconstructed baseline, demand projection, adequacy and load-flow summaries (code and data)},
  year         = {2026},
  version      = {v1.0.0},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.24910771},
  url          = {[https://doi.org/10.5281/zenodo.24910771](https://doi.org/10.5281/zenodo.24910771)}
}
```
