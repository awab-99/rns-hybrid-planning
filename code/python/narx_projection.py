"""Step 2 - NARX-type neural projection model (Python re-implementation).

Faithful port of `river_nile_forecast_narx.m` with two methodological additions that the
original script lacked:
  (i)  a held-out TEST window (2022-2025) that is never used for early stopping or
       architecture selection (train <=2019, selection 2020-2021, test 2022-2025);
  (ii) a naive seasonal-growth benchmark evaluated on the same window.
The peak-load error is computed from the PREDICTED energy and PREDICTED load factor
(the original `RMSE_Peak` used observed energy and therefore under-stated the error).

Per district three regressors are trained (as in the MATLAB code):
  E  : log monthly energy                  (12 lags + CDD, HDD, sin/cos, trend, population, electrification)
  LF : logit monthly load factor
  SH : logit sector shares (residential, commercial, industrial)
Peak = E*1000 / (LF * hours).  Projection 2026-2055 is recursive with engineering
guard-rails (3-month median, same-month YoY cap 10 % energy / 12 % peak, LF band).
"""
import calendar
import itertools
import warnings
import numpy as np
import pandas as pd
from sklearn.neural_network import MLPRegressor
import rns_config as C

warnings.filterwarnings("ignore")
rng_seeds = [0, 1, 2]
ALPHAS = [1e-2, 1e-1]


# ----------------------------------------------------------------- features
def _hours(y, m):
    return calendar.monthrange(int(y), int(m))[1] * 24


def build_Xy(Th: pd.DataFrame, tgt: str):
    Th = Th.sort_values(["Year", "Month"]).reset_index(drop=True)
    E = Th.Total_Consumption_GWh.values
    dpm = np.array([calendar.monthrange(int(y), int(m))[1] for y, m in zip(Th.Year, Th.Month)])
    hrs = dpm * 24
    cdd = np.maximum(0, Th.Avg_Max_Temp_C.values - 18) * dpm
    hdd = np.maximum(0, 18 - Th.Avg_Min_Temp_C.values) * dpm
    if tgt == "E":
        y = np.log(np.maximum(E, 1e-6))[:, None]
    elif tgt == "LF":
        lf = np.clip(1000 * E / np.maximum(Th.Peak_Load_MW.values * hrs, 1e-6), C.LF_MIN, C.LF_MAX)
        y = np.log(lf / (1 - lf))[:, None]
    else:
        ss = Th[["Residential_GWh", "Commercial_GWh", "Industrial_GWh", "Agricultural_GWh"]].sum(axis=1).values
        cols = []
        for c in ["Residential_GWh", "Commercial_GWh", "Industrial_GWh"]:
            r = np.clip(Th[c].values / np.maximum(ss, 1e-9), 1e-4, 1 - 1e-4)
            cols.append(np.log(r / (1 - r)))
        y = np.column_stack(cols)
    lag = np.full((len(Th), C.MAX_LAG), np.nan)
    for L in range(1, C.MAX_LAG + 1):
        lag[L:, L - 1] = E[:-L]
    trend = Th.Year.values - Th.Year.min()
    X = np.column_stack([lag, cdd, hdd, np.sin(2 * np.pi * Th.Month / 12), np.cos(2 * np.pi * Th.Month / 12),
                         trend, Th.Population_Total.values, Th.Electrification_Rate_percent.values])
    ok = ~np.isnan(X).any(axis=1)
    dates = pd.to_datetime(dict(year=Th.Year, month=Th.Month, day=1))[ok].values
    return X[ok], y[ok], dates


def zfit(X):
    mu, sg = X.mean(0), X.std(0, ddof=1)
    sg[sg == 0] = 1.0
    return mu, sg


def fit_net(X, y, h, alpha, seed):
    net = MLPRegressor(hidden_layer_sizes=(h,), activation="tanh", solver="lbfgs", alpha=alpha,
                       max_iter=1500, tol=1e-9, random_state=seed)
    net.fit(X, y.ravel() if y.shape[1] == 1 else y)
    return net


def select_and_fit(Xz, y, tr, vl):
    """Grid over hidden units x regularisation x seeds; selection by validation RMSE."""
    best = (np.inf, None, None)
    for h, a, s in itertools.product(C.HIDDEN_GRID, ALPHAS, rng_seeds):
        net = fit_net(Xz[tr], y[tr], h, a, s)
        p = net.predict(Xz[vl]).reshape(len(vl.nonzero()[0]), -1)
        rm = np.sqrt(np.mean((p - y[vl]) ** 2))
        if rm < best[0]:
            best = (rm, (h, a, s), net)
    return best


