-- ============================================================================
-- CDA-P03: Leave Ballot Star Schema (Student Starter Template)
-- Covers CDA-09: Keys, Normalisation, Fact/Dimension Tables & SCD Type 2
-- Instructions: Complete all TODO blocks below, run in DuckDB, and save your
--               completed DDL as `submissions/<your_name>/day03/schema.sql`.
-- ============================================================================

-- 1. Dimension: Security Units (Provided Example — 40 Units across 4 Sectors)
CREATE OR REPLACE TABLE dim_unit AS
SELECT DISTINCT
    TRIM(unit_id) AS unit_id,
    TRIM(unit_name) AS unit_name,
    TRIM(sector) AS sector,
    CAST(authorized_strength AS INTEGER) AS authorized_strength
FROM read_csv_auto('data/day04/unit_master.csv');

-- 2. Dimension: Employees (Slowly Changing Dimension Type 2 — Tracks Unit Transfers)
-- TODO: Create `dim_employee_scd2` from `data/raw/day03_datasets/employee_master.csv`
Create OR REPLACE TABLE dim_employee_scd2 AS 
WITH clean AS (
    SELECT DISTINCT
    ROW_NUMBER() OVER (ORDER BY emp_id,effective_from) as emp_sk,
    UPPER(TRIM(emp_id)) AS emp_id,
    TRIM(full_name) AS full_name,
    TRIM(rank) AS rank,
    TRIM(unit_id) AS unit_id,
    CAST(hire_date AS DATE) AS hire_date,
    CAST(effective_from AS DATE) AS effective_from,
    CAST(effective_to AS DATE) AS effective_to,
    CAST(is_current AS INTEGER) AS is_current,
    TRIM(employment_status) AS employment_status
FROM read_csv_auto('C:/cda-batch7/data/day04/employee_master.csv')
--       Include:
--         - Surrogate key `emp_sk` using ROW_NUMBER() OVER (ORDER BY emp_id, effective_from)
--         - Natural key `emp_id` cleaned with UPPER(TRIM(emp_id))
--         - `full_name`, `rank`, `unit_id`, `hire_date` (DATE), `effective_from` (DATE),
--           `effective_to` (DATE), `is_current` (INTEGER), `employment_status`
)
SELECT
    -- TODO: Add surrogate key `emp_sk` and cleaned columns from employee_master.csv
    ROW_NUMBER() OVER (ORDER BY emp_id, effective_from) AS emp_sk,   -- surrogate key
    emp_id, full_name, rank, unit_id, hire_date,
    effective_from, effective_to, is_current, employment_status
FROM clean;

-- 3. Dimension: Calendar Date (Provided Example — 2025–2026 Daily Spine)
CREATE OR REPLACE TABLE dim_date AS
SELECT
    d::DATE AS date_key,
    EXTRACT(YEAR FROM d) AS year,
    EXTRACT(MONTH FROM d) AS month_num,
    STRFTIME(d, '%Y-%m') AS year_month,
    EXTRACT(QUARTER FROM d) AS quarter,
    DAYNAME(d) AS day_of_week,
    CASE WHEN EXTRACT(ISODOW FROM d) IN (6, 7) THEN 1 ELSE 0 END AS is_weekend
FROM generate_series(DATE '2025-01-01', DATE '2026-02-28', INTERVAL 1 DAY) AS t(d);

-- 4. Dimension / Bridge: Monthly Unit Quotas
-- TODO: Create `dim_quota` from `data/raw/day03_datasets/monthly_quota.csv`
Create OR REPLACE TABLE dim_quota AS 
SELECT DISTINCT
    UPPER(TRIM(unit_id)) AS unit_id,
    CAST(STRPTIME(TRIM(quota_month), '%Y-%m') AS DATE) AS quota_month,
    CAST(daily_quota_slots AS INTEGER) AS daily_quota_slots,
    CAST(monthly_quota_slots AS INTEGER) AS monthly_quota_slots,
    UPPER(TRIM(quota_status)) AS quota_status
FROM read_csv_auto('C:/cda-batch7/data/day04/monthly_quota.csv');

--       Clean `unit_id`, `quota_month`, `quota_status` and cast slot columns to INTEGER.


-- 5. Fact Table: Deduplicated Leave Applications (Grain = 1 row per application_id)
-- TODO: Build `fact_leave_applications` from `data/raw/day03_datasets/ballot_exports_*.parquet`:
--       Step A (CTE `raw_dedup`): Deduplicate `application_id` using
--              ROW_NUMBER() OVER (PARTITION BY TRIM(application_id) ORDER BY CAST(export_timestamp AS TIMESTAMP) DESC) = 1
--       Step B (SCD Type 2 Join): LEFT JOIN `dim_employee_scd2` on
--              `r.emp_id = e.emp_id AND r.application_date BETWEEN e.effective_from AND e.effective_to`
--              Use `COALESCE(e.unit_id, r.submitted_unit_id)` as `unit_id_at_application`!
--       Step C (Quota Join): LEFT JOIN `dim_quota` on `(unit_id_at_application, application_month)`
--       Step D (Stage Flags): Add `is_valid`, `is_allocated`, and `is_approved` integer flags (0/1).
CREATE OR REPLACE TABLE fact_leave_applications AS
WITH raw_dedup AS (
    SELECT 
        TRIM(application_id)                AS application_id,
        UPPER(TRIM(emp_id))                 AS emp_id,
        TRIM(submitted_unit_id)             AS submitted_unit_id,
        CAST(application_date AS DATE)      AS application_date,
        CAST(requested_leave_date AS DATE)  AS requested_leave_date,
        TRIM(failure_reason)                AS failure_reason,
        CAST(export_timestamp AS TIMESTAMP) AS export_timestamp
    FROM read_parquet('C:/cda-batch7/data/day04/ballot_exports_*.parquet')
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY TRIM(application_id)
        ORDER BY CAST(export_timestamp AS TIMESTAMP) DESC) = 1
    
    -- TODO: Replace with ROW_NUMBER() deduplication keeping the latest export_timestamp per application_id
)
SELECT
    -- TODO: Select grain keys, SCD2 unit_id_at_application, dates, stage flags, failure_reason, and quota columns
    r.application_id,
    r.emp_id,
    e.emp_sk,
    r.application_date,
    DATE_TRUNC('month' , r.application_date ) AS application_month,
    r.requested_leave_date,
    r.failure_reason,
    COALESCE( e.unit_id , r.submitted_unit_id) AS unit_id_at_application,
    q.monthly_quota_slots AS quota_slots,
    q.quota_status

FROM raw_dedup AS r
LEFT JOIN dim_employee_scd2 AS e
ON r.emp_id = e.emp_id
AND r.application_date BETWEEN e.effective_from AND COALESCE(e.effective_to, DATE '9999-12-31')

LEFT JOIN dim_quota AS q
ON COALESCE(e.unit_id,r.submitted_unit_id) = q.unit_id
AND DATE_TRUNC('month', r.application_date) =q.quota_month;

