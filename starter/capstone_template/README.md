# Capstone Project — [Team Name]: [Project Title]

**Team Members:** [Member 1], [Member 2], [Member 3]
**Dataset Source:** Kaggle — [Dataset Name & Link]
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

## 5. Team Contributions & Authorship Log
*Each member must fill in their own row before the Day 12 presentation and oral defence.*

| Team Member | Role / Owned Component | Key Files / Deliverables | Share (%) | AI Tools Used & How Verified |
| :--- | :--- | :--- | :---: | :--- |
| [Member 1] | [e.g., SQL Pipeline & Data Hygiene] | `sql/01_...`, `sql/02_...` | [e.g., 34%] | [e.g., Syntax hints; verified row counts & EXCEPT = 0] |
| [Member 2] | [e.g., Analysis Views & Streamlit App] | `sql/03_...`, `app/app.py` | [e.g., 33%] | [e.g., Chart layout; checked NULL/timezone handling] |
| [Member 3] | [e.g., Executive Report & Slides] | `report/capstone_report.qmd`, `slides/` | [e.g., 33%] | [e.g., Proofreading; verified metrics against SQL views] |

**Peer Help / Collaboration Note:** *(Briefly note any cross-member debugging, mentoring, or shared pairing—e.g., who helped unblock SQL/Python issues.)*