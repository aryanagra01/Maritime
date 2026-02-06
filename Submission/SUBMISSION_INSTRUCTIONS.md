# Maritime Hackathon 2026 — Submission Guide

**Deadline:** 7 Feb 2026, 09:00 SGT  
**Submission links:**  
- Category A: https://forms.gle/DFKte48fk9qivv7F7  
- Category B: https://forms.gle/d5qGFfJJipuz5sSf6  

---

## 📁 What's in This Folder

| File | Purpose |
|------|---------|
| **teamname_submission.csv** | Main submission file — submit this via the form |
| **selected_fleet_solution.csv** | List of 22 selected ships (for your reference / report) |
| **SUBMISSION_INSTRUCTIONS.md** | This file |
| **Report_Outline.md** | Template for your Case Paper report |
| **Presentation_Outline.md** | Template for your presentation slides |

---

## ✅ Checklist: What You Need to Submit

### 1. CSV Results
- [ ] Open `teamname_submission.csv`
- [ ] Replace **YOUR_TEAM_NAME** with your actual team name (lines 3, 4, 5)
- [ ] Rename file to: **`YourTeamName_submission.csv`**
- [ ] Submit via the Google Form link above

### 2. Case Paper Report (Word or PDF)
- [ ] Create a report up to 3 pages (excluding cover)
- [ ] Name it: **`MaritimeHackathon2026_CasePaper_YourTeamName.pdf`**
- [ ] Include: problem understanding, optimization model, results, sensitivity analysis, limitations
- [ ] Use `Report_Outline.md` as a guide

### 3. PowerPoint Presentation
- [ ] Create 4–6 slides
- [ ] Presentation time: max 10 minutes
- [ ] Name it: **`YourTeamName_presentation.ppt`**
- [ ] Use `Presentation_Outline.md` as a guide

---

## 📊 Our Solution Summary

| Metric | Value |
|--------|-------|
| **Fleet size** | 22 ships |
| **Total DWT** | 4,587,278 tonnes |
| **Total cost** | $20,495,383.32 |
| **Average safety score** | 3.27 |
| **Unique fuel types** | 8 (all represented) |
| **CO₂ equivalent** | 20,447.26 tonnes |
| **Fuel consumption** | 7,255.59 tonnes |
| **Sensitivity analysis** | Yes (safety constraint = 4) |

### Normalised Efficiency Metric
- **Cost per tonne of cargo:** $4.47 per tonne
- **CO₂e per tonne of cargo:** 0.0045 tonnes

---

## 🔧 Method Used

- **Optimization:** Integer Linear Program (ILP) via PuLP — minimises total risk-adjusted monthly cost
- **Decision variable:** Binary (select each ship or not)
- **Constraints:** DWT ≥ 4.57M t, avg safety ≥ 3, ≥ 1 ship per fuel type, each ship used once
- **Cost model:** Official Excel (fuel, carbon, ownership, risk premium)

---

## ⚠️ Important Notes

- Do **not** change the column order or headers in the CSV
- Ensure all three files use the **same** team name
- Submit before **09:00 SGT on 7 Feb 2026**
