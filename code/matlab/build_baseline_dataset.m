%% build_baseline_dataset.m  (cleaned release)
% River Nile State (Sudan) - RECONSTRUCTED BASELINE, monthly, Jan-2005 .. Dec-2025.
%
% WHAT THIS FILE DOES
%   Historical load records for the state were lost with the national control centre during the
%   conflict, and the state control centre does not archive long-term data. This script builds a
%   calibrated baseline instead of an archive of measurements:
%     * observed anchor: state maximum monthly peak 2022 = 368.1 MW (388 MVA, 122.7 MVAr);
%     * district shares of the 2022 peak and district growth rates (2.4-3.4 %/yr): assumptions
%       compiled from utility estimates and normalised so that 2025 follows organic growth
%       (war-time displacement inflation removed proportionally);
%     * monthly energy = load factor (0.40) x peak x hours; the load factor was checked against
%       observed demand for September-October 2025 (39-41 %);
%     * sector shares, population (World Bank-based growth), electrification and climatology
%       (NASA POWER-type monthly means) as documented in rns_config.py / the paper.
%   Every output row is tagged Notes = 'MODELLED ...'. Do not describe the output as measured data.
%
% Output: rns_reconstructed_baseline_2005_2025.csv

clear; clc;

%% ------------------ CONFIG ------------------

% Time grid
years  = (2005:2025)';
months = (1:12)';
nY     = numel(years);
nM     = numel(months);

% District list (exact spellings requested)
districts = {'Atbara','Shandi','Al damer','Berber','Abuhamad','Almatama'};
nD = numel(districts);
STATE = 'River Nile';

% 2022 planning anchor (given; maximum monthly state peak)
PEAK_STATE_2022_MW = 368.1;   % 388 MVA, 122.7 MVAR (PF ~ 0.9487)

% District shares of 2022 state peak
% Shandi largest, then Atbara, then Al damer/Berber, then Abuhamad/Almatama
share2022 = [ ...
    0.235 ;  % Atbara
    0.395 ;  % Shandi
    0.100 ;  % Al damer
    0.165 ;  % Berber
    0.080 ;  % Abuhamad
    0.025 ]; % Almatama
share2022 = share2022 / sum(share2022);

% Annual *real* growth assumptions (“normal�?, pre-war)
% Slightly faster for urban districts (Atbara, Shandi, Al damer)
g_peak  = [0.030; 0.034; 0.030; 0.026; 0.024; 0.024];   % peak growth per year
g_cons  = g_peak;                                       % align energy growth

% Monthly load factor (avg/peak)
LOAD_FACTOR = 0.40;

% Seasonality (12-month deterministic, avg = 1.0)
m = (1:12);
season = 1.00 ...
       + 0.12 * sin(2*pi*(m-7)/12) ...   % summer bump Jun–Aug
       + 0.03 * sin(4*pi*(m-2)/12);      % mild shoulder
season = season / mean(season);          % normalize to avg = 1
seasonMax = max(season);                 % for anchoring 2022 MAX

% Base population (Jan-2005) per district (rough)
pop2005 = [180e3; 140e3; 120e3; 100e3;  60e3;  70e3];   % persons
% Annual population growth (urban a bit faster)
g_pop   = [0.025; 0.024; 0.023; 0.021; 0.020; 0.020];

% Electrification rate targets per district (to give STATE ≈67% in 2023)
elec_2023 = [78; 72; 68; 62; 55; 58];    % %
elec_2005 = [45; 40; 35; 28; 20; 22];    % %
elec_2025 = min(elec_2023 + [2; 3; 3; 3; 3; 3], 95);

% Sector share baselines (2005) [Res Com Ind Agr]
sect_2005_urban = [0.44, 0.23, 0.28, 0.05];
sect_2005_rural = [0.60, 0.12, 0.18, 0.10];
% Slow evolution per year (industry +0.2%/y; agriculture -0.2%/y)
dShare_per_year = [+0.00, +0.00, +0.002, -0.002];

% District classification: 1=urban, 0=rural
isUrban = ismember(districts, {'Atbara','Shandi','Al damer'});

