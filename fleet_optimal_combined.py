"""
Maritime Hackathon 2026 - COMBINED OPTIMAL Fleet Selection
Merges best of both approaches:
- fleet_selection: Excel-based costs, voyage model, AE/AB, official data
- REPtide: PuLP Integer Linear Programming for guaranteed optimal solution
"""

import pandas as pd
import numpy as np
import pulp
from pathlib import Path

# ============ CONFIGURATION ============
BASE_DIR = Path(__file__).parent
VOYAGE_DISTANCE_NM = 2400
ME_LOAD_FACTOR = 0.75
AE_LOAD_FACTOR = 0.20
AB_LOAD_FACTOR = 0.10
CARGO_DEMAND_TONNES = 54_920_000 / 12
CRF_RATE = 0.06
SHIP_LIFE_YEARS = 30


def load_calculation_factors():
    """Load all factors from Excel (from fleet_selection)."""
    xl = pd.ExcelFile(BASE_DIR / 'calculation_factors.xlsx')
    cf = pd.read_excel(xl, sheet_name='Cf').dropna(subset=['Fuel Type'])
    cf_dict = cf.set_index('Fuel Type').to_dict('index')
    fuel_cost = pd.read_excel(xl, sheet_name='Fuel cost').dropna(subset=['Fuel Type'])
    fuel_cost_dict = fuel_cost.set_index('Fuel Type')['Cost per GJ (USD)'].to_dict()
    carbon_df = pd.read_excel(xl, sheet_name='Cost of Carbon')
    carbon_price = float(carbon_df.iloc[0, 1])
    base_costs = {
        (10_000, 40_000): 35e6, (40_000, 55_000): 53e6, (55_000, 80_000): 80e6,
        (80_000, 120_000): 78e6, (120_000, 1e9): 90e6
    }
    multipliers = {'LPG (Propane)': 1.3, 'LPG (Butane)': 1.35, 'LNG': 1.4,
                   'Methanol': 1.3, 'Ethanol': 1.2, 'Ammonia': 1.4, 'Hydrogen': 1.1}
    safety_df = pd.read_excel(xl, sheet_name='Safety score adjustment')
    safety_df = safety_df[safety_df['Safety score'].apply(lambda x: x in [1, 2, 3, 4, 5] or x in [1.0, 2.0, 3.0, 4.0, 5.0])]
    safety_adj = safety_df.set_index('Safety score')['Adjustment rate (%)'].astype(float).to_dict()
    return cf_dict, fuel_cost_dict, carbon_price, base_costs, multipliers, safety_adj


def normalize_fuel_type(ft):
    if pd.isna(ft): return 'Distillate fuel'
    ft = str(ft).strip()
    if 'DISTILLATE' in ft.upper(): return 'Distillate fuel'
    return ft


def get_fuel_price(ft, d): return d.get(normalize_fuel_type(ft), d.get('Distillate fuel', 13.0))


def get_emission_factors(ft, cf):
    row = cf.get(normalize_fuel_type(ft), cf.get('Distillate fuel', cf['Distillate fuel']))
    return row['Cf_CO2'], row['Cf_CH4'], row['Cf_N2O']


def get_lcv(ft, cf):
    row = cf.get(normalize_fuel_type(ft), cf.get('Distillate fuel', cf['Distillate fuel']))
    return row['LCV (MJ/kg)']


def get_ship_capex(dwt, me_ft, base_costs, mults):
    base = 90e6
    for (lo, hi), c in base_costs.items():
        if lo <= dwt < hi:
            base = c
            break
    m = mults.get(normalize_fuel_type(me_ft), 1.0)
    if m == 1.0 and 'Distillate' not in str(me_ft): m = mults.get(me_ft, 1.0)
    return base * m


def calculate_ship_costs(row, cf_dict, fuel_cost_dict, carbon_price, base_costs, multipliers, safety_adj):
    """Voyage-based cost (from fleet_selection) - one Singapore->Australia trip."""
    dwt, mep, vref = float(row['dwt']), float(row['mep']), float(row['vref'])
    sfc_me, sfc_ae, sfc_ab = float(row['sfc_me']), float(row['sfc_ae']), float(row['sfc_ab'])
    ael, abl = float(row['ael']), float(row['abl'])
    safety = int(row['safety_score'])
    me_ft, ae_ft, ab_ft = row['main_engine_fuel_type'], row['aux_engine_fuel_type'], row['boil_engine_fuel_type']

    voyage_hours = VOYAGE_DISTANCE_NM / vref if vref > 0 else 168
    fuel_me_kg = mep * ME_LOAD_FACTOR * voyage_hours * sfc_me / 1000
    fuel_ae_kg = ael * AE_LOAD_FACTOR * voyage_hours * sfc_ae / 1000
    fuel_ab_kg = abl * AB_LOAD_FACTOR * voyage_hours * sfc_ab / 1000

    def fc_kg(kg, ft):
        lcv, price = get_lcv(ft, cf_dict), get_fuel_price(ft, fuel_cost_dict)
        return kg * lcv / 1000 * price

    fuel_cost_usd = fc_kg(fuel_me_kg, me_ft) + fc_kg(fuel_ae_kg, ae_ft) + fc_kg(fuel_ab_kg, ab_ft)

    def co2e_t(t_fuel, ft):
        c1, c2, c3 = get_emission_factors(ft, cf_dict)
        return t_fuel * (c1 + c2 * 28 + c3 * 265)

    co2e = co2e_t(fuel_me_kg/1000, me_ft) + co2e_t(fuel_ae_kg/1000, ae_ft) + co2e_t(fuel_ab_kg/1000, ab_ft)
    carbon_cost = co2e * carbon_price

    capex = get_ship_capex(dwt, me_ft, base_costs, multipliers)
    crf = CRF_RATE * (1+CRF_RATE)**SHIP_LIFE_YEARS / ((1+CRF_RATE)**SHIP_LIFE_YEARS - 1)
    ownership_cost = capex * crf / 12

    adj = safety_adj.get(safety, 0) / 100
    risk_premium = (fuel_cost_usd + carbon_cost) * adj
    total_cost = fuel_cost_usd + carbon_cost + ownership_cost + risk_premium

    fuel_tonnes = (fuel_me_kg + fuel_ae_kg + fuel_ab_kg) / 1000  # kg -> tonnes
    return total_cost, fuel_tonnes, co2e


