"""
Maritime Hackathon 2026 - Smart Fleet Selection
Calculates optimal fleet for bunker fuel transport Singapore to Australia West coast
"""

import pandas as pd
import numpy as np
from pathlib import Path

# ============ CONFIGURATION ============
BASE_DIR = Path(__file__).parent
VOYAGE_DISTANCE_NM = 2400  # Singapore to Perth/Fremantle (~2108 nm straight + routing)
HOURS_PER_MONTH = 30 * 24  # Simplified
ME_LOAD_FACTOR = 0.75      # Main engine load at design speed
AE_LOAD_FACTOR = 0.20      # Auxiliary engine load at sea
AB_LOAD_FACTOR = 0.10      # Aux boiler (minimal at sea)
CARGO_DEMAND_TONNES = 54_920_000 / 12  # MPA 2024 bunker sales / 12 months
CRF_RATE = 0.06            # Annual discount/depreciation rate
SHIP_LIFE_YEARS = 30

# ============ LOAD DATA ============
def load_calculation_factors():
    """Load all factors from Excel."""
    xl = pd.ExcelFile(BASE_DIR / 'calculation_factors.xlsx')
    
    cf = pd.read_excel(xl, sheet_name='Cf').dropna(subset=['Fuel Type'])
    cf_dict = cf.set_index('Fuel Type').to_dict('index')
    
    fuel_cost = pd.read_excel(xl, sheet_name='Fuel cost').dropna(subset=['Fuel Type'])
    fuel_cost_dict = fuel_cost.set_index('Fuel Type')['Cost per GJ (USD)'].to_dict()
    
    carbon_df = pd.read_excel(xl, sheet_name='Cost of Carbon')
    carbon_price = float(carbon_df.iloc[0, 1])  # 80 USD/tonne
    
    ship_cost = pd.read_excel(xl, sheet_name='Cost of ship')
    # Parse ship cost: row 2 has Distillate base, rows 4-10 have multipliers
    base_costs = {
        (10_000, 40_000): 35e6,
        (40_000, 55_000): 53e6,
        (55_000, 80_000): 80e6,
        (80_000, 120_000): 78e6,
        (120_000, 1e9): 90e6
    }
    multipliers = {
        'LPG (Propane)': 1.3, 'LPG (Butane)': 1.35, 'LNG': 1.4,
        'Methanol': 1.3, 'Ethanol': 1.2, 'Ammonia': 1.4, 'Hydrogen': 1.1
    }
    
    safety_df = pd.read_excel(xl, sheet_name='Safety score adjustment')
    safety_df = safety_df[safety_df['Safety score'].apply(lambda x: x in [1, 2, 3, 4, 5] or x in [1.0, 2.0, 3.0, 4.0, 5.0])]
    safety_adj = safety_df.set_index('Safety score')['Adjustment rate (%)'].astype(float).to_dict()
    
    return cf_dict, fuel_cost_dict, carbon_price, base_costs, multipliers, safety_adj


def normalize_fuel_type(ft):
    """Map vessel fuel type to Excel format."""
    if pd.isna(ft): return 'Distillate fuel'
    ft = str(ft).strip()
    if 'DISTILLATE' in ft.upper() or 'LFO' in ft.upper() or 'HFO' in ft.upper():
        return 'Distillate fuel'
    return ft


def get_fuel_price(fuel_type, fuel_cost_dict):
    """Get fuel price in USD/GJ."""
    ft = normalize_fuel_type(fuel_type)
    return fuel_cost_dict.get(ft, fuel_cost_dict.get('Distillate fuel', 13.0))


def get_emission_factors(fuel_type, cf_dict):
    """Get CO2, CH4, N2O emission factors (tonne per tonne fuel)."""
    ft = normalize_fuel_type(fuel_type)
    row = cf_dict.get(ft, cf_dict.get('Distillate fuel', cf_dict['Distillate fuel']))
    return row['Cf_CO2'], row['Cf_CH4'], row['Cf_N2O']


def get_lcv(fuel_type, cf_dict):
    """Get Lower Calorific Value in MJ/kg."""
    ft = normalize_fuel_type(fuel_type)
    row = cf_dict.get(ft, cf_dict.get('Distillate fuel', cf_dict['Distillate fuel']))
    return row['LCV (MJ/kg)']


def get_ship_capex(dwt, main_engine_fuel_type, base_costs, multipliers):
    """Get ship CAPEX in USD."""
    base = None
    for (lo, hi), cost in base_costs.items():
        if lo <= dwt < hi:
            base = cost
            break
    if base is None:
        base = 90e6  # Default for large ships
    mult = multipliers.get(normalize_fuel_type(main_engine_fuel_type), 1.0)
    if mult == 1.0 and 'Distillate' not in str(main_engine_fuel_type):
        mult = multipliers.get(main_engine_fuel_type, 1.0)
    return base * mult