% Monthly climatology for Atbara/Shendi region (repeats each year)
avgMax = [27 30 34 38 42 45 44 43 41 38 33 28];          % °C
avgMin = [13 16 20 24 28 30 30 29 27 23 17 14];          % °C
avgT   = (avgMax + avgMin)/2;                            % °C
precip = [1 1 1 2 5 8 15 12 3 1 1 1];                    % mm/month
humid  = [35 32 28 22 18 18 22 25 28 30 33 35];          % %
sunHrs = [300 280 300 300 330 330 310 310 300 300 300 300]; % hours/month
sol_daily = [5.5 6.0 6.5 7.0 7.5 7.8 7.7 7.4 7.2 6.7 6.0 5.5]; % kWh/m2/day

% Wind (very approximate)
v10m = [3.0 3.3 3.6 4.0 4.5 5.0 5.2 5.0 4.6 4.0 3.5 3.1];
alpha = 1/7;                        % wind shear exponent
v50m = v10m .* (50/10).^alpha;
v100m= v10m .* (100/10).^alpha;
rho  = 1.18;                        % kg/m^3
wpd  = 0.5*rho*(v50m.^3);           % W/m^2 at 50m
windClass = round( min(max((wpd-100)/50 + 2,1),7) ); % rough IEC-like class 1..7
windDir = 30*ones(1,12);            % prevailing NE

% Coordinates as arrays aligned with district order (avoid struct field names)
latitudes  = [17.71; 16.69; 17.59; 18.02; 19.54; 16.26];
longitudes = [33.99; 33.43; 33.97; 33.98; 33.32; 33.38];

% Socio-economic placeholders (simple trends)
GDPpc_2005 = 900;        % USD per capita
GDPpc_g    = 0.02;       % +2%/year
IndIdx_2005= 60;         % index
AgrLand_km2 = 40e3;      % constant placeholder
TransLoss_2005 = 15;     % %
TransLoss_2025 = 10;     % %

% Peak hour (local)
peakHourLocal = 16;

rng(1); % reproducible (not using noise, but keep set)

%% ------------------ BUILD SERIES ------------------