# ------------------------------------------------------------ recursion core
def predict_row(models, mus, xbase):
    out = {}
    for k in ("E", "LF", "SH"):
        z = (xbase - mus[k][0]) / mus[k][1]
        out[k] = np.atleast_1d(models[k].predict(z[None, :]))[0] if k != "SH" else models[k].predict(z[None, :])[0]
    return out


def recursive_forecast(models, mus, E_hist12, drivers: pd.DataFrame, guard=False):
    """drivers: columns Year, Month, CDD, HDD, trend, Pop, Elec. Returns E, LF, shares, peak."""
    lag = list(E_hist12[::-1])                       # most recent first
    n = len(drivers)
    E = np.zeros(n); LF = np.zeros(n); SH = np.zeros((n, 3)); PK = np.zeros(n)
    for t in range(n):
        r = drivers.iloc[t]
        xb = np.array(lag[:C.MAX_LAG] + [r.CDD, r.HDD, np.sin(2 * np.pi * r.Month / 12), np.cos(2 * np.pi * r.Month / 12),
                                          r.trend, r.Pop, r.Elec])
        o = predict_row(models, mus, xb)
        e = max(np.exp(o["E"]), 1e-6)
        lf = float(np.clip(1 / (1 + np.exp(-o["LF"])), C.LF_MIN, C.LF_MAX))
        sh = 1 / (1 + np.exp(-np.asarray(o["SH"])))
        sh = sh / sh.sum()
        E[t], LF[t], SH[t] = e, lf, sh
        PK[t] = e * 1000 / max(lf * _hours(r.Year, r.Month), 1e-9)
        lag = [e] + lag[:C.MAX_LAG - 1]
    return E, LF, SH, PK


def movmed(v, w=3):
    h = w // 2
    return np.array([np.median(v[max(0, i - h): min(len(v), i + h + 1)]) for i in range(len(v))])


def yoy_cap(years, months, v, cap):
    v = v.copy()
    for m in range(1, 13):
        idx = np.where(months == m)[0]
        for a, b in zip(idx[:-1], idx[1:]):
            v[b] = max(v[b], v[a])
            v[b] = min(v[b], v[a] * (1 + cap))
    return v


def robust_cagr(y, years):
    y = np.asarray(y, float)
    if len(y) >= 2 and y[0] > 0:
        dt = years[-1] - years[0]
        if dt <= 0:
            return 0.02
        g = (y[-1] / y[0]) ** (1 / dt) - 1
        return float(np.clip(g if np.isfinite(g) else 0.02, 0.005, 0.06))
    return 0.02


def future_drivers(Th, clim_max, clim_min):
    last_year = int(Th.Year.max())
    dates = pd.date_range(f"{C.FORECAST_START[0]}-01-01", f"{C.FORECAST_END[0]}-12-01", freq="MS")
    f = pd.DataFrame(dict(Year=dates.year, Month=dates.month))
    win = Th[Th.Year >= max(2018, last_year - 5)]
    cagr = robust_cagr(win.Population_Total.values, win.Year.values)
    pop0 = Th.Population_Total.iloc[-1]
    f["Pop"] = np.maximum(pop0 * (1 + cagr) ** (f.Year - last_year), pop0 * (1 - 1e-6))
    eh = Th.Electrification_Rate_percent.values
    w = min(60, len(eh) - 1)
    de = np.diff(eh[-w - 1:]); e0 = eh[-w - 1:-1]
    r = np.nanmean(de / np.maximum(C.ELEC_CAP - e0, 1e-3))
    if not np.isfinite(r) or r <= 0:
        r = 0.005
    ep, ef = eh[-1], []
    for _ in range(len(f)):
        ep = min(max(ep + r * (C.ELEC_CAP - ep), 0), C.ELEC_CAP); ef.append(ep)
    f["Elec"] = ef
    dpm = np.array([calendar.monthrange(y, m)[1] for y, m in zip(f.Year, f.Month)])
    f["CDD"] = np.maximum(0, clim_max[f.Month.values - 1] - 18) * dpm
    f["HDD"] = np.maximum(0, 18 - clim_min[f.Month.values - 1]) * dpm
    f["trend"] = f.Year - Th.Year.min()
    f["dpm"] = dpm
    return f