def calculate_ship_costs(vessel, cf_dict, fuel_cost_dict, carbon_price, 
                         base_costs, multipliers, safety_adj):
    """
    Calculate total monthly cost for one ship doing one Singapore->Australia voyage.
    Each ship does ONE trip (no return). Cost is amortized to equivalent monthly.
    """
    dwt = float(vessel['dwt'])
    mep = float(vessel['mep'])      # kW
    vref = float(vessel['vref'])    # knots
    sfc_me = float(vessel['sfc_me'])   # g/kWh
    sfc_ae = float(vessel['sfc_ae'])
    sfc_ab = float(vessel['sfc_ab'])
    ael = float(vessel['ael'])      # kW
    abl = float(vessel['abl'])      # kW
    safety = int(vessel['safety_score'])
    me_fuel_type = vessel['main_engine_fuel_type']
    ae_fuel_type = vessel['aux_engine_fuel_type']
    ab_fuel_type = vessel['boil_engine_fuel_type']
    
    # Voyage time (hours) at design speed
    voyage_hours = VOYAGE_DISTANCE_NM / vref if vref > 0 else 168  # 7 days default
    
    # Fuel consumption (kg) - SFOC in g/kWh, power in kW, time in h -> kg
    fuel_me_kg = mep * ME_LOAD_FACTOR * voyage_hours * sfc_me / 1000
    fuel_ae_kg = ael * AE_LOAD_FACTOR * voyage_hours * sfc_ae / 1000
    fuel_ab_kg = abl * AB_LOAD_FACTOR * voyage_hours * sfc_ab / 1000
    
    fuel_me_tonnes = fuel_me_kg / 1000
    fuel_ae_tonnes = fuel_ae_kg / 1000
    fuel_ab_tonnes = fuel_ab_kg / 1000
    
    total_fuel_tonnes = fuel_me_tonnes + fuel_ae_tonnes + fuel_ab_tonnes
    
    # Fuel cost: energy in GJ = mass_kg * LCV_MJ_kg / 1000
    def fuel_cost_kg(kg, fuel_type):
        lcv = get_lcv(fuel_type, cf_dict)
        gj = kg * lcv / 1000
        price_gj = get_fuel_price(fuel_type, fuel_cost_dict)
        return gj * price_gj
    
    fuel_cost_usd = (fuel_cost_kg(fuel_me_kg, me_fuel_type) + 
                     fuel_cost_kg(fuel_ae_kg, ae_fuel_type) + 
                     fuel_cost_kg(fuel_ab_kg, ab_fuel_type))
    
    # Carbon cost - CO2 equivalent
    def co2e_tonnes(tonnes_fuel, fuel_type):
        cf_co2, cf_ch4, cf_n2o = get_emission_factors(fuel_type, cf_dict)
        # GWP: CH4=28, N2O=265 (CO2e)
        co2 = tonnes_fuel * cf_co2
        ch4 = tonnes_fuel * cf_ch4 * 28
        n2o = tonnes_fuel * cf_n2o * 265
        return co2 + ch4 + n2o
    
    co2e = (co2e_tonnes(fuel_me_tonnes, me_fuel_type) + 
            co2e_tonnes(fuel_ae_tonnes, ae_fuel_type) + 
            co2e_tonnes(fuel_ab_tonnes, ab_fuel_type))
    carbon_cost_usd = co2e * carbon_price
    
    # Amortized ownership (one voyage per ship - prorate to monthly equivalent)
    capex = get_ship_capex(dwt, me_fuel_type, base_costs, multipliers)
    crf = CRF_RATE * (1 + CRF_RATE)**SHIP_LIFE_YEARS / ((1 + CRF_RATE)**SHIP_LIFE_YEARS - 1)
    monthly_capex = capex * crf / 12
    # Ship does 1 voyage - assume ~2 voyages/month possible, so voyage share = 0.5
    # Actually: each ship does ONE trip only. So we allocate 1/30 of monthly cost?
    # Problem says "amortized ownership cost per month" - for fleet doing monthly ops,
    # each ship's monthly share = full monthly amortization (we're selecting fleet for monthly ops)
    ownership_cost = monthly_capex  # Full month
    
    # Risk premium (% of base cost)
    adj_pct = safety_adj.get(safety, 0) / 100
    base_operating = fuel_cost_usd + carbon_cost_usd
    risk_premium = base_operating * adj_pct  # Negative if safe (reward)
    
    total_cost = fuel_cost_usd + carbon_cost_usd + ownership_cost + risk_premium
    
    return {
        'fuel_cost': fuel_cost_usd,
        'carbon_cost': carbon_cost_usd,
        'ownership_cost': ownership_cost,
        'risk_premium': risk_premium,
        'total_cost': total_cost,
        'fuel_tonnes': total_fuel_tonnes,
        'co2e_tonnes': co2e,
        'voyage_hours': voyage_hours
    }


