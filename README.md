# River Nile State hybrid-system planning – reproducible package

Companion package of the manuscript *Scenario-Based Demand Projection and Load-Flow Verification of a
Decentralised PV–Wind–BESS Hybrid System for a Data-Scarce, Post-Conflict Grid: River Nile State, Sudan, 2025–2055*.

## Data status (read first)
`data/inputs/rns_reconstructed_baseline_2005_2025.csv` is a **calibrated reconstruction**, not an archive of
measurements. Observed inputs: the 2022 state peak (368.1 MW), 2025 substation loads, and the load factor of
September–October 2025 (0.39–0.41). Everything else (district growth rates, seasonal profile, load factor 0.40,
sector shares, population, electrification, climatology) is an assumption documented in
`code/python/rns_config.py` and in the paper. Never describe this file as measured data.

## Layout
```
paper/      manuscript (Word + PDF) and its builder (Node, docx)
code/python Python pipeline (runs end to end, verified)
code/matlab cleaned MATLAB scripts (NOT executed in the preparation environment) + original_unmodified/
data/inputs            reconstructed baseline, scenario workbook(s)
data/outputs_matlab_original   projections produced by the original MATLAB run (used for the ETAP studies)
data/outputs_python    outputs of the Python pipeline (re-implementation, held-out test, scenarios, ETAP KPIs)
data/etap_reports      ETAP load-flow reports LF_2025 ... LF_2055 and LOAD_ANALYZER
figures/    figures used in the paper (PNG 300 dpi + PDF)
```

## Run
```
cd code/python
pip install -r requirements.txt
python run_all.py                  # baseline check, projection, ETAP summary, scenarios, figures, numbers
cd ../../paper && node build_paper.js   # rebuilds the Word manuscript (needs `npm i docx`)
```
`build_baseline.py` rebuilds the baseline from the anchors and verifies it against the study file
(max relative difference ~5e-15).

## Two implementations of the projection model
* **MATLAB** (`code/matlab/narx_projection.m`) produced the projection that drove the ETAP studies
  (`data/outputs_matlab_original`). Reference case of the paper.
* **Python** (`code/python/narx_projection.py`) is an independent re-implementation with a held-out test window
  (train ≤2019, select 2020–2021, test 2022–2025) and a benchmark. Its 2055 projection (≈673 MW) differs strongly
  from the MATLAB one (≈1,067 MW): this model-form uncertainty is the reason the paper carries scenarios.

## Corrections to the original MATLAB statistics
`data/outputs_matlab_original/validation_rmse_as_reported_by_matlab.csv` contains `RMSE_Peak`, computed with
*observed* energy; it understates the peak error and must not be cited. `narx_projection.m` now computes
`RMSE_Peak` and `MAPE_Peak_pct` from predicted energy. Re-run it in MATLAB to regenerate the file.

## Known limits
Steady-state, peak-noon load-flow snapshots only; no evening/annual energy balance, stability, islanding or economics.
The Atbara district trajectory plateaus at 277.9 MW (2042–2054) because of the guard-rails.

## ETAP short-circuit and supply-loss studies
`data/etap_reports/SC_2025.xls ... SC_2045.xls` are the short-circuit reports (IEC 60909, maximum) of the stage models REV_2025 (transformers corrected)
to REV_2045 and give Tables 12 and 13. 2050 and 2055 are extrapolated (linear trend over the computed stages; the range over three simple
methods is also reported). `SC_2055.xls` holds input data only. Earlier reports are kept in `data/etap_reports/superseded/`.
Convergence of the 2040 and 2045 models needed adjusted solver settings for the converter-interfaced current sources: record the exact option and value in
`data/etap_reports/SOLVER_SETTINGS_NOTE.md` (the manuscript says they are recorded in the supplementary material).
`NO_PV_LF_2055.xls` and `NO_WTG_LF_2055.xls` are untuned load flows of the 2055 model (Table 14).
`python code/python/etap_sc_summary.py` regenerates both data sets. The 500 kV grid source is 4,360 MVA, X/R = 40 (`Power Grid Input Data`); confirm it with the transmission utility.

## Dataset
`data/dictionary/rns_baseline_data_dictionary.csv` classifies every column (core / driver / climate / approximate / placeholder).
`data/dictionary/rns_baseline_core_columns_2005_2025.csv` is the cleaned release without placeholder columns.
Citation name for the corresponding author: Awab H. A. Abbas (full: Awab Hashim Ahmed Abbas).

Corresponding author contact: awabhashim2468@gmail.com

Note: the sheet `Transformer_Upgrade_Check` of the scenario workbook compares busbar MW with the rating of one transformer and is NOT consistent with the ETAP branch loadings; the manuscript uses the ETAP loadings (Table 11). See ETAP_NEEDS.md for what is still required from the ETAP project.

## When new short-circuit reports are available
Put the new reports in `data/etap_reports/` named `SC_<year>.xls` (2025 ... 2055), then run
```
cd code/python && python etap_sc_summary.py && python paper_numbers.py && cd ../../paper && node build_paper.js
```
Table 12, Section 8.2, the abstract, the conclusions and the limitations adapt to the years that contain results.
Breaker ratings are read from each stage model (40 kA existing; 100 kA Atbara and 63 kA Shendi from the 2040 and 2045 models).

## Licence and citation
Code: MIT (`LICENSE`). Data: CC BY 4.0 (`LICENSE-DATA.md`). Cite using `CITATION.cff`. Release on Zenodo: create a GitHub repository from this folder,
publish a release, and enable the Zenodo-GitHub integration (or upload the zip to Zenodo directly) to obtain a DOI; then put the DOI in the manuscript
(Data and code availability) and in `CITATION.cff`.

## After the Zenodo DOI exists
Edit `paper/submission_info.json` (`repo_url`, `doi`) and run `cd paper && node build_paper.js`; the Data and code availability paragraph of the manuscript then names the repository and the DOI. Also put the DOI in `CITATION.cff`.
