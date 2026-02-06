# Case Paper Report Outline

**File to create:** `MaritimeHackathon2026_CasePaper_YourTeamName.pdf`  
**Max length:** 3 pages (excluding cover)

---

## Suggested Structure

### Cover Page
- Maritime Hackathon 2026
- Smart Fleet Selection — Safety, Sustainability & Cost
- Team name
- Date

---

### 1. Problem Understanding (0.5–1 page)
- Route: Singapore → Australia West coast (bunker fuel transport)
- Cargo demand: 4,576,667 tonnes/month (MPA 2024 annual bunker sales ÷ 12)
- Objective: Minimize cost while meeting safety and diversity constraints
- Constraints: DWT ≥ demand, avg safety ≥ 3, one vessel per main engine fuel type, each ship used once

---

### 2. Optimization Model (explicit — important for judges)

**Use a clear box or diagram showing:**

| Element | Definition |
|---------|------------|
| **Decision variable** | x_i ∈ {0,1} — whether ship i is selected (binary) |
| **Objective** | Minimise total risk-adjusted monthly cost: Σ (cost_i × x_i) |
| **Constraints** | |
| C1: Cargo | Σ (DWT_i × x_i) ≥ 4,576,667 tonnes |
| C2: Safety | Σ ((safety_i − 3) × x_i) ≥ 0 ⟹ avg safety ≥ 3 |
| C3: Fuel diversity | ≥ 1 ship selected per main engine fuel type (8 types) |
| C4: Single use | Each ship used once (implicit in binary selection) |

**One sentence:** “This is formulated as an Integer Linear Program (ILP) and solved to global optimality using PuLP/CBC.”

---

### 3. Approach & Methodology (0.5–1 page)
- Data: vessel dataset, AIS movements, Excel calculation factors
- Cost model: fuel cost, carbon cost, amortized ownership, risk premium (safety-adjusted)
- Voyage model: Singapore–Perth (~2,400 nm), single trip per ship, ME/AE/AB fuel consumption

---

### 4. Results (0.5–1 page)

**Optimal fleet:** 22 ships, total cost $20,495,383

**Why 22 ships?**  
“We observed that with fewer than 22 vessels the model either failed to meet DWT or fuel-diversity constraints, while adding more vessels increased ownership and risk-adjusted costs without material safety or emissions benefit. The ILP solver selects exactly 22 ships as the cost-minimising solution.”

**Fleet size vs cost (illustrative):**

| Fleet size | Feasibility / total cost |
|------------|---------------------------|
| 20–21      | Infeasible or higher cost (insufficient DWT/diversity) |
| **22**     | **Optimal: $20,495,383** |
| 23+        | Higher cost (redundant capacity, no benefit) |

**Normalised metric:**  
“Our final fleet achieves **$4.47 per tonne** of bunker fuel transported, while maintaining an average safety score of 3.27.”

**Fleet composition:** fuel types, safety distribution, emissions summary

---

### 5. Sensitivity Analysis (0.5 page)

**Framing:** “Raising the safety threshold forces substitution toward higher-safety vessels with higher capital cost, increasing total fleet cost disproportionately relative to the safety gain.”

- Re-ran with safety constraint = 4 (instead of 3)
- **What changed:** More high-safety ships; fewer low-cost, riskier ships
- **Cost drivers:** Ownership and risk-premium savings reduced (safer ships cost more upfront and receive smaller risk penalties)
- **Results:** Fleet size 23, cost ~$23.8M (+14%), lower CO₂e (cleaner fuels)

---

### 6. Limitations & Assumptions

- **No weather or delay uncertainty** — voyage time assumed deterministic
- **Static fuel prices** — prices from Excel snapshot (2024)
- **One-month snapshot** — no seasonal or demand variability

---

### 7. Conclusion
- Summary of findings
- Recommendations

---

**Tip:** Convert this outline to Word, then export to PDF. Keep formatting clean and professional.
