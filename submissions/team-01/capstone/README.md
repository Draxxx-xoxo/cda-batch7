# Capstone Project — Doom: Elements and Collisions

**Team Members:** Jovan Wee, Trysten Lee, Zane Ng Fei Xiang  
**Dataset Source:** [Kaggle — US Accidents (2016 - 2023)](https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents/data)  
**Assigned Folder:** `submissions/team-01/` (Car Incidents USA) or `submissions/team-02/` (Chess Analytics)

---

## 1. Analytical Question

[State 1–2 clear, measurable questions your team is answering.]

## 2. Folder Structure

- `sql/01_ingest_and_checks.sql` — Raw ingestion, row counts, and NULL/schema checks
- `sql/02_clean_and_join.sql` — Deduplication, type casting, and joins
- `sql/03_analysis_views.sql` — Clean analytical views for Streamlit & Quarto
- `app/app.py` — Interactive Streamlit decision dashboard
- `report/capstone_report.qmd` — Executive report & brief (Quarto)
- `slides/` — Exported Day 12 presentation deck (5–7 slides)

## 3. Data Setup (Do NOT Commit Raw Data!)

1. Download your Kaggle CSV/Parquet dataset(s).
2. Save raw files locally inside `data/raw/capstone/` (gitignored).
3. Run the SQL pipeline in order: `01` → `02` → `03`.

## 4. How to Run the Dashboard

```bash
streamlit run app/app.py
```