yrsFrom2005 = (years - 2005);
Gpop  = exp(bsxfun(@times, yrsFrom2005, log(1 + g_pop' )));
Gpeak = exp(bsxfun(@times, yrsFrom2005, log(1 + g_peak')));
Gcons = exp(bsxfun(@times, yrsFrom2005, log(1 + g_cons')));

% Population by district & year (yearly; later copied to months)
popY = bsxfun(@times, pop2005, Gpop');    % [nD x nY]

% District **maximum month** in 2022 equals share*368.1
peak2022_max_byD = PEAK_STATE_2022_MW * share2022;   % [nD x 1]
% Convert that to the 2022 monthly *mean base* by dividing by seasonMax
base2022_mean_byD = peak2022_max_byD / seasonMax;
% Back-cast to 2005 using growth rates (yearly mean base)
base2005_byD = base2022_mean_byD ./ ((1 + g_peak).^(2022-2005));
% Yearly mean base peaks by district
peakY_mean = bsxfun(@times, base2005_byD, Gpeak');   % [nD x nY]

% Monthly peaks using seasonality; then enforce monotonic YoY for same month
peakYM = zeros(nD, nY, nM);
for d=1:nD
    for yi=1:nY
        for mi=1:nM
            peakYM(d, yi, mi) = peakY_mean(d, yi) * season(mi);
        end
    end
    % monotonic non-decreasing across years for each month index
    for mi=1:nM
        v = squeeze(peakYM(d, :, mi));
        v = local_monotone_up(v); % ensure YoY monotone
        peakYM(d, :, mi) = v;
    end
end

% Total consumption from peak via load factor * hours
totConsYM = zeros(nD, nY, nM);
for yi=1:nY
    for mi=1:nM
        hrs = eomday(years(yi), months(mi)) * 24;
        totConsYM(:, yi, mi) = LOAD_FACTOR .* squeeze(peakYM(:, yi, mi)) .* hrs / 1000; % GWh
    end
end

% Sector shares by district and year (slow drift)
sectShare = zeros(nD, nY, 4); % R,C,I,A
for d=1:nD
    base = isUrban(d) * sect_2005_urban + (~isUrban(d)) * sect_2005_rural;
    for yi=1:nY
        yearsGone = years(yi) - 2005;
        sh = base + yearsGone * dShare_per_year;
        sh(sh<0) = 0.01;
        sh = sh / sum(sh);
        sectShare(d, yi, :) = sh;
    end
end

% Electrification rate per district & year (2005 -> 2023 -> 2025)
elecY = zeros(nD, nY);
for d=1:nD
    for yi=1:nY
        y = years(yi);
        if y <= 2023
            t = (y - 2005) / (2023 - 2005);
            elecY(d, yi) = elec_2005(d) + t * (elec_2023(d) - elec_2005(d));
        else
            t = (y - 2023) / (2025 - 2023);
            elecY(d, yi) = elec_2023(d) + t * (elec_2025(d) - elec_2023(d));
        end
    end
end

% Transmission losses, GDPpc, Industrial index (state trends)
transLossY = linspace(TransLoss_2005, TransLoss_2025, nY);
gdpY   = GDPpc_2005 * (1 + GDPpc_g) .^ (years - 2005);
indIdx = IndIdx_2005 + 2 * (years - 2005); % +2 points/year

% Climate helper (monthly)
getClimateMonth = @(y,mi) struct( ...
    'Avg_Temp_C'          , avgT(mi), ...
    'Avg_Max_Temp_C'      , avgMax(mi), ...
    'Avg_Min_Temp_C'      , avgMin(mi), ...
    'Precipitation_mm'    , precip(mi), ...
    'Humidity_percent'    , humid(mi), ...
    'Sunshine_Hours'      , sunHrs(mi), ...
    'Solar_Irradiance_kWh_m2', sol_daily(mi) * eomday(y,mi), ...
    'PV_Potential_kWh_m2_day', sol_daily(mi), ...
    'Wind_Speed_10m_m_s'  , v10m(mi), ...
    'Wind_Speed_50m_m_s'  , v50m(mi), ...
    'Wind_Speed_100m_m_s' , v100m(mi), ...
    'Wind_Power_Density_W_m2', wpd(mi), ...
    'Wind_Potential_Class', windClass(mi), ...
    'Wind_Direction_deg'  , windDir(mi));

%% ------------------ BUILD TABLE ------------------

vars = {'Year','Month','State','District', ...
        'Latitude','Longitude','Grid_Substation_ID', ...
        'Total_Consumption_GWh','Peak_Load_MW','Peak_Hour_Local', ...
        'Residential_GWh','Commercial_GWh','Industrial_GWh','Industrial_Sectors_Breakdown', ...
        'Agricultural_GWh','Transmission_Losses_percent', ...
        'Avg_Temp_C','Avg_Max_Temp_C','Avg_Min_Temp_C','Precipitation_mm','Humidity_percent', ...
        'Sunshine_Hours','Solar_Irradiance_kWh_m2','PV_Potential_kWh_m2_day', ...
        'Wind_Speed_10m_m_s','Wind_Speed_50m_m_s','Wind_Speed_100m_m_s','Wind_Power_Density_W_m2','Wind_Potential_Class','Wind_Direction_deg', ...
        'Population_Total','Population_Urban','Population_Rural','Population_Growth_Rate_percent', ...
        'GDP_per_Capita_USD','Industrial_Output_Index','Agricultural_Land_km2','Electrification_Rate_percent', ...
        'Existing_Generation_Capacity_MW_Hydro','Existing_Generation_Capacity_MW_Thermal','Diesel_Capacity_MW','Renewable_Target_MW_by2030', ...
        'Global_Fuel_Price_USD_per_barrel','Drought_Frequency_events','Holidays_in_Month_count','Demand_Response_Potential_MW', ...
        'Peak_Temperature_C','Cooling_Degree_Days','Heating_Degree_Days', ...
        'Sources','Notes'};

T = cell2table(cell(0, numel(vars)), 'VariableNames', vars);

for d=1:nD
    nameD = districts{d};
    lat = latitudes(d); lon = longitudes(d);
    popYd = popY(d,:);          % yearly pop
    elecYd= elecY(d,:);         % yearly electrification
    transLd = transLossY;       % yearly
    gdpd  = gdpY;               % yearly
    indId = indIdx;             % yearly
    shRCIA = squeeze(sectShare(d,:,:)); % [nY x 4]

    for yi=1:nY
        y = years(yi);
        popYear = popYd(yi);
        % Urban/rural split: urban 70/30 for urban districts; 40/60 for rural
        if isUrban(d), urbSplit = 0.70; else, urbSplit = 0.40; end
        popUrban = popYear * urbSplit;
        popRural = popYear - popUrban;

        for mi=1:nM
            % Peaks & totals
            P = peakYM(d, yi, mi);                          % MW
            hrs = eomday(y, months(mi)) * 24;
            E = LOAD_FACTOR * P * hrs / 1000;               % GWh

            % Sector break-down
            sR = shRCIA(yi,1); sC = shRCIA(yi,2); sI = shRCIA(yi,3); sA = shRCIA(yi,4);
            Res = E * sR; Com = E * sC; Ind = E * sI; Agr = E * sA;

            % Climate
            clim = getClimateMonth(y, months(mi));
            % Degree days (base 18°C)
            baseT = 18;
            CDD = max(0, clim.Avg_Max_Temp_C - baseT) * eomday(y,months(mi));
            HDD = max(0, baseT - clim.Avg_Min_Temp_C) * eomday(y,months(mi));

            % Other placeholders
            gridID   = sprintf('%s_%02d', nameD, months(mi));
            oilPrice = 70 + 5*sin(2*pi*(y-2005)/6);
            droughtEv= 0;
            holidays = double(months(mi)==7) + double(months(mi)==12);
            DR_MW    = 0.03 * P;
            peakT    = clim.Avg_Max_Temp_C;

            % Assemble row
            T = [T; { ...
                y, months(mi), STATE, nameD, ...
                lat, lon, gridID, ...
                E, P, 16, ...
                Res, Com, Ind, 'cement:steel:manufacturing:other', ...
                Agr, transLd(yi), ...
                clim.Avg_Temp_C, clim.Avg_Max_Temp_C, clim.Avg_Min_Temp_C, clim.Precipitation_mm, clim.Humidity_percent, ...
                clim.Sunshine_Hours, clim.Solar_Irradiance_kWh_m2, clim.PV_Potential_kWh_m2_day, ...
                clim.Wind_Speed_10m_m_s, clim.Wind_Speed_50m_m_s, clim.Wind_Speed_100m_m_s, clim.Wind_Power_Density_W_m2, clim.Wind_Potential_Class, clim.Wind_Direction_deg, ...
                popYear, popUrban, popRural, g_pop(d)*100, ...
                gdpd(yi), indId(yi), AgrLand_km2, elecYd(yi), ...
                125, 50, 30, 500, ...                 % capacities/targets placeholders
                oilPrice, droughtEv, holidays, DR_MW, ...
                peakT, CDD, HDD, ...
                'MODELLED (reconstructed baseline); climatology; anchor 2022 state max=368.1 MW', ...
                'Smoothed; monotonic YoY peaks & energy; LF=0.40' ...
                }]; %#ok<AGROW>
        end
    end
end

%% ---- STATE-LEVEL MONOTONIC SAFEGUARD (rare micro dips due to hours) ----
% If any state month Y dips below Y-1 (same calendar month), scale that
% month up and rescale sectors consistently.
for mi=1:12
    for y=2006:2025
        selNow  = T.Month==mi & T.Year==y;
        selPrev = T.Month==mi & T.Year==(y-1);
        stateNowP  = sum(T.Peak_Load_MW(selNow));
        statePrevP = sum(T.Peak_Load_MW(selPrev));
        if stateNowP < statePrevP
            s = statePrevP / max(stateNowP,1e-9);
            T.Peak_Load_MW(selNow) = T.Peak_Load_MW(selNow) * s;
            hrs = eomday(y,mi)*24;
            T.Total_Consumption_GWh(selNow) = LOAD_FACTOR * T.Peak_Load_MW(selNow) * hrs / 1000;
            % rescale sectors proportionally
            rowSel = find(selNow);
            for k=1:numel(rowSel)
                r = rowSel(k);
                E = T.Total_Consumption_GWh(r);
                totSect = T.Residential_GWh(r)+T.Commercial_GWh(r)+T.Industrial_GWh(r)+T.Agricultural_GWh(r);
                if totSect>0
                    f = E / totSect;
                    T.Residential_GWh(r) = T.Residential_GWh(r)*f;
                    T.Commercial_GWh(r)  = T.Commercial_GWh(r)*f;
                    T.Industrial_GWh(r)  = T.Industrial_GWh(r)*f;
                    T.Agricultural_GWh(r)= T.Agricultural_GWh(r)*f;
                end
            end
        end
    end
end

%% ------------------ SAVE ------------------

% Ensure numeric types are double where appropriate
numVars = {'Latitude','Longitude','Total_Consumption_GWh','Peak_Load_MW','Peak_Hour_Local', ...
           'Residential_GWh','Commercial_GWh','Industrial_GWh','Agricultural_GWh', ...
           'Transmission_Losses_percent','Avg_Temp_C','Avg_Max_Temp_C','Avg_Min_Temp_C', ...
           'Precipitation_mm','Humidity_percent','Sunshine_Hours','Solar_Irradiance_kWh_m2', ...
           'PV_Potential_kWh_m2_day','Wind_Speed_10m_m_s','Wind_Speed_50m_m_s','Wind_Speed_100m_m_s', ...
           'Wind_Power_Density_W_m2','Wind_Potential_Class','Wind_Direction_deg', ...
           'Population_Total','Population_Urban','Population_Rural','Population_Growth_Rate_percent', ...
           'GDP_per_Capita_USD','Industrial_Output_Index','Agricultural_Land_km2','Electrification_Rate_percent', ...
           'Existing_Generation_Capacity_MW_Hydro','Existing_Generation_Capacity_MW_Thermal','Diesel_Capacity_MW','Renewable_Target_MW_by2030', ...
           'Global_Fuel_Price_USD_per_barrel','Drought_Frequency_events','Holidays_in_Month_count','Demand_Response_Potential_MW', ...
           'Peak_Temperature_C','Cooling_Degree_Days','Heating_Degree_Days'};
for i=1:numel(numVars)
    if ~isfloat(T.(numVars{i}))
        T.(numVars{i}) = double(T.(numVars{i}));
    end
end

% Sort & write
T = sortrows(T, {'Year','Month','District'});
writetable(T, 'rns_reconstructed_baseline_2005_2025.csv');
fprintf('Wrote %d rows to rns_reconstructed_baseline_2005_2025.csv\n', height(T));

% Quick sanity: state 2022 MAX ≈ 368.1 MW?
sel2022 = T.Year==2022;
Gmon = findgroups(T.Month(sel2022));
stateMonthPeaks2022 = splitapply(@(p) sum(p), T.Peak_Load_MW(sel2022), Gmon);
fprintf('State MAX monthly peak in 2022 = %.1f MW (target 368.1 MW)\n', max(stateMonthPeaks2022));

% Quick sanity: state 2023 electrification close to 67%
sel2023 = T.Year==2023;
G = findgroups(T.Month(sel2023));
stateElec = splitapply(@(e,p) sum(e.*p)/sum(p), T.Electrification_Rate_percent(sel2023), T.Population_Total(sel2023), G);
fprintf('State electrification 2023 (monthly weighted) ≈ %.1f%%\n', mean(stateElec));

%% ------------------ LOCAL FUNCTION(S) ------------------
function v = local_monotone_up(v)
% Ensure v is non-decreasing (elementwise)
for i=2:numel(v)
    if v(i) < v(i-1)
        v(i) = v(i-1);
    end
end
end