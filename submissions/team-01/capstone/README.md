# Capstone Project — Team 01: Elements and Collision: What Drives Traffic Disruption?

**Team Members:** Jovan Wee, Trysten Lee, Zane Ng Fei Xiang  
**Dataset Source:** [Kaggle — US Accidents (2016 - 2023)](https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents/data)  
**Assigned Folder:** `submissions/team-01/` (Car Incidents USA)

---

## 1. Analytical Question

1. **Does bad weather go with more car accidents?** How many more accidents per hour happen in rain, snow or storms than expected in dry weather at the same place and time?
2. **Where and when should road safety efforts focus?** Do the same places have the most accidents year after year, and which times (rush hour, dark evenings) see the most?

| Finding                  | Result                                                                             |
| ------------------------ | ---------------------------------------------------------------------------------- |
| Bad weather              | 51% more accidents per hour than expected in dry weather (likely range 45% to 58%) |
| Same hotspots every year | The 5% of places with the most accidents in one year had 32-44% of the next year's |
| Dark evenings            | About 25% more weekday accidents from 5pm to 7pm after the November clock change   |

These are links, not proof of cause. Methods and limits are in [documentation.md](documentation.md).

## 2. Work Split

| Part                           | Team member             | What it covers                                                                                                                                         | Files                                                                                         |
| ------------------------------ | ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------- |
| **Data cleaning and analysis** | Trysten Lee and Zane Ng | Downloading the data, checks and cleaning, weather vs dry hours (actual vs expected), robustness checks, severity, hotspots, other factors, and charts | `src/fetch_and_clean.ipynb`, `src/weather_analysis.ipynb`, `src/figures/`, `documentation.md` |
| **Dashboard building**         | Jovan Wee               | The interactive Streamlit dashboard, its data tables, and the offline Quarto version                                                                   | `src/dashboard.py`, `src/prepare.py`, `src/dashboard_fallback.qmd`                            |
| **Slides**                     | Zane Ng                 | The presentation deck, key findings and the action plan                                                                                                | Figma Slides deck                                                                             |

## 3. Folder Structure

- `src/fetch_and_clean.ipynb` — Download from Kaggle, row counts, NULL and range checks, deduplication and cleaning
- `src/prepare.py` — DuckDB SQL that builds the tables the dashboard reads (road type, weather groups, matched weather hours, hotspots)
- `src/weather_analysis.ipynb` — The analysis: weather vs dry hours (actual vs expected), robustness checks, severity, hotspots, other factors, and charts
- `src/dashboard.py` — Interactive Streamlit decision dashboard
- `src/dashboard_fallback.qmd` — Quarto version of the dashboard, rendered to `src/dashboard_fallback.html` (works offline)
- `src/figures/` — Charts saved by the analysis notebook
- `documentation.md` — Data, cleaning, methods and limits
- Slides — presented from Figma Slides

## 4. Data Setup

1. Install the dependencies with [uv](https://docs.astral.sh/uv/): `uv sync`
2. Run `src/fetch_and_clean.ipynb`. It downloads the Kaggle CSV to `src/data/raw/` and saves the cleaned data to `src/data/clean/accidents_clean.parquet`. The `src/data/` folder is gitignored.
3. Optional: run `src/weather_analysis.ipynb` to redo the analysis and charts.

|                    |      Rows |
| ------------------ | --------: |
| Raw                | 7,728,394 |
| Duplicates removed |   117,695 |
| Clean              | 7,610,699 |

## 5. How to Run the Dashboard

```bash
uv run streamlit run src/dashboard.py
```

It opens at http://localhost:8501. The first start takes about 20 seconds while `prepare.py` builds its tables.

**Without Python:** open `src/dashboard_fallback.html` in any browser. To rebuild it:

```bash
quarto render src/dashboard_fallback.qmd
```
