SELECT year_month,
day_type, origin_pa, destination_pa, SUM(total_trips) AS total_trips
FROM agg_pa_od_hourly
GROUP BY ALL
ORDER BY ALL DESC