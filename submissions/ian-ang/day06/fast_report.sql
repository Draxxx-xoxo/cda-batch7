SELECT YEAR_MONTH, DAY_TYPE, origin_pa, destination_pa, SUM(total_trips) AS total_trips
FROM agg_pa_od_hourly
WHERE YEAR_MONTH = '2026-10'
GROUP BY YEAR_MONTH, DAY_TYPE, origin_pa, destination_pa
ORDER BY total_trips DESC
