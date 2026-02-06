# Presentation Outline

**File to create:** `YourTeamName_presentation.ppt`  
**Slides:** 4–6  
**Time:** Max 10 minutes

---

## Slide 1: Title
- Maritime Hackathon 2026 — Smart Fleet Selection
- Team name
- Brief subtitle

---

## Slide 2: Problem & Objective
- Route: Singapore → Australia West coast
- Monthly cargo: ~4.58 million tonnes bunker fuel
- Balance: cost vs safety vs sustainability
- Key constraints: DWT ≥ demand, avg safety ≥ 3, one ship per fuel type, each ship used once

---

## Slide 3: Optimization Model (use 1-box diagram)

**Decision variable:** x_i ∈ {0,1} — select ship i or not  

**Objective:** Minimise total risk-adjusted monthly cost  

**Constraints:**
- DWT ≥ 4.58M tonnes
- Average safety ≥ 3
- ≥ 1 ship per fuel type (8 types)
- Each ship used once

**“Formulated as ILP, solved to global optimum with PuLP.”**

---

## Slide 4: Results
- **22 ships** — optimal (explored fleet sizes; 22 minimises cost)
- Total cost: **$20.5M**
- **$4.47 per tonne** of cargo (efficiency metric)
- Safety: 3.27 | CO₂e: 20,447 t | Fuel: 7,256 t
- Fleet mix: 8 fuel types

---

## Slide 5: Sensitivity Analysis & Trade-off
- Safety 3 → 4: forces substitution to higher-safety, higher-capital ships
- Cost ↑ ~14%, emissions ↓ (cleaner fuels)
- “Raising the safety threshold increases cost disproportionately relative to the safety gain.”

---

## Slide 6: Limitations & Conclusion
- **Limitations:** No weather/delay; static fuel prices; one-month snapshot
- Summary
- Thank you

---

**Tip:** Use simple, clear visuals. Avoid dense text on slides.
