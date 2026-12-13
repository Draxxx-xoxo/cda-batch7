CREATE OR REPLACE TABLE dim_unit AS
SELECT DISTINCT
    TRIM(unit_id) AS unit_id,
    TRIM(unit_name) AS unit_name,
    TRIM(sector) AS sector,
    CAST(authorized_strength AS INTEGER) AS authorized_strength
FROM read_csv_auto('data/day04_datasets/unit_master.csv');


CREATE OR REPLACE TABLE dim_employee_scd2 AS
SELECT
    ROW_NUMBER() OVER (ORDER BY emp_id, effective_from) AS emp_sk,
    UPPER(TRIM(emp_id)) AS emp_id,
    TRIM(full_name) AS full_name,
    TRIM(rank) AS rank,
    UPPER(TRIM(unit_id)) AS unit_id,
    CAST(hire_date AS DATE) AS hire_date,
    CAST(effective_from AS DATE) AS effective_from,   
    CAST(effective_to AS DATE) AS effective_to,
    CAST(is_current AS INTEGER) AS is_current,
    TRIM(employment_status) AS employment_status,  
FROM read_csv_auto('data/day04_datasets/employee_master.csv');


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



CREATE OR REPLACE TABLE dim_quota AS
SELECT
    UPPER(TRIM(unit_id)) AS unit_id,
    TRIM(quota_month) AS quota_month,
    UPPER(TRIM(quota_status)) AS quota_status,
    CAST(daily_quota_slots AS INTEGER) AS daily_quota_slots,
    CAST(monthly_quota_slots AS INTEGER) AS monthly_quota_slots
FROM read_csv_auto('data/day04_datasets/monthly_quota.csv');


CREATE OR REPLACE TABLE fact_leave_applications AS
WITH raw_dedup AS (
    SELECT 
          ROW_NUMBER() OVER (PARTITION BY UPPER(TRIM(application_id)) ORDER BY CAST(export_timestamp AS TIMESTAMP) DESC) AS row_num,
          UPPER(TRIM(application_id)) AS application_id,
          UPPER(TRIM(emp_id)) AS emp_id,
          UPPER(TRIM(Submitted_unit_id)) AS submitted_unit_id,
          CAST(application_date AS DATE) AS application_date,
          CAST(Requested_leave_date AS DATE) AS requested_leave_date,
          CAST(leave_days AS INTEGER) AS leave_days,
          UPPER(TRIM(Ballot_stage)) AS ballot_stage,
          TRIM(Failure_reason) AS failure_reason,


    FROM read_parquet('data/day04_datasets/ballot_exports_*.parquet')

)
SELECT
    r.application_id,
    r.emp_id,
    r.application_date,
    r.requested_leave_date,
    r.leave_days,
    r.ballot_stage,
    r.failure_reason,
    CASE WHEN r.ballot_stage = 'INVALID' THEN 0 ELSE 1 END AS is_valid,
    CASE WHEN r.ballot_stage IN ('APPROVED', 'ALLOCATED_UNAPPROVED') THEN 1 ELSE 0 END AS is_allocated,
    CASE WHEN r.ballot_stage = 'APPROVED' THEN 1 ELSE 0 END AS is_approved,
    q.daily_quota_slots,
    q.monthly_quota_slots,
    COALESCE(e.unit_id, r.submitted_unit_id) AS unit_id_at_application,
    e.emp_sk,
    STRFTIME(r.application_date, '%Y-%m') AS application_month,
From raw_dedup r 
LEFT JOIN dim_employee_scd2 AS e
        ON r.emp_id = e.emp_id
        AND r.application_date BETWEEN e.effective_from
                               AND e.effective_to
LEFT JOIN dim_quota AS q
    ON COALESCE(e.unit_id, r.submitted_unit_id) = q.unit_id
    AND STRFTIME(r.application_date, '%Y-%m') = q.quota_month
Where row_num = 1