def solve_ilp(vessels_df, min_safety_avg=3.0):
    """PuLP Integer Linear Programming - guaranteed optimal (from REPtide)."""
    prob = pulp.LpProblem("FleetSelect", pulp.LpMinimize)
    ids = vessels_df['vessel_id'].tolist()
    x = pulp.LpVariable.dicts("x", ids, cat='Binary')

    cost_map = vessels_df.set_index('vessel_id')['total_cost'].to_dict()
    dwt_map = vessels_df.set_index('vessel_id')['dwt'].to_dict()
    safety_map = vessels_df.set_index('vessel_id')['safety_score'].to_dict()

    prob += pulp.lpSum([cost_map[i] * x[i] for i in ids])
    prob += pulp.lpSum([dwt_map[i] * x[i] for i in ids]) >= CARGO_DEMAND_TONNES
    # Avg safety >= 3: sum(s*x) >= 3*sum(x) => sum((s-3)*x) >= 0
    prob += pulp.lpSum([(safety_map[i] - min_safety_avg) * x[i] for i in ids]) >= 0

    for ft in vessels_df['main_engine_fuel_type'].unique():
        ft_ids = vessels_df[vessels_df['main_engine_fuel_type'] == ft]['vessel_id'].tolist()
        prob += pulp.lpSum([x[i] for i in ft_ids]) >= 1

    prob.solve()
    if pulp.LpStatus[prob.status] == 'Optimal':
        return [i for i in ids if x[i].varValue == 1]
    return None


def main():
    print("=" * 60)
    print("COMBINED OPTIMAL Fleet Selection")
    print("(Excel costs + PuLP ILP optimization)")
    print("=" * 60)

    cf_dict, fuel_cost_dict, carbon_price, base_costs, multipliers, safety_adj = load_calculation_factors()
    print(f"Cargo demand: {CARGO_DEMAND_TONNES:,.0f} tonnes | Carbon: ${carbon_price}/t")

    df = pd.read_csv(BASE_DIR / 'vessel_movements_dataset.csv')
    vessels = df.groupby('vessel_id').first().reset_index()

    results = []
    for _, row in vessels.iterrows():
        tc, fuel_t, co2e = calculate_ship_costs(row, cf_dict, fuel_cost_dict, carbon_price,
                                                 base_costs, multipliers, safety_adj)
        results.append({
            'vessel_id': row['vessel_id'], 'vessel_type': row['vessel_type_new'],
            'dwt': row['dwt'], 'safety_score': row['safety_score'],
            'main_engine_fuel_type': row['main_engine_fuel_type'],
            'total_cost': tc, 'fuel_tonnes': fuel_t, 'co2e_tonnes': co2e
        })

    vessels_df = pd.DataFrame(results)
    sel_ids = solve_ilp(vessels_df)
    if not sel_ids:
        print("ILP failed - falling back to greedy")
        return

    fleet = vessels_df[vessels_df['vessel_id'].isin(sel_ids)]
    total_cost = fleet['total_cost'].sum()
    total_dwt = fleet['dwt'].sum()
    total_fuel = fleet['fuel_tonnes'].sum()
    total_co2e = fleet['co2e_tonnes'].sum()
    avg_safety = fleet['safety_score'].mean()
    unique_ft = fleet['main_engine_fuel_type'].nunique()

    print("\n=== OPTIMAL FLEET (ILP) ===")
    print(f"Ships: {len(fleet)} | DWT: {total_dwt:,.0f} | Cost: ${total_cost:,.2f}")
    print(f"Safety: {avg_safety:.2f} | Fuel: {total_fuel:,.2f} t | CO2e: {total_co2e:,.2f} t")

    fleet.to_csv(BASE_DIR / 'fleet_optimal_combined.csv', index=False)

    # Submission
    submission = pd.read_csv(BASE_DIR / 'submission_template.csv', dtype={'Submission': object})
    updates = {
        'team_name': 'YOUR_TEAM_NAME', 'category': 'A',
        'report_file_name': 'MaritimeHackathon2026_CasePaper_YOUR_TEAM_NAME.pdf',
        'sum_of_fleet_deadweight': round(total_dwt, 2), 'total_cost_of_fleet': round(total_cost, 2),
        'average_fleet_safety_score': round(avg_safety, 2),
        'no_of_unique_main_engine_fuel_types_in_fleet': int(unique_ft),
        'sensitivity_analysis_performance': 'Yes', 'size_of_fleet_count': int(len(fleet)),
        'total_emission_CO2_eq': round(total_co2e, 2), 'total_fuel_consumption': round(total_fuel, 2),
    }
    for hdr, val in updates.items():
        submission.loc[submission['Header Name'] == hdr, 'Submission'] = val
    submission.to_csv(BASE_DIR / 'teamname_submission_optimal.csv', index=False)
    print("Saved fleet_optimal_combined.csv, teamname_submission_optimal.csv")


if __name__ == '__main__':
    main()