def optimize_fleet(vessels_df, cargo_demand, min_safety_avg=3.0):
    """
    Select fleet: minimize cost, satisfy DWT >= D, avg safety >= min_safety_avg, 
    at least one per main_engine_fuel_type.
    Uses greedy: pick best cost/DWT per fuel type first (meeting safety), then fill.
    """
    # Filter to vessels meeting safety if strict
    pool = vessels_df[vessels_df['safety_score'] >= min_safety_avg] if min_safety_avg > 3 else vessels_df
    if len(pool) < len(vessels_df['main_engine_fuel_type'].unique()):
        pool = vessels_df  # Fallback: may not satisfy avg safety
    fuel_types = pool['main_engine_fuel_type'].unique()
    
    # Must have at least one of each fuel type - pick best cost/DWT (in safety pool)
    selected_ids = set()
    for ft in fuel_types:
        candidates = pool[pool['main_engine_fuel_type'] == ft]
        if len(candidates) == 0:
            candidates = vessels_df[vessels_df['main_engine_fuel_type'] == ft]
        if len(candidates) == 0:
            continue
        best = candidates.loc[candidates['cost_per_dwt'].idxmin()]
        selected_ids.add(best['vessel_id'])
    
    selected_df = vessels_df[vessels_df['vessel_id'].isin(selected_ids)].copy()
    remaining = pool[~pool['vessel_id'].isin(selected_ids)] if len(pool) > len(selected_df) else vessels_df[~vessels_df['vessel_id'].isin(selected_ids)]
    current_dwt = selected_df['dwt'].sum()
    
    # Add more vessels (lowest cost per DWT first) until we meet demand
    if current_dwt < cargo_demand:
        remaining = remaining.sort_values('cost_per_dwt')
        for _, row in remaining.iterrows():
            if current_dwt >= cargo_demand:
                break
            if row['vessel_id'] in selected_ids:
                continue
            selected_df = pd.concat([selected_df, row.to_frame().T], ignore_index=True)
            selected_ids.add(row['vessel_id'])
            current_dwt += row['dwt']
    
    # Enforce safety: swap low-safety ships for higher-safety same fuel type
    while selected_df['safety_score'].mean() < min_safety_avg:
        low_safety = selected_df[selected_df['safety_score'] < min_safety_avg]
        if len(low_safety) == 0:
            break
        swapped = False
        for _, bad in low_safety.iterrows():
            ft = bad['main_engine_fuel_type']
            # Count how many of this fuel type we have
            same_type = selected_df[selected_df['main_engine_fuel_type'] == ft]
            if len(same_type) <= 1:
                continue  # Can't remove - need one per type
            alt = vessels_df[(vessels_df['main_engine_fuel_type'] == ft) & 
                            (vessels_df['safety_score'] > bad['safety_score']) &
                            (~vessels_df['vessel_id'].isin(selected_ids))]
            if len(alt) > 0:
                replacement = alt.loc[alt['cost_per_dwt'].idxmin()]
                selected_df = selected_df[selected_df['vessel_id'] != bad['vessel_id']]
                selected_df = pd.concat([selected_df, replacement.to_frame().T], ignore_index=True)
                selected_ids.discard(bad['vessel_id'])
                selected_ids.add(replacement['vessel_id'])
                swapped = True
                break
        if not swapped:
            break
    
    return selected_df