# ----------------------------------------------------------------- benchmark
def seasonal_growth_benchmark(Th_train, n_steps):
    """E_hat(t) = E(t-12) * (1+g); g = CAGR of annual energy over the last 5 training years."""
    ann = Th_train.groupby("Year").Total_Consumption_GWh.sum()
    g = (ann.iloc[-1] / ann.iloc[-6]) ** (1 / 5) - 1
    E = list(Th_train.sort_values(["Year", "Month"]).Total_Consumption_GWh.values[-12:])
    out = []
    for _ in range(n_steps):
        e = E[-12] * (1 + g)
        E.append(e); out.append(e)
    return np.array(out), g


def run():
    base = pd.read_csv(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    base["Date"] = pd.to_datetime(dict(year=base.Year, month=base.Month, day=1))
    C.DATA_OUT.mkdir(parents=True, exist_ok=True)
    clim_max, clim_min = C.AVG_MAX, C.AVG_MIN
    TR_END, VAL_END = pd.Timestamp("2019-12-01"), pd.Timestamp("2021-12-01")
    rows_eval, sel_rows = [], []
    final = {}
    test_pred = {}
    for d in C.DISTRICTS:
        Th = base[base.District == d].sort_values("Date").reset_index(drop=True)
        data = {k: build_Xy(Th, k) for k in ("E", "LF", "SH")}
        dates = data["E"][2]
        tr = dates <= np.datetime64(TR_END)
        vl = (dates > np.datetime64(TR_END)) & (dates <= np.datetime64(VAL_END))
        te = dates > np.datetime64(VAL_END)
        # ---- selection on 2020-2021, models trained on <=2019
        models, mus, chosen = {}, {}, {}
        for k in ("E", "LF", "SH"):
            X, y, _ = data[k]
            mu, sg = zfit(X[tr]); mus[k] = (mu, sg)
            Xz = (X - mu) / sg
            rm, cfg, net = select_and_fit(Xz, y, tr, vl)
            # refit selected configuration on train+val for the held-out test
            trv = tr | vl
            mu2, sg2 = zfit(X[trv]); mus[k] = (mu2, sg2)
            net = fit_net((X[trv] - mu2) / sg2, y[trv], cfg[0], cfg[1], cfg[2])
            models[k], chosen[k] = net, cfg
            sel_rows.append(dict(District=d, Target=k, hidden=cfg[0], alpha=cfg[1], seed=cfg[2], val_rmse=rm))
        # ---- recursive 48-month test (Jan 2022 - Dec 2025) with observed drivers
        test = Th[(Th.Date > VAL_END)].reset_index(drop=True)
        hist12 = Th[Th.Date <= VAL_END].Total_Consumption_GWh.values[-12:]
        drv = test[["Year", "Month", "Population_Total", "Electrification_Rate_percent"]].copy()
        drv.columns = ["Year", "Month", "Pop", "Elec"]
        dpm = np.array([calendar.monthrange(y, m)[1] for y, m in zip(drv.Year, drv.Month)])
        drv["CDD"] = np.maximum(0, clim_max[drv.Month.values - 1] - 18) * dpm
        drv["HDD"] = np.maximum(0, 18 - clim_min[drv.Month.values - 1]) * dpm
        drv["trend"] = drv.Year - Th.Year.min()
        E, LF, SH, PK = recursive_forecast(models, mus, hist12, drv)
        # one-step-ahead (observed lags) for reference
        X, y, _ = data["E"]
        z = (X[te] - mus["E"][0]) / mus["E"][1]
        E1 = np.exp(models["E"].predict(z))
        zl = (data["LF"][0][te] - mus["LF"][0]) / mus["LF"][1]
        LF1 = 1 / (1 + np.exp(-models["LF"].predict(zl)))
        hrs = np.array([_hours(a, b) for a, b in zip(test.Year, test.Month)])
        PK1 = E1 * 1000 / (np.clip(LF1, C.LF_MIN, C.LF_MAX) * hrs)
        Bn, g = seasonal_growth_benchmark(Th[Th.Date <= VAL_END], len(test))
        PKn = Bn * 1000 / (C.LOAD_FACTOR * hrs)
        obsE, obsP = test.Total_Consumption_GWh.values, test.Peak_Load_MW.values
        mape = lambda a, b: 100 * np.mean(np.abs(a - b) / b)
        rmse = lambda a, b: float(np.sqrt(np.mean((a - b) ** 2)))
        rows_eval.append(dict(District=d,
            NARX_onestep_E_MAPE=mape(E1, obsE), NARX_onestep_Peak_MAPE=mape(PK1, obsP), NARX_onestep_Peak_RMSE_MW=rmse(PK1, obsP),
            NARX_rec48_E_MAPE=mape(E, obsE), NARX_rec48_Peak_MAPE=mape(PK, obsP), NARX_rec48_Peak_RMSE_MW=rmse(PK, obsP),
            NARX_rec48_Peak_maxAPE=100 * np.max(np.abs(PK - obsP) / obsP),
            Naive_rec48_E_MAPE=mape(Bn, obsE), Naive_rec48_Peak_MAPE=mape(PKn, obsP), Naive_rec48_Peak_RMSE_MW=rmse(PKn, obsP)))
        test_pred[d] = pd.DataFrame(dict(Year=test.Year, Month=test.Month, obs_peak=obsP, narx_peak=PK, naive_peak=PKn,
                                        obs_E=obsE, narx_E=E, naive_E=Bn))
        # ---- final model: refit on ALL data (<=2025) with the selected configuration
        fm, fmu = {}, {}
        for k in ("E", "LF", "SH"):
            X, y, _ = data[k]
            mu, sg = zfit(X); fmu[k] = (mu, sg)
            fm[k] = fit_net((X - mu) / sg, y, *chosen[k])
        fut = future_drivers(Th, clim_max, clim_min)
        E, LF, SH, PK = recursive_forecast(fm, fmu, Th.Total_Consumption_GWh.values[-12:], fut)
        r_, c_, i_ = E * SH[:, 0], E * SH[:, 1], E * SH[:, 2]
        a_ = np.maximum(E * (1 - SH.sum(1)), 0)
        Es, PKs = movmed(E), movmed(PK)
        Es = yoy_cap(fut.Year.values, fut.Month.values, Es, C.YEAR_CAP_EN if hasattr(C, "YEAR_CAP_EN") else C.YOY_CAP_EN)
        PKs = yoy_cap(fut.Year.values, fut.Month.values, PKs, C.YOY_CAP_PK)
        sec = np.column_stack([movmed(r_), movmed(c_), movmed(i_), movmed(a_)])
        sec = sec * (Es / np.maximum(sec.sum(1), 1e-9))[:, None]
        final[d] = pd.DataFrame(dict(Year=fut.Year, Month=fut.Month, District=d, Total_Consumption_GWh=Es,
                                     Peak_Load_MW=PKs, Residential_GWh=sec[:, 0], Commercial_GWh=sec[:, 1],
                                     Industrial_GWh=sec[:, 2], Agricultural_GWh=sec[:, 3],
                                     Population_Total=fut.Pop, Electrification_Rate_percent=fut.Elec))
    allF = pd.concat(final.values(), ignore_index=True)
    # state-level load-factor clamp pushed down to districts (as in the MATLAB code)
    G = allF.groupby(["Year", "Month"])
    S = G[["Total_Consumption_GWh", "Peak_Load_MW"]].sum().reset_index()
    hrsS = np.array([_hours(a, b) for a, b in zip(S.Year, S.Month)])
    lfS = 1000 * S.Total_Consumption_GWh / (S.Peak_Load_MW * hrsS)
    newP = S.Peak_Load_MW.copy()
    newP[lfS < C.LF_MIN] = 1000 * S.Total_Consumption_GWh[lfS < C.LF_MIN] / (C.LF_MIN * hrsS[lfS < C.LF_MIN])
    newP[lfS > C.LF_MAX] = 1000 * S.Total_Consumption_GWh[lfS > C.LF_MAX] / (C.LF_MAX * hrsS[lfS > C.LF_MAX])
    scale = (newP / S.Peak_Load_MW).values
    sc = pd.DataFrame(dict(Year=S.Year, Month=S.Month, scale=scale))
    allF = allF.merge(sc, on=["Year", "Month"])
    allF["Peak_Load_MW"] *= allF.scale
    allF = allF.drop(columns="scale")
    allF["Peak_Apparent_MVA"] = allF.Peak_Load_MW / C.PF_REF
    allF["Peak_Reactive_MVAR"] = allF.Peak_Load_MW * C.TANPHI_REF
    allF.to_csv(C.DATA_OUT / "projection_all_districts_2026_2055_python.csv", index=False)
    pd.DataFrame(rows_eval).to_csv(C.DATA_OUT / "heldout_test_metrics_2022_2025.csv", index=False)
    pd.DataFrame(sel_rows).to_csv(C.DATA_OUT / "selected_hyperparameters.csv", index=False)
    pd.concat([v.assign(District=k) for k, v in test_pred.items()]).to_csv(C.DATA_OUT / "heldout_test_predictions.csv", index=False)
    return allF, pd.DataFrame(rows_eval), pd.DataFrame(sel_rows)


if __name__ == "__main__":
    allF, ev, sel = run()
    print(ev.round(3).to_string(index=False))
    print(sel.groupby("Target").hidden.value_counts().to_string())
