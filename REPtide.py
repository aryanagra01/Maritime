import pandas as pd
import numpy as np
import pulp
import os

# ==============================================================================
# PART 1: CONFIGURATION & LOOKUP TABLES
# ==============================================================================

# Global Constraints
DEMAND_TARGET_DWT = 4_576_667  # Calculated Monthly Demand
CARBON_PRICE = 80.0            # USD per Tonne CO2eq
INTEREST_RATE = 0.08           # 8%
LIFESPAN = 30                  # 30 Years

# Fuel Properties (LCV in MJ/kg, Price in USD/GJ)
FUEL_PROPS = {
    'DISTILLATE FUEL': {'LCV': 42.7, 'Price': 18.0, 'Cf_CO2': 3.206, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'MGO':             {'LCV': 42.7, 'Price': 18.0, 'Cf_CO2': 3.206, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'Heavy Fuel Oil':  {'LCV': 40.2, 'Price': 13.0, 'Cf_CO2': 3.114, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'LPG (Propane)':   {'LCV': 46.3, 'Price': 16.0, 'Cf_CO2': 3.000, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'LPG (Butane)':    {'LCV': 45.7, 'Price': 16.0, 'Cf_CO2': 3.030, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'LNG':             {'LCV': 48.0, 'Price': 15.0, 'Cf_CO2': 2.750, 'Cf_CH4': 0.00000, 'Cf_N2O': 0.00011},
    'Methanol':        {'LCV': 19.9, 'Price': 25.0, 'Cf_CO2': 1.375, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'Ethanol':         {'LCV': 26.8, 'Price': 28.0, 'Cf_CO2': 1.913, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'Ammonia':         {'LCV': 18.6, 'Price': 40.0, 'Cf_CO2': 0.000, 'Cf_CH4': 0.00005, 'Cf_N2O': 0.00018},
    'Hydrogen':        {'LCV': 120.0,'Price': 50.0, 'Cf_CO2': 0.000, 'Cf_CH4': 0.00000, 'Cf_N2O': 0.00000},
}

# Ship Cost Multipliers by Fuel Type (Base = Distillate)
COST_MULTIPLIERS = {
    'DISTILLATE FUEL': 1.0, 'MGO': 1.0,
    'LPG (Propane)': 1.3, 'LPG (Butane)': 1.35,
    'LNG': 1.4, 'Methanol': 1.3, 'Ethanol': 1.2,
    'Ammonia': 1.4, 'Hydrogen': 1.5, 'Heavy Fuel Oil': 1.1
}

# Safety Score Adjustment (Risk Premium)
SAFETY_ADJ = {
    1: 0.10,  # +10%
    2: 0.05,  # +5%
    3: 0.00,  # Neutral
    4: -0.02, # -2%
    5: -0.05  # -5%
}

def get_llaf(load_percent):
    if load_percent >= 20: return 1.0
    if load_percent >= 10: return 1.25
    return 2.0 

# ==============================================================================
# PART 2: PROCESSING FUNCTIONS
# ==============================================================================

def calculate_monthly_capex(dwt, fuel_type):
    """Calculates monthly ownership cost (CAPEX)."""
    # 1. Base Price Estimation (USD per DWT)
    if dwt <= 40000: base_price = 875
    elif dwt <= 80000: base_price = 750
    else: base_price = 650
    
    # 2. Total Capital Cost (P)
    mult = COST_MULTIPLIERS.get(fuel_type, 1.0)
    P = dwt * base_price * mult
    
    # 3. Amortization
    S = 0.10 * P # Salvage
    r = INTEREST_RATE
    n = LIFESPAN
    
    CRF = (r * (1 + r)**n) / ((1 + r)**n - 1)
    annual_capex = ((P - S) * CRF) + (r * S)
    
    return annual_capex / 12.0

# ==============================================================================
# PART 3: MAIN PIPELINE
# ==============================================================================

def process_and_solve():
    dataset_file = 'vessel_movements_dataset.csv'
    
    if not os.path.exists(dataset_file):
        print(f"CRITICAL ERROR: Could not find '{dataset_file}'")
        return

    print("Loading and processing data...")
    df = pd.read_csv(dataset_file)
    
    # --- FIX 1: Convert in_port_boundary to Binary (1 or 0) ---
    # The dataset uses text like "Singapore" or "Port Hedland" for 1, and NaN for 0.
    df['in_port_boundary'] = df['in_port_boundary'].notna().astype(int)
    
    # --- FIX 2: Ensure Speed is Numeric ---
    df['speed_knots'] = pd.to_numeric(df['speed_knots'], errors='coerce').fillna(0)

    # --- FIX 3: Timestamp Formatting ---
    df['timestamp'] = pd.to_datetime(df['timestamp'], format='mixed', utc=True)
    
    df = df.sort_values(by=['vessel_id', 'timestamp'])
    
    # Calculate duration (hours)
    df['duration_h'] = df.groupby('vessel_id')['timestamp'].diff().shift(-1).dt.total_seconds().div(3600)
    df = df[df['duration_h'] < 24].copy() # Remove outliers/gaps
    
    # Identify Mode
    # Transit: Not in port (0) AND Speed >= 1
    # Maneuver: In port (1) AND Speed >= 1
    # Stationary: Speed < 1
    conditions = [
        (df['speed_knots'] < 1), 
        (df['in_port_boundary'] == 1) & (df['speed_knots'] >= 1),
        (df['in_port_boundary'] == 0) & (df['speed_knots'] >= 1)
    ]
    choices = ['Stationary', 'Maneuver', 'Transit']
    df['mode'] = np.select(conditions, choices, default='Stationary')
    
    print("Calculating fuel & emissions...")
    
    # Results Container
    results = []
    
    for _, row in df.iterrows():
        if row['mode'] == 'Stationary':
            continue
            
        ftype = row['main_engine_fuel_type']
        props = FUEL_PROPS.get(ftype, FUEL_PROPS['DISTILLATE FUEL'])
        
        # Load Factor
        max_speed = 1.066 * row['vref'] if row['vref'] > 0 else 15.0
        lf = (row['speed_knots'] / max_speed) ** 3
        
        # Clamp LF
        lf = max(0.02, min(1.0, lf))
        lf_percent = int(round(lf * 100))
        
        # Power & Consumption
        power = row['mep'] * lf
        
        # Adjusted SFC based on LCV
        sfc_adj = row['sfc_me'] * (42.7 / props['LCV'])
        
        fuel_cons = (power * sfc_adj * row['duration_h']) / 1_000_000 # Tonnes
        
        # Emissions
        llaf = get_llaf(lf_percent)
        e_co2 = fuel_cons * props['Cf_CO2'] * llaf
        e_ch4 = fuel_cons * props['Cf_CH4'] * llaf
        e_n2o = fuel_cons * props['Cf_N2O'] * llaf
        
        co2_eq = e_co2 + (e_ch4 * 28) + (e_n2o * 265)
        
        # Costs
        cost_fuel = fuel_cons * props['Price'] * props['LCV']
        cost_carbon = co2_eq * CARBON_PRICE
        
        results.append({
            'vessel_id': row['vessel_id'],
            'fuel_cons': fuel_cons,
            'co2_eq': co2_eq,
            'fuel_cost': cost_fuel,
            'carbon_cost': cost_carbon
        })
        
    # Aggregate to Ship Level
    res_df = pd.DataFrame(results)
    if res_df.empty:
        print("Error: No valid movement data found. Check if 'speed_knots' is all 0 or dates are misread.")
        return

    vessel_agg = res_df.groupby('vessel_id').sum().reset_index()
    
    # Merge Static Info
    static = df[['vessel_id', 'dwt', 'safety_score', 'main_engine_fuel_type']].drop_duplicates(subset='vessel_id')
    final = pd.merge(vessel_agg, static, on='vessel_id')
    
    # Final Costs
    final['monthly_capex'] = final.apply(lambda x: calculate_monthly_capex(x['dwt'], x['main_engine_fuel_type']), axis=1)
    
    final['op_cost'] = final['fuel_cost'] + final['carbon_cost'] + final['monthly_capex']
    final['risk_adj'] = final['safety_score'].map(SAFETY_ADJ).fillna(0)
    final['risk_premium'] = final['op_cost'] * final['risk_adj']
    final['total_cost'] = final['op_cost'] + final['risk_premium']
    
    # OPTIMIZATION
    print(f"Optimizing fleet for Demand: {DEMAND_TARGET_DWT:,.0f} DWT...")
    prob = pulp.LpProblem("FleetSelect", pulp.LpMinimize)
    
    ids = final['vessel_id'].tolist()
    x = pulp.LpVariable.dicts("x", ids, cat='Binary')
    
    # Objective
    prob += pulp.lpSum([final.loc[final['vessel_id']==i, 'total_cost'].values[0] * x[i] for i in ids])
    
    # Constraints
    # 1. Demand
    prob += pulp.lpSum([final.loc[final['vessel_id']==i, 'dwt'].values[0] * x[i] for i in ids]) >= DEMAND_TARGET_DWT
    
    # 2. Avg Safety >= 3.0
    prob += pulp.lpSum([(final.loc[final['vessel_id']==i, 'safety_score'].values[0] - 3.0) * x[i] for i in ids]) >= 0
    
    # 3. Diversity
    fts = final['main_engine_fuel_type'].unique()
    for ft in fts:
        ft_ids = final[final['main_engine_fuel_type']==ft]['vessel_id'].tolist()
        prob += pulp.lpSum([x[i] for i in ft_ids]) >= 1
        
    prob.solve()
    
    if pulp.LpStatus[prob.status] == 'Optimal':
        sel_ids = [i for i in ids if x[i].varValue == 1]
        sel_df = final[final['vessel_id'].isin(sel_ids)]
        
        print("\n=== OPTIMAL FLEET FOUND ===")
        print(f"Ships: {len(sel_df)}")
        print(f"Cost: ${sel_df['total_cost'].sum():,.2f}")
        print(f"DWT: {sel_df['dwt'].sum():,.0f}")
        print(f"Safety: {sel_df['safety_score'].mean():.2f}")
        
        sel_df.to_csv('final_solution.csv', index=False)
        print("Saved to 'final_solution.csv'")
    else:
        print("Optimization failed.")

if __name__ == "__main__":
    process_and_solve()