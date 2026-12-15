CREATE OR REPLACE TABLE fact_leave_applications AS
WITH raw_dedup AS (
    SELECT
        UPPER(TRIM(application_id))        AS application_id,
        UPPER(TRIM(emp_id))                AS emp_id,
        UPPER(TRIM(submitted_unit_id))     AS submitted_unit_id,
        CAST(application_date AS DATE)     AS application_date,
        CAST(requested_leave_date AS DATE) AS requested_leave_date,
        CAST(leave_days AS INTEGER)        AS leave_days,
        UPPER(TRIM(ballot_stage))          AS ballot_stage,
        TRIM(failure_reason)               AS failure_reason
    FROM read_parquet('data/raw/day04_datasets/ballot_exports_2025-*.parquet')
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY TRIM(application_id)
        ORDER BY CAST(export_timestamp AS TIMESTAMP) DESC
    ) = 1
)
SELECT
    r.application_id,
    r.emp_id,
    e.emp_sk,
    COALESCE(e.unit_id, r.submitted_unit_id) AS unit_id_at_application,
    STRFTIME(r.application_date, '%Y-%m')    AS application_month,
    r.submitted_unit_id,
    r.application_date,
    r.requested_leave_date,
    r.leave_days,
    r.ballot_stage,
    r.failure_reason,
    q.quota_status,
    q.monthly_quota_slots,
    q.daily_quota_slots,
    CASE WHEN r.ballot_stage <> 'INVALID' THEN 1 ELSE 0 END AS is_valid,
    CASE WHEN r.ballot_stage IN ('ALLOCATED_UNAPPROVED', 'APPROVED') THEN 1 ELSE 0 END AS is_allocated,
    CASE WHEN r.ballot_stage = 'APPROVED' THEN 1 ELSE 0 END AS is_approved
FROM raw_dedup r
LEFT JOIN dim_employee_scd2 e
    ON  e.emp_id = r.emp_id
    AND r.application_date BETWEEN e.effective_from AND e.effective_to
LEFT JOIN dim_quota q
    ON  COALESCE(e.unit_id, r.submitted_unit_id) = q.unit_id
    AND STRFTIME(r.application_date, '%Y-%m')    = q.quota_month