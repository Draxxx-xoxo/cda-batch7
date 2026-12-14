-- ============================================================================
-- slow_report.sql (LEGACY PLANNING TEAM REPORT — DELIBERATELY UNOPTIMISED)
-- Run with EXPLAIN ANALYZE in DuckDB from repo root to diagnose why it crawls!
-- ============================================================================
WITH all_raw_trips AS (
    SELECT * FROM read_csv_auto('C:/cda-batch7/data/day06/origin_destination_bus_202609.csv', all_varchar=True)
    UNION ALL
    SELECT * FROM read_csv_auto('C:/cda-batch7/data/day06/origin_destination_bus_202610.csv', all_varchar=True)
)
SELECT
    t.YEAR_MONTH AS year_month,
    t.DAY_TYPE AS day_type,
    COALESCE(
        (SELECT MAX(s.planning_area)
         FROM read_csv_auto('C:/cda-batch7/data/day06/bus_stops.csv', all_varchar=True) s
         WHERE TRIM(s.bus_stop_code) = TRIM(t.ORIGIN_PT_CODE)),
        'Unknown Area'
    ) AS origin_planning_area,
    COALESCE(
        (SELECT MAX(s.planning_area)
         FROM read_csv_auto('C:/cda-batch7/data/day06/bus_stops.csv', all_varchar=True) s
         WHERE TRIM(s.bus_stop_code) = TRIM(t.DESTINATION_PT_CODE)),
        'Unknown Area'
    ) AS dest_planning_area,
    SUM(CAST(TRIM(t.TOTAL_TRIPS) AS BIGINT)) AS total_trips
FROM all_raw_trips t
GROUP BY 1, 2, 3, 4
ORDER BY 1, 2, 5 DESC;
