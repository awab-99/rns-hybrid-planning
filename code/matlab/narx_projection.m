%% narx_projection.m  (cleaned release)
% River Nile State (Sudan) - long-horizon demand projection, 2026-2055.
%
% PURPOSE
%   Three neural regressors per district (energy, load factor, sector shares) trained on the
%   RECONSTRUCTED BASELINE (rns_reconstructed_baseline_2005_2025.csv), then recursive monthly
%   projection with engineering guard-rails (3-month median, same-month YoY caps of 10 % for
%   energy and 12 % for peak, load-factor band 0.35-0.70, state-level LF clamp).
%
% IMPORTANT NOTES FOR USERS OF THIS CODE
%   1. The input series is a calibrated reconstruction (see build_baseline_dataset.m), not an
%      archive of measurements. Errors reported here measure fidelity to that reconstruction.
%   2. Validation window (valStart) is used for early stopping AND for architecture selection;
%      there is no independent test window in this MATLAB script. The Python re-implementation
%      (code/python/narx_projection.py) adds a held-out 2022-2025 test window and a benchmark.
%   3. CORRECTED METRIC: RMSE_Peak and MAPE_Peak_pct are now computed from the PREDICTED energy
%      and predicted load factor. (The earlier release used observed energy, which understated
%      the peak error.)
%   4. Long-horizon (30-year) output depends on extrapolation of the demographic/electrification
%      drivers; see the scenario analysis in code/python/scenarios_sensitivity.py.
%
% Inputs : rns_reconstructed_baseline_2005_2025.csv
% Outputs: river_nile_all_forecasts.csv, river_nile_integrity_report.csv,
%          river_nile_validation_rmse.csv, per-district CSV/XLSX, figs/*.png

clear; clc; close all;

%% ---------------- Files, options, constants ----------------
DATA_FILE = 'rns_reconstructed_baseline_2005_2025.csv';

SAVE_PNG  = true;
SHOW_FIGS = false;
OUT_DIR   = 'figs';
if SAVE_PNG && ~exist(OUT_DIR,'dir'), mkdir(OUT_DIR); end

START_FORECAST = datetime(2026,1,1);
END_FORECAST   = datetime(2055,12,1);

% Planning references (circa-2022 targets)
TARGET_P_2022_MW   = 368.1;
TARGET_S_2022_MVA  = 388.0;
TARGET_Q_2022_MVAR = 122.7;
PF_REF     = TARGET_P_2022_MW / TARGET_S_2022_MVA;   % ~0.9487
TANPHI_REF = TARGET_Q_2022_MVAR / TARGET_P_2022_MW;  % ~0.333

LF_MIN = 0.35; LF_MAX = 0.70;    % monthly load-factor band
YOY_CAP_EN = 0.10;               % <=10% YoY cap (same month) for Energy
YOY_CAP_PK = 0.12;               % <=12% YoY cap (same month) for Peak

valStart = datetime(2022,1,1);   % validation window start

hiddenGrid   = [10 20 30 40 50 60];
trainerOrder = {'trainbr','trainscg'};
TIME_CAP_S   = 30;

baseLW = 1.6; stateLW = 2.4; fsAxis = 12;

%% ---------------- Load and basic prep ----------------
fprintf('Loading dataset: %s\n', DATA_FILE);
T = readtable(DATA_FILE);
T = sortrows(T, {'Year','Month','District'});
T.Date = datetime(T.Year, T.Month, 1);

% Ensure climate columns exist
if ~ismember('Avg_Temp_C', T.Properties.VariableNames)
    T.Avg_Temp_C = 30 + 7*sin(2*pi*(T.Month-4)/12);
end
if ~ismember('Avg_Max_Temp_C', T.Properties.VariableNames)
    T.Avg_Max_Temp_C = T.Avg_Temp_C + 5;
end
if ~ismember('Avg_Min_Temp_C', T.Properties.VariableNames)
    T.Avg_Min_Temp_C = T.Avg_Temp_C - 5;
end

districts = cellstr(unique(T.District,'stable'));
nD = numel(districts);
fprintf('Found %d districts:\n', nD); disp(districts);

%% ---------------- Stage A: exogenous drivers ----------------
futureDates = (START_FORECAST : calmonths(1) : END_FORECAST).';
nF = numel(futureDates);

driversF = table();
driversF.Date  = repmat(futureDates, nD, 1);
driversF.Year  = year(driversF.Date);
driversF.Month = month(driversF.Date);
driversF.District = cell(height(driversF),1);

PopF_all  = zeros(nF*nD,1);
ElecF_all = zeros(nF*nD,1);

for d = 1:nD
    dn = districts{d};
    r1 = (d-1)*nF + 1; rN = d*nF;
    driversF.District(r1:rN) = {dn};

    Th = T(strcmp(T.District,dn),:);
    Th = sortrows(Th,'Date');

    % Population CAGR from recent window (max 5y, >=2018)
    idxWin = Th.Date >= datetime(max(2018, year(Th.Date(end))-5),1,1);
    cagr = local_robust_cagr(Th.Population_Total(idxWin), year(Th.Date(idxWin)));
    pop0 = Th.Population_Total(end);
    dtYears = year(futureDates) - year(Th.Date(end));
    popF = pop0 * (1 + cagr) .^ dtYears;
    popF = max(popF, pop0*(1-1e-6));          % non-decreasing
    PopF_all(r1:rN) = popF;

    % Electrification rate to cap (95%)
    cap = 95;
    eHist = Th.Electrification_Rate_percent;
    if numel(eHist) >= 3
        w = min(60, numel(eHist)-1);
        de = diff(eHist(end-w:end));
        e0 = eHist(end-w:end-1);
        rEst = mean(de ./ max(cap - e0, 1e-3), 'omitnan'); % monthly r
        if ~isfinite(rEst) || rEst <= 0, rEst = 0.005; end
    else
        rEst = 0.005;
    end
    ef = zeros(nF,1); ePrev = eHist(end);
    for k = 1:nF
        ePrev = ePrev + rEst*(cap - ePrev);
        ePrev = min(max(ePrev, 0), cap);
        ef(k) = ePrev;
    end
    ElecF_all(r1:rN) = ef;
end
driversF.Pop  = PopF_all;
driversF.Elec = ElecF_all;

%% -------- Stage B: modeling targets (Energy, LF, shares) --------
maxLag = 12;

% Historical helper series
daysH = arrayfun(@(y,m) eomday(y,m), T.Year, T.Month);
hrsH  = daysH * 24;
CDD   = max(0, T.Avg_Max_Temp_C - 18) .* daysH;
HDD   = max(0, 18 - T.Avg_Min_Temp_C) .* daysH;

LFh = 1000*T.Total_Consumption_GWh ./ max(T.Peak_Load_MW.*hrsH, 1e-9);
LFh = min(max(LFh, LF_MIN), LF_MAX);

secSumH = T.Residential_GWh + T.Commercial_GWh + T.Industrial_GWh + T.Agricultural_GWh;
epsS = 1e-4;
shR = min(max(T.Residential_GWh ./ max(secSumH,1e-9), epsS), 1-epsS);
shC = min(max(T.Commercial_GWh  ./ max(secSumH,1e-9), epsS), 1-epsS);
shI = min(max(T.Industrial_GWh  ./ max(secSumH,1e-9), epsS), 1-epsS);

T.CDD = CDD; T.HDD = HDD; T.LF_hist = LFh; T.shR = shR; T.shC = shC; T.shI = shI;

% Monthly climate means per district
climMax = zeros(nD,12);
climMin = zeros(nD,12);
for d = 1:nD
    dn = districts{d};
    Th = T(strcmp(T.District,dn),:);
    for m = 1:12
        idx = Th.Month == m;
        climMax(d,m) = mean(Th.Avg_Max_Temp_C(idx),'omitnan');
        climMin(d,m) = mean(Th.Avg_Min_Temp_C(idx),'omitnan');
    end
end

allF = table();
rmseTbl = table('Size',[0 9], 'VariableTypes', [{'cell'}, repmat({'double'},1,8)], ...
    'VariableNames', [{'District'}, {'RMSE_logE','RMSE_logitLF','RMSE_shareR','RMSE_shareC','RMSE_shareI','RMSE_Total','RMSE_Peak','MAPE_Peak_pct'}]);

for d = 1:nD
    dn = districts{d};
    fprintf('\n== District: %s ==\n', dn);
    Th = T(strcmp(T.District,dn),:);
    Th = sortrows(Th,'Date');

    [X_E,  y_E,  dates_E] = local_build_Xy(Th, maxLag, 'E');
    [X_LF, y_LF, dates_L] = local_build_Xy(Th, maxLag, 'LF');
    [X_SH, y_SH, dates_S] = local_build_Xy(Th, maxLag, 'SH');

    isValE  = dates_E >= valStart; isTrE  = ~isValE;
    isValLF = dates_L >= valStart; isTrLF = ~isValLF;
    isValS  = dates_S >= valStart; isTrS  = ~isValS;

    [X_Ez,  muE,  sgE ] = local_zscore_fit(X_E);
    [X_LFz, muLF, sgLF] = local_zscore_fit(X_LF);
    [X_SHz, muSH, sgSH] = local_zscore_fit(X_SH);

    % Energy model
    bestNetE = []; bestVal = inf;
    for h = hiddenGrid
        netE = local_fit_regressor(X_Ez, y_E, h, trainerOrder, TIME_CAP_S, find(isTrE), find(isValE));
        yhat = netE(X_Ez(isValE,:)')';
        rmse = sqrt(mean((yhat - y_E(isValE)).^2));
        fprintf('  Energy: hidden=%2d  val RMSE(logE)=%.4f\n', h, rmse);
        if rmse < bestVal, bestVal = rmse; bestNetE = netE; end
    end

    % Load factor model
    bestNetLF = []; bestValLF = inf;
    for h = hiddenGrid
        netLF = local_fit_regressor(X_LFz, y_LF, h, trainerOrder, TIME_CAP_S, find(isTrLF), find(isValLF));
        yhat = netLF(X_LFz(isValLF,:)')';
        rmse = sqrt(mean((yhat - y_LF(isValLF)).^2));
        fprintf('  LF    : hidden=%2d  val RMSE(logitLF)=%.4f\n', h, rmse);
        if rmse < bestValLF, bestValLF = rmse; bestNetLF = netLF; end
    end

    % Sector share model (3 outputs)
    bestNetSH = []; bestValSH = inf;
    for h = hiddenGrid
        netSH = local_fit_regressor(X_SHz, y_SH, h, trainerOrder, TIME_CAP_S, find(isTrS), find(isValS));
        yhat = netSH(X_SHz(isValS,:)')';
        rmse = sqrt(mean(mean((yhat - y_SH(isValS,:)).^2,2)));
        fprintf('  Share : hidden=%2d  val RMSE(avg logits)=%.4f\n', h, rmse);
        if rmse < bestValSH, bestValSH = rmse; bestNetSH = netSH; end
    end

    % RMSE on natural scales (for info)
    yhatE = bestNetE(X_Ez(isValE,:)')';
    rmSE  = sqrt(mean((exp(yhatE) - exp(y_E(isValE))).^2));
    yhatLF = 1./(1 + exp(-bestNetLF(X_LFz(isValLF,:)')'));
    hrsV  = arrayfun(@(yy,mm) eomday(yy,mm)*24, year(dates_L(isValLF)), month(dates_L(isValLF)));
    yhatPk = (exp(yhatE)*1000) ./ max(yhatLF.*hrsV,1e-9);   % corrected: predicted energy
    pkTrue = Th.Peak_Load_MW(ismember(Th.Date, dates_L(isValLF)));
    rmPk   = sqrt(mean((yhatPk - pkTrue).^2));
    mapePk = 100*mean(abs(yhatPk - pkTrue)./pkTrue);

    rmseTbl = [rmseTbl; {dn, bestVal, bestValLF, bestValSH, bestValSH, bestValSH, rmSE, rmPk, mapePk}]; %#ok<AGROW>

    % -------- Forecast (2026–2055) --------
    Fd = driversF(strcmp(driversF.District,dn),:);
    daysF = arrayfun(@(yy,mm) eomday(yy,mm), Fd.Year, Fd.Month);
    CDDf = max(0, climMax(d, Fd.Month)'-18) .* daysF;
    HDDf = max(0, 18 - climMin(d, Fd.Month)') .* daysF;
    sinF = sin(2*pi*Fd.Month/12); cosF = cos(2*pi*Fd.Month/12);
    trendF = (Fd.Year - min(T.Year));

    E_hist = Th.Total_Consumption_GWh;
    lagVec = flipud(E_hist(end-11:end));

    Ef  = zeros(nF,1); LFf = zeros(nF,1); MWf = zeros(nF,1);
    Rf  = zeros(nF,1); Cf  = zeros(nF,1); If  = zeros(nF,1); Af = zeros(nF,1);

    for t = 1:nF
        lagBlock = lagVec.'; % 1x12
        xBase = [lagBlock, CDDf(t), HDDf(t), sinF(t), cosF(t), trendF(t), Fd.Pop(t), Fd.Elec(t)];

        xE  = local_zscore_apply(xBase, muE,  sgE);
        xLF = local_zscore_apply(xBase, muLF, sgLF);
        xSH = local_zscore_apply(xBase, muSH, sgSH);

        yE_hat  = bestNetE(xE')';      % log(E)
        yLF_hat = bestNetLF(xLF')';    % logit(LF)
        ySH_hat = bestNetSH(xSH')';    % logits [R C I]

        Ehat  = max(exp(yE_hat), 1e-6);
        LFhat = min(max(1./(1 + exp(-yLF_hat)), LF_MIN), LF_MAX);

        r = 1./(1 + exp(-ySH_hat(1)));
        c = 1./(1 + exp(-ySH_hat(2)));
        i = 1./(1 + exp(-ySH_hat(3)));
        Ssum = r + c + i;
        r = r / Ssum; c = c / Ssum; i = i / Ssum;
        a = max(1 - (r + c + i), 1e-6);

        hrs = daysF(t)*24;
        MW  = (Ehat*1000) / max(LFhat*hrs, 1e-9);

        Ef(t)=Ehat; LFf(t)=LFhat; MWf(t)=MW;
        Rf(t)=Ehat*r; Cf(t)=Ehat*c; If(t)=Ehat*i; Af(t)=Ehat*a;

        lagVec = [Ehat; lagVec(1:11)];
    end

    % Smoothing and guardrails
    Ef  = local_movmed1d(Ef, 3);   MWf = local_movmed1d(MWf, 3);
    Rf  = local_movmed1d(Rf, 3);   Cf  = local_movmed1d(Cf, 3);
    If  = local_movmed1d(If, 3);   Af  = local_movmed1d(Af, 3);

    Ef  = local_enforce_yoy_monotone_cap(futureDates, Ef,  YOY_CAP_EN);
    MWf = local_enforce_yoy_monotone_cap(futureDates, MWf, YOY_CAP_PK);

    secSum = Rf + Cf + If + Af;
    scale  = Ef ./ max(secSum, 1e-9);
    Rf = Rf .* scale; Cf = Cf .* scale; If = If .* scale; Af = Af .* scale;

    F = table();
    F.Year  = year(futureDates); F.Month = month(futureDates);
    F.State = repmat({'River Nile'}, nF,1);
    F.District = repmat({dn}, nF,1);
    F.Total_Consumption_GWh = Ef;
    F.Peak_Load_MW          = MWf;
    F.Residential_GWh       = Rf;
    F.Commercial_GWh        = Cf;
    F.Industrial_GWh        = If;
    F.Agricultural_GWh      = Af;
    F.Population_Total      = Fd.Pop;
    F.Electrification_Rate_percent = Fd.Elec;
    F.Peak_Hour_Local       = repmat(18, nF,1);
    F.Peak_Apparent_MVA     = F.Peak_Load_MW ./ PF_REF;
    F.Peak_Reactive_MVAR    = F.Peak_Load_MW .* TANPHI_REF;

    allF = [allF; F]; %#ok<AGROW>
end

%% ---------------- State aggregate + LF clamp pushdown ----------------
G = findgroups(allF.Year, allF.Month);
S = table();
S.Year  = splitapply(@(x)x(1), allF.Year,  G);
S.Month = splitapply(@(x)x(1), allF.Month, G);
S.State = repmat({'River Nile'}, height(S),1);
S.District = repmat({'STATE_AGGREGATE'}, height(S),1);

sumVars = {'Total_Consumption_GWh','Peak_Load_MW','Residential_GWh','Commercial_GWh', ...
           'Industrial_GWh','Agricultural_GWh','Population_Total'};
for j = 1:numel(sumVars)
    S.(sumVars{j}) = splitapply(@sum, allF.(sumVars{j}), G);
end
num = splitapply(@sum, allF.Electrification_Rate_percent .* allF.Population_Total, G);
den = splitapply(@sum, allF.Population_Total, G);
S.Electrification_Rate_percent = num ./ max(den,1e-9);
S.Peak_Hour_Local = repmat(18, height(S),1);
S.Peak_Apparent_MVA  = S.Peak_Load_MW ./ PF_REF;
S.Peak_Reactive_MVAR = S.Peak_Load_MW .* TANPHI_REF;

hrsS = arrayfun(@(y,m) eomday(y,m)*24, S.Year, S.Month);
LFs  = 1000*S.Total_Consumption_GWh ./ max(S.Peak_Load_MW.*hrsS, 1e-9);
low  = LFs < LF_MIN; high = LFs > LF_MAX;
S.Peak_Load_MW(low)  = (1000*S.Total_Consumption_GWh(low))./(LF_MIN*hrsS(low));
S.Peak_Load_MW(high) = (1000*S.Total_Consumption_GWh(high))./(LF_MAX*hrsS(high));
S.Peak_Apparent_MVA  = S.Peak_Load_MW ./ PF_REF;
S.Peak_Reactive_MVAR = S.Peak_Load_MW .* TANPHI_REF;

% Push state MW adjustment back to districts (monthwise proportional)
for ii = 1:height(S)
    y = S.Year(ii); m = S.Month(ii);
    sel = allF.Year==y & allF.Month==m;
    sumBefore = sum(allF.Peak_Load_MW(sel));
    if sumBefore > 0
        allF.Peak_Load_MW(sel) = allF.Peak_Load_MW(sel) * (S.Peak_Load_MW(ii)/sumBefore);
        allF.Peak_Apparent_MVA(sel)  = allF.Peak_Load_MW(sel) ./ PF_REF;
        allF.Peak_Reactive_MVAR(sel) = allF.Peak_Load_MW(sel) .* TANPHI_REF;
    end
end

%% ---------------- Save tables ----------------
writetable(allF, 'river_nile_all_forecasts.csv');

IR = table();
IR.Year=allF.Year; IR.Month=allF.Month; IR.State=allF.State; IR.District=allF.District;
hrsD = arrayfun(@(y,m) eomday(y,m)*24, allF.Year, allF.Month);
LFd  = 1000*allF.Total_Consumption_GWh ./ max(allF.Peak_Load_MW.*hrsD,1e-9);
IR.LoadFactor = LFd;
IR.Flag_LF_Outside_Band = (LFd<LF_MIN)|(LFd>LF_MAX);
secSum = allF.Residential_GWh + allF.Commercial_GWh + allF.Industrial_GWh + allF.Agricultural_GWh;
IR.SectorSum_vs_Total_pct = 100*abs(secSum - allF.Total_Consumption_GWh)./max(allF.Total_Consumption_GWh,1e-9);
IR.Flag_SectorSum_TooFar = IR.SectorSum_vs_Total_pct>7;
writetable(IR, 'river_nile_integrity_report.csv');

writetable(rmseTbl, 'river_nile_validation_rmse.csv');

% Try XLSX (if Excel available); else per-district CSVs
excelFile = 'river_nile_forecasts.xlsx';
try
    if exist(excelFile,'file'), delete(excelFile); end
    for d = 1:nD
        dn = districts{d};
        sheetName = matlab.lang.makeValidName(dn);
        sheetName = sheetName(1:min(31,end));
        writetable(allF(strcmp(allF.District,dn),:), excelFile, 'Sheet', sheetName);
    end
    writetable(S, excelFile, 'Sheet', 'STATE_AGGREGATE');
catch ME
    warning('XLSX write failed (%s).\nWriting per-district CSVs instead.', ME.message);
    for d = 1:nD
        dn = districts{d};
        fn = [matlab.lang.makeValidName(dn) '_forecast_2026_2055.csv'];
        writetable(allF(strcmp(allF.District,dn),:), fn);
    end
    writetable(S, 'STATE_AGGREGATE_forecast_2026_2055.csv');
end

%% ---------------- Charts (saved as PNGs) ----------------
cols = lines(max(7,nD+1));

% ---- Build state history (Sh) and align with S before concat ----
Gh = findgroups(T.Year, T.Month);
Sh = table();
Sh.Year  = splitapply(@(x)x(1), T.Year, Gh);
Sh.Month = splitapply(@(x)x(1), T.Month, Gh);
Sh.State    = repmat({'River Nile'}, height(Sh),1);
Sh.District = repmat({'STATE_AGGREGATE'}, height(Sh),1);
sumH = @(v) splitapply(@sum, v, Gh);
Sh.Total_Consumption_GWh = sumH(T.Total_Consumption_GWh);
Sh.Peak_Load_MW          = sumH(T.Peak_Load_MW);
Sh.Residential_GWh       = sumH(T.Residential_GWh);
Sh.Commercial_GWh        = sumH(T.Commercial_GWh);
Sh.Industrial_GWh        = sumH(T.Industrial_GWh);
Sh.Agricultural_GWh      = sumH(T.Agricultural_GWh);
Sh.Population_Total      = sumH(T.Population_Total);
numH = sumH(T.Electrification_Rate_percent.*T.Population_Total);
denH = sumH(T.Population_Total);
Sh.Electrification_Rate_percent = numH./max(denH,1e-9);
% Add missing state columns to match S:
Sh.Peak_Hour_Local    = repmat(18, height(Sh), 1);
Sh.Peak_Apparent_MVA  = Sh.Peak_Load_MW ./ PF_REF;
Sh.Peak_Reactive_MVAR = Sh.Peak_Load_MW .* TANPHI_REF;
% Reorder columns of Sh to match S exactly:
vS = S.Properties.VariableNames;
for k = 1:numel(vS)
    if ~ismember(vS{k}, Sh.Properties.VariableNames)
        % Add any truly missing as NaN or default
        if contains(vS{k}, 'State') || contains(vS{k}, 'District')
            Sh.(vS{k}) = repmat({''}, height(Sh),1);
        else
            Sh.(vS{k}) = nan(height(Sh),1);
        end
    end
end
Sh = Sh(:, vS);  % align order
% Now safe to concatenate:
stateFull = [Sh; S];
ts = stateFull.Year + (stateFull.Month-0.5)/12;

% Peak plot
fig = figure('Visible', ternary(SHOW_FIGS,'on','off'), 'Color','w', ...
    'Name','Peak MW (2005-2055)', 'Position',[100 80 1100 520]); hold on; grid on;
for d = 1:nD
    Dd = [T(strcmp(T.District,districts{d}),{'Year','Month','Peak_Load_MW'}); ...
          allF(strcmp(allF.District,districts{d}),{'Year','Month','Peak_Load_MW'})];
    tt = Dd.Year + (Dd.Month-0.5)/12;
    plot(tt, Dd.Peak_Load_MW, 'Color', cols(d,:), 'LineWidth', baseLW);
end
plot(ts, stateFull.Peak_Load_MW,'k','LineWidth',stateLW);
xlabel('Year'); ylabel('Peak (MW)');
title('River Nile - Peak Load by District and State (2005-2055)');
legend([districts; {'STATE_AGGREGATE'}],'Location','eastoutside'); set(gca,'FontSize',fsAxis); hold off;
if SAVE_PNG, local_save_png(fig, fullfile(OUT_DIR,'peak_2005_2055.png')); end

% Total consumption plot
fig = figure('Visible', ternary(SHOW_FIGS,'on','off'), 'Color','w', ...
    'Name','Total GWh (2005-2055)', 'Position',[120 100 1100 520]); hold on; grid on;
for d = 1:nD
    Dd = [T(strcmp(T.District,districts{d}),{'Year','Month','Total_Consumption_GWh'}); ...
          allF(strcmp(allF.District,districts{d}),{'Year','Month','Total_Consumption_GWh'})];
    tt = Dd.Year + (Dd.Month-0.5)/12;
    plot(tt, Dd.Total_Consumption_GWh, 'Color', cols(d,:), 'LineWidth', baseLW);
end
plot(ts, stateFull.Total_Consumption_GWh,'k','LineWidth',stateLW);
xlabel('Year'); ylabel('Energy (GWh)');
title('River Nile - Total Consumption (2005-2055)');
legend([districts; {'STATE_AGGREGATE'}],'Location','eastoutside'); set(gca,'FontSize',fsAxis); hold off;
if SAVE_PNG, local_save_png(fig, fullfile(OUT_DIR,'total_gwh_2005_2055.png')); end

% Electrification plot
fig = figure('Visible', ternary(SHOW_FIGS,'on','off'), 'Color','w', ...
    'Name','Electrification (2005-2055)', 'Position',[140 120 1100 520]); hold on; grid on;
for d = 1:nD
    Dd = [T(strcmp(T.District,districts{d}),{'Year','Month','Electrification_Rate_percent'}); ...
          allF(strcmp(allF.District,districts{d}),{'Year','Month','Electrification_Rate_percent'})];
    tt = Dd.Year + (Dd.Month-0.5)/12;
    plot(tt, Dd.Electrification_Rate_percent, 'Color', cols(d,:), 'LineWidth', baseLW);
end
plot(ts, stateFull.Electrification_Rate_percent,'k','LineWidth',stateLW);
xlabel('Year'); ylabel('Electrification (%)');
title('River Nile - Electrification (2005-2055)');
legend([districts; {'STATE_AGGREGATE'}],'Location','eastoutside'); set(gca,'FontSize',fsAxis); hold off;
if SAVE_PNG, local_save_png(fig, fullfile(OUT_DIR,'electrification_2005_2055.png')); end

% Population plot
fig = figure('Visible', ternary(SHOW_FIGS,'on','off'), 'Color','w', ...
    'Name','Population (2005-2055)', 'Position',[160 140 1100 520]); hold on; grid on;
for d = 1:nD
    Dd = [T(strcmp(T.District,districts{d}),{'Year','Month','Population_Total'}); ...
          allF(strcmp(allF.District,districts{d}),{'Year','Month','Population_Total'})];
    tt = Dd.Year + (Dd.Month-0.5)/12;
    plot(tt, Dd.Population_Total, 'Color', cols(d,:), 'LineWidth', baseLW);
end
plot(ts, stateFull.Population_Total,'k','LineWidth',stateLW);
xlabel('Year'); ylabel('Population (persons)');
title('River Nile - Population (2005-2055)');
legend([districts; {'STATE_AGGREGATE'}],'Location','eastoutside'); set(gca,'FontSize',fsAxis); hold off;
if SAVE_PNG, local_save_png(fig, fullfile(OUT_DIR,'population_2005_2055.png')); end

disp('Done. Outputs: river_nile_all_forecasts.csv, river_nile_integrity_report.csv, river_nile_validation_rmse.csv, XLSX (if available) or per-district CSVs, and PNGs in figs/.');

%% ================== LOCAL FUNCTIONS ==================
function cagr = local_robust_cagr(y, years)
    y = y(:); years = years(:);
    y = y(isfinite(y)); years = years(1:numel(y));
    if numel(y) >= 2 && y(1) > 0
        dt = years(end) - years(1);
        if dt <= 0, cagr = 0.02; return; end
        cagr = (y(end)/y(1))^(1/dt) - 1;
        if ~isfinite(cagr), cagr = 0.02; end
        cagr = max(min(cagr, 0.06), 0.005);
    else
        cagr = 0.02;
    end
end

function [X, y, dates] = local_build_Xy(Th, maxLag, tgt)
    Th = sortrows(Th, {'Year','Month'});
    Th.Date = datetime(Th.Year,Th.Month,1);
    E = Th.Total_Consumption_GWh;

    dpm = arrayfun(@(y,m) eomday(y,m), Th.Year, Th.Month);
    hrs = dpm*24;
    CDD = max(0, Th.Avg_Max_Temp_C - 18) .* dpm;
    HDD = max(0, 18 - Th.Avg_Min_Temp_C) .* dpm;

    switch tgt
        case 'E'
            y = log(max(E, 1e-6));
        case 'LF'
            LF = 1000*E ./ max(Th.Peak_Load_MW.*hrs, 1e-6);
            LF = min(max(LF, 0.35), 0.70);
            y  = log(LF./(1-LF));
        case 'SH'
            secSum = Th.Residential_GWh + Th.Commercial_GWh + Th.Industrial_GWh + Th.Agricultural_GWh;
            epsS = 1e-4;
            r = min(max(Th.Residential_GWh./max(secSum,1e-9), epsS), 1-epsS);
            c = min(max(Th.Commercial_GWh ./max(secSum,1e-9), epsS), 1-epsS);
            i = min(max(Th.Industrial_GWh ./max(secSum,1e-9), epsS), 1-epsS);
            y = [log(r./(1-r)), log(c./(1-c)), log(i./(1-i))];
        otherwise
            error('Unknown target');
    end

    lagMat = nan(height(Th), maxLag);
    for L = 1:maxLag
        lagMat(1+L:end, L) = E(1:end-L);
    end
    trend = Th.Year - min(Th.Year);
    X = [lagMat, CDD, HDD, sin(2*pi*Th.Month/12), cos(2*pi*Th.Month/12), ...
         trend, Th.Population_Total, Th.Electrification_Rate_percent];

    valid = all(~isnan(X),2);
    X = X(valid,:); y = y(valid,:); dates = Th.Date(valid);
end

function [Xz, mu, sig] = local_zscore_fit(X)
    mu = mean(X,1,'omitnan');
    sig = std(X,0,1,'omitnan'); sig(sig==0) = 1;
    Xz = bsxfun(@rdivide, bsxfun(@minus, X, mu), sig);
end

function Xz = local_zscore_apply(X, mu, sig)
    sig(sig==0) = 1;
    Xz = bsxfun(@rdivide, bsxfun(@minus, X, mu), sig);
end

function net = local_fit_regressor(X, y, hidden, trainerOrder, TIME_CAP_S, trInd, vlInd)
    net = fitnet(hidden);
    net.performParam.regularization = 0.1;
    net.trainParam.showWindow = false;
    net.trainParam.epochs = 200;
    net.trainParam.max_fail = 6;
    net.trainParam.min_grad = 1e-6;
    net.divideFcn = 'divideind';
    allIdx = 1:size(X,1);
    net.divideParam.trainInd = trInd(:)';
    net.divideParam.valInd   = vlInd(:)';
    net.divideParam.testInd  = setdiff(allIdx, [trInd(:);vlInd(:)])';
    lastErr = '';
    for k = 1:numel(trainerOrder)
        try
            net.trainFcn = trainerOrder{k};
            net.trainParam.time = TIME_CAP_S;
            net = train(net, X', y');
            return;
        catch ME
            lastErr = ME.message;
        end
    end
    error('All trainers failed. Last error: %s', lastErr);
end

function v = local_movmed1d(v, w)
    if w <= 1, return; end
    n = numel(v); u = v; h = floor(w/2);
    for i = 1:n
        a = max(1,i-h); b = min(n,i+h);
        u(i) = median(v(a:b));
    end
    v = u;
end

function y = local_enforce_yoy_monotone_cap(dates, y, cap)
    ym = [year(dates), month(dates)];
    for m = 1:12
        sel = ym(:,2) == m;
        v = y(sel);
        for i = 2:numel(v)
            v(i) = max(v(i), v(i-1));         % monotone non-decreasing
            v(i) = min(v(i), v(i-1)*(1+cap)); % YoY cap
        end
        y(sel) = v;
    end
end

function s = ternary(cond,a,b)
    if cond, s=a; else, s=b; end
end

function local_save_png(fig, filepath)
    set(fig,'PaperPositionMode','auto');
    print(fig, filepath, '-dpng','-r300');
end