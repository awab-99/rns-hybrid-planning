"""Step 0b - Data dictionary and a clean 'core' release of the reconstructed baseline.

Classes
  identifier  : keys and labels
  core        : anchored or derived series used by the projection model (energy, peak, sectors)
  driver      : demographic / electrification series (approximate, compiled)
  climate     : state-wide monthly climatology, repeated each year (rounded long-term means)
  climate_approx : wind columns, approximate; NOT used by the load model
  placeholder : simple trends or constants carried for schema compatibility; NOT data - do not analyse
"""
import pandas as pd
import rns_config as C

D = {
 "Year": ("identifier", "-", "calendar year"), "Month": ("identifier", "-", "calendar month"),
 "State": ("identifier", "-", "River Nile"), "District": ("identifier", "-", "six districts"),
 "Latitude": ("identifier", "deg", "district centre, approximate"), "Longitude": ("identifier", "deg", "district centre, approximate"),
 "Grid_Substation_ID": ("identifier", "-", "label built from district and month (not a station code)"),
 "Total_Consumption_GWh": ("core", "GWh", "monthly energy = LF x peak x hours / 1000 (derived)"),
 "Peak_Load_MW": ("core", "MW", "district monthly peak; anchored on the 2022 state peak 368.1 MW (assumed shares and growth)"),
 "Residential_GWh": ("core", "GWh", "energy x residential share (derived; shares assumed)"),
 "Commercial_GWh": ("core", "GWh", "energy x commercial share (derived)"),
 "Industrial_GWh": ("core", "GWh", "energy x industrial share (derived)"),
 "Agricultural_GWh": ("core", "GWh", "energy x agricultural share (derived)"),
 "Population_Total": ("driver", "persons", "approximate base population grown at 2.0-2.5 %/yr by district"),
 "Population_Urban": ("driver", "persons", "fixed urban split (70 % urban districts, 40 % others)"),
 "Population_Rural": ("driver", "persons", "remainder"),
 "Population_Growth_Rate_percent": ("driver", "%", "assumed constant district growth rate"),
 "Electrification_Rate_percent": ("driver", "%", "piece-wise linear through 2005, 2023 (state about 67 %) and 2025 values"),
 "Avg_Temp_C": ("climate", "degC", "monthly mean, state-wide climatology"),
 "Avg_Max_Temp_C": ("climate", "degC", "monthly mean of daily maximum"), "Avg_Min_Temp_C": ("climate", "degC", "monthly mean of daily minimum"),
 "Precipitation_mm": ("climate", "mm/month", "climatology"), "Humidity_percent": ("climate", "%", "climatology"),
 "Sunshine_Hours": ("climate", "h/month", "climatology"),
 "Solar_Irradiance_kWh_m2": ("climate", "kWh/m2/month", "daily value x days in month"),
 "PV_Potential_kWh_m2_day": ("climate", "kWh/m2/day", "climatology"),
 "Peak_Temperature_C": ("climate", "degC", "equal to Avg_Max_Temp_C"),
 "Cooling_Degree_Days": ("climate", "degC.days", "max(0, Tmax-18) x days"), "Heating_Degree_Days": ("climate", "degC.days", "max(0, 18-Tmin) x days"),
 "Wind_Speed_10m_m_s": ("climate_approx", "m/s", "approximate monthly mean"), "Wind_Speed_50m_m_s": ("climate_approx", "m/s", "10 m value x (50/10)^(1/7)"),
 "Wind_Speed_100m_m_s": ("climate_approx", "m/s", "10 m value x (100/10)^(1/7)"), "Wind_Power_Density_W_m2": ("climate_approx", "W/m2", "0.5 rho v50^3"),
 "Wind_Potential_Class": ("climate_approx", "-", "rough class derived from power density"), "Wind_Direction_deg": ("climate_approx", "deg", "constant 30"),
 "Transmission_Losses_percent": ("placeholder", "%", "linear trend 15 -> 10 %"), "GDP_per_Capita_USD": ("placeholder", "USD", "900 x 1.02^(year-2005)"),
 "Industrial_Output_Index": ("placeholder", "index", "60 + 2 x (year-2005)"), "Agricultural_Land_km2": ("placeholder", "km2", "constant 40,000"),
 "Existing_Generation_Capacity_MW_Hydro": ("placeholder", "MW", "constant 125"), "Existing_Generation_Capacity_MW_Thermal": ("placeholder", "MW", "constant 50"),
 "Diesel_Capacity_MW": ("placeholder", "MW", "constant 30"), "Renewable_Target_MW_by2030": ("placeholder", "MW", "constant 500"),
 "Global_Fuel_Price_USD_per_barrel": ("placeholder", "USD/bbl", "sinusoid around 70"), "Drought_Frequency_events": ("placeholder", "-", "constant 0"),
 "Holidays_in_Month_count": ("placeholder", "-", "1 in July and December"), "Demand_Response_Potential_MW": ("placeholder", "MW", "3 % of peak"),
 "Industrial_Sectors_Breakdown": ("placeholder", "text", "constant label"), "Peak_Hour_Local": ("placeholder", "h", "constant 16"),
 "Sources": ("identifier", "-", "provenance tag: MODELLED"), "Notes": ("identifier", "-", "construction note"),
}
USED = {"Year", "Month", "District", "Total_Consumption_GWh", "Peak_Load_MW", "Residential_GWh", "Commercial_GWh", "Industrial_GWh",
        "Agricultural_GWh", "Avg_Max_Temp_C", "Avg_Min_Temp_C", "Population_Total", "Electrification_Rate_percent"}


def main():
    df = pd.read_csv(C.DATA_IN / "rns_reconstructed_baseline_2005_2025.csv")
    missing = [c for c in df.columns if c not in D]
    assert not missing, missing
    dd = pd.DataFrame([dict(column=c, unit=D[c][1], status_class=D[c][0], how_generated=D[c][2], used_by_projection_model=c in USED) for c in df.columns])
    (C.ROOT / "data" / "dictionary").mkdir(exist_ok=True)
    dd.to_csv(C.ROOT / "data" / "dictionary" / "rns_baseline_data_dictionary.csv", index=False)
    keep = [c for c in df.columns if D[c][0] in ("identifier", "core", "driver", "climate") and c not in ("Grid_Substation_ID",)]
    df[keep].to_csv(C.ROOT / "data" / "dictionary" / "rns_baseline_core_columns_2005_2025.csv", index=False)
    cnt = dd.status_class.value_counts().to_dict()
    pd.Series(cnt).to_csv(C.DATA_OUT / "dataset_class_counts.csv", header=["columns"])
    print(len(df.columns), cnt, "used:", dd.used_by_projection_model.sum(), "core release cols:", len(keep))


if __name__ == "__main__":
    main()
