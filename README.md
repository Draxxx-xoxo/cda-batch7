# Certified Data Analyst (CDA) — Team Workspace

Welcome to the CDA 12-day applied analytics workspace. We operate like a real data team: you pull daily work tickets from `main`, complete them in your personal `submissions/` folder on your own branch, and submit via Pull Request.

---

## 1. One-Time Workstation Setup

1. **Clone this repository** in VS Code:

   ```bash
   git clone https://github.com/metaskills-institute/cda-batch7
   cd cda-batch7
   ```

2. **Install the Python environment** using `uv`:

   ```bash
   uv sync
   ```

3. **Create your personal working branch** (replace `yourname` with your name):

   ```bash
   git checkout -b student-yourname
   ```

4. **Select the Jupyter Kernel:** Open any `.ipynb` file in VS Code, click **Select Kernel** (top-right), and choose the `.venv` Python environment.

---

## 2. Folder Rules

- `data/raw/` — Download raw datasets here (create subfolders per dataset). **Never commit raw data to GitHub.**
- `data/processed/` — Save your cleaned `.csv` or `.parquet` outputs here. **Never commit processed data to GitHub.**
- `starter/dayXX/` — Read-only starter notebooks released each morning. **Do not edit files here directly.**
- `submissions/<your_name>/dayXX/` — Copy each day's starter notebooks here, complete your work, and commit from here.

---

## 3. Daily Submission: Push & Pull Request (End of Day)

**Rule:** Never push directly to `main`. Always push to your own branch and open a Pull Request.

### Step A: Push your branch from VS Code

```bash
git status
git add submissions/<your_name>/
git commit -m "Complete Day X work"
git push -u origin student-yourname
```

### Step B: Open a Pull Request on GitHub

1. Open <https://github.com/metaskills-institute/cda-batch7> in your browser.
2. Click the green **"Compare & pull request"** banner at the top (or go to **Pull requests → New pull request**).
3. Verify the branches at the top: **`base: main` ← `compare: student-yourname`**.
4. Set the title to **`Day X - <Your Name>`** (e.g., `Day 1 - John`).
5. Click **Create pull request**. Your Tech Lead will review and merge your work.

---

## Day 1: Python, NumPy & Pandas I

### Mission: *Wednesday Morning — Who Slowed the Web Server?*

- **Datasets:** Download the Monday & Wednesday CIC-IDS2017 flow files and save them in `data/rawday01_datasets/cic_ids2017/`.
- **Starter Notebooks** (copy from `starter/day01/` to `submissions/<your_name>/day01/`):
  1. `00_diagnostic.ipynb` — Workstation smoke test & baseline check
  2. `01_ticket_numpy.ipynb` — NumPy vectorised baseline analysis
  3. `02_ticket_pandas_cleaning.ipynb` — Pandas cleaning, Parquet export & investigation
- **Target Deliverables:**
  - Flagged host(s) with data evidence
  - Clean `.parquet` file saved locally in `data/processed/`
  - Completed notebooks submitted via Pull Request by 5:15 PM