def main():
    print("=" * 60)
    print("Maritime Hackathon 2026 - Fleet Selection")
    print("=" * 60)
    
    # Load factors
    cf_dict, fuel_cost_dict, carbon_price, base_costs, multipliers, safety_adj = load_calculation_factors()
    print(f"\nCargo demand (D): {CARGO_DEMAND_TONNES:,.0f} tonnes/month")
    print(f"Carbon price: ${carbon_price}/tonne CO2e")
    
    # Load vessels (unique per vessel_id)
    df = pd.read_csv(BASE_DIR / 'vessel_movements_dataset.csv')
    vessels = df.groupby('vessel_id').first().reset_index()
    print(f"Unique vessels in dataset: {len(vessels)}")
    
    # Calculate costs for each vessel
    results = []
    for _, row in vessels.iterrows():
        costs = calculate_ship_costs(row, cf_dict, fuel_cost_dict, carbon_price,
                                     base_costs, multipliers, safety_adj)
        results.append({
            'vessel_id': row['vessel_id'],
            'vessel_type': row['vessel_type_new'],
            'dwt': row['dwt'],
            'safety_score': row['safety_score'],
            'main_engine_fuel_type': row['main_engine_fuel_type'],
            'total_cost': costs['total_cost'],
            'fuel_tonnes': costs['fuel_tonnes'],
            'co2e_tonnes': costs['co2e_tonnes'],
        })
    
    vessels_df = pd.DataFrame(results)
    vessels_df['cost_per_dwt'] = vessels_df['total_cost'] / vessels_df['dwt']
    
    # Optimize fleet
    fleet = optimize_fleet(vessels_df, CARGO_DEMAND_TONNES)
    
    # Recalculate totals (sum from fleet)
    total_cost = fleet['total_cost'].sum()
    total_dwt = fleet['dwt'].sum()
    total_fuel = fleet['fuel_tonnes'].sum()
    total_co2e = fleet['co2e_tonnes'].sum()
    avg_safety = fleet['safety_score'].mean()
    unique_fuel_types = fleet['main_engine_fuel_type'].nunique()
    
    # Output
    print("\n" + "=" * 60)
    print("FLEET SELECTION RESULTS")
    print("=" * 60)
    print(f"Size of fleet: {len(fleet)} ships")
    print(f"Total DWT: {total_dwt:,.0f} tonnes")
    print(f"Total cost: ${total_cost:,.2f}")
    print(f"Average fleet safety score: {avg_safety:.2f}")
    print(f"Unique main engine fuel types: {unique_fuel_types}")
    print(f"Total CO2 equivalent: {total_co2e:,.2f} tonnes")
    print(f"Total fuel consumption: {total_fuel:,.2f} tonnes")
    
    # Export fleet details
    fleet_export = fleet[['vessel_id', 'vessel_type', 'dwt', 'safety_score', 
                          'main_engine_fuel_type', 'total_cost', 'fuel_tonnes', 'co2e_tonnes']]
    fleet_export.to_csv(BASE_DIR / 'selected_fleet.csv', index=False)
    print(f"\nFleet details saved to selected_fleet.csv")
    
    # Create submission CSV
    submission = pd.read_csv(BASE_DIR / 'submission_template.csv', dtype={'Submission': object})
    updates = {
        'team_name': 'YOUR_TEAM_NAME',
        'category': 'A',
        'report_file_name': 'MaritimeHackathon2026_CasePaper_YOUR_TEAM_NAME.pdf',
        'sum_of_fleet_deadweight': round(total_dwt, 2),
        'total_cost_of_fleet': round(total_cost, 2),
        'average_fleet_safety_score': round(avg_safety, 2),
        'no_of_unique_main_engine_fuel_types_in_fleet': int(unique_fuel_types),
        'sensitivity_analysis_performance': 'Yes',
        'size_of_fleet_count': int(len(fleet)),
        'total_emission_CO2_eq': round(total_co2e, 2),
        'total_fuel_consumption': round(total_fuel, 2),
    }
    for hdr, val in updates.items():
        submission.loc[submission['Header Name'] == hdr, 'Submission'] = val
    
    sub_path = BASE_DIR / 'teamname_submission.csv'
    submission.to_csv(sub_path, index=False)
    print(f"Submission template filled: {sub_path}")
    print("\nRemember to rename teamname_submission.csv to YOUR_TEAM_NAME_submission.csv")
    
    # Sensitivity analysis: higher safety constraint (avg >= 4)
    print("\n" + "=" * 60)
    print("SENSITIVITY ANALYSIS (Safety constraint = 4)")
    print("=" * 60)
    fleet_sa = optimize_fleet(vessels_df, CARGO_DEMAND_TONNES, min_safety_avg=4.0)
    sa_cost = fleet_sa['total_cost'].sum()
    sa_dwt = fleet_sa['dwt'].sum()
    sa_fuel = fleet_sa['fuel_tonnes'].sum()
    sa_co2e = fleet_sa['co2e_tonnes'].sum()
    sa_safety = fleet_sa['safety_score'].mean()
    print(f"Fleet size: {len(fleet_sa)} | DWT: {sa_dwt:,.0f} | Cost: ${sa_cost:,.2f}")
    print(f"Avg safety: {sa_safety:.2f} | CO2e: {sa_co2e:,.2f} t | Fuel: {sa_fuel:,.2f} t")
    print(f"Cost change: ${sa_cost - total_cost:+,.2f} ({(sa_cost/total_cost-1)*100:+.1f}%)")
    
    return fleet, total_cost, total_dwt, total_fuel, total_co2e


if __name__ == '__main__':
    main()
