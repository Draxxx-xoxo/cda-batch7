import duckdb

# The data has no road type column, so estimate it from the street name
ROAD_TYPE = r"""CASE
    WHEN Street IS NULL THEN 'Unknown'
    WHEN regexp_matches(Street, '(?i)\b(I-[0-9]+|Interstate)') THEN 'Interstate'
    WHEN regexp_matches(Street, '(?i)\b(Fwy|Freeway|Expy|Expressway|Expwy|Tpke|Turnpike|Tollway|Toll|Thruway|Trwy|Beltway)\b') THEN 'Freeway, expressway or toll road'
    WHEN regexp_matches(Street, '(?i)\b(US|[A-Z]{2}|SR|CR|FM|RM)-[0-9]+|\b(Highway|Hwy|State Route|US Route|State Road|State Rte|Route|Rte|County Road|Co Rd)\b') THEN 'US, state or other highway'
    WHEN regexp_matches(Street, '(?i)\b(Pkwy|Parkway)\b') THEN 'Parkway'
    ELSE 'Ordinary street or road' END"""

RAINFALL = """CASE WHEN rain <= 0 THEN 'None' WHEN rain <= 0.01 THEN 'Trace-0.01' WHEN rain <= 0.05 THEN '0.01-0.05' WHEN rain <= 0.1 THEN '0.05-0.1'
    WHEN rain <= 0.25 THEN '0.1-0.25' WHEN rain <= 5 THEN 'Over 0.25' END"""
VISIBILITY = """CASE WHEN sight <= 1 THEN 'Under 1' WHEN sight <= 3 THEN '1-3' WHEN sight <= 6 THEN '3-6' WHEN sight <= 9.99 THEN '6-10' WHEN sight <= 100 THEN '10+' END"""


def weather_group(condition):
    c = condition.lower()
    has = lambda *words: any(word in c for word in words)
    if has("vicinity", "nearby"):
        return None  # not at the station itself
    if has("snow", "sleet", "ice", "wintry", "freezing", "hail", "squall"):
        return "Snow/ice"
    if has("thunder", "t-storm", "tornado", "funnel"):
        return "Thunderstorm"
    if has("rain", "drizzle", "shower"):
        return "Heavy rain" if has("heavy") else "Light rain" if has("light", "drizzle") else "Rain"
    if has("fog", "mist", "haze", "smoke", "dust", "sand", "ash"):
        return "Fog/haze"
    return "Dry"


def build(path):
    """Returns a DuckDB connection holding all the dashboard's tables."""
    con = duckdb.connect()
    con.execute("ATTACH ':memory:' AS store (COMPRESS)")
    con.execute("USE store")
    con.read_parquet(str(path)).create_view("raw")
    add_accidents(con)
    add_weather_matches(con)
    add_hotspots(con)
    con.execute("CREATE TABLE hourly_counts AS SELECT state, date, hour, count(*)::INT AS n FROM accidents GROUP BY ALL ORDER BY ALL")
    return con


def add_accidents(con):
    """One row per accident, with only the columns the dashboard filters on."""
    names = con.sql("SELECT DISTINCT Weather_Condition AS condition FROM raw WHERE Weather_Condition IS NOT NULL").df()
    names["weather"] = names["condition"].map(weather_group)
    con.register("names", names)
    con.execute("CREATE TABLE weather_names AS SELECT * FROM names")
    con.unregister("names")
    con.execute(f"""
        CREATE TABLE accidents AS
        SELECT CAST(Start_Time AS DATE) AS date, year(Start_Time)::SMALLINT AS year, hour(Start_Time)::TINYINT AS hour,
               isodow(Start_Time)::TINYINT AS weekday, State AS state, City AS city, coalesce(weather, 'Unknown') AS weather,
               Sunrise_Sunset AS light, Severity::TINYINT AS severity, Start_Lat::FLOAT AS lat, Start_Lng::FLOAT AS lng,
               {ROAD_TYPE} AS road, Traffic_Signal AS signal, Crossing AS crossing, Junction AS junction, Stop AS stop_sign, Roundabout AS roundabout
        FROM raw LEFT JOIN weather_names ON Weather_Condition = condition""")


def add_weather_matches(con):
    """Actual (`bad`) and expected (`ref`) accidents per station, state and year, for each weather comparison.
    Summing `bad` and `ref` over any selection, then dividing, gives the rate ratio."""
    con.execute("""
        CREATE TEMP TABLE located AS
        SELECT Airport_Code AS station, date_trunc('hour', Start_Time)::TIMESTAMP AS hour, State AS state, weather,
               "Precipitation(in)" AS rain, "Visibility(mi)" AS sight
        FROM raw LEFT JOIN weather_names ON Weather_Condition = condition WHERE Airport_Code IS NOT NULL""")
    con.execute("CREATE TEMP TABLE counts AS SELECT station, hour, count(*) AS accidents, favg(rain) AS rain, favg(sight) AS sight FROM located GROUP BY ALL")

    # Most common weather at each station in each hour. Ties go to the first name alphabetically, so every computer gets the same result.
    con.execute("""
        CREATE TEMP TABLE common AS
        SELECT station, hour, weather FROM (SELECT station, hour, weather, count(*) AS k FROM located WHERE weather IS NOT NULL GROUP BY ALL)
        QUALIFY row_number() OVER (PARTITION BY station, hour ORDER BY k DESC, weather) = 1""")

    # Hours whose neighboring hours share the same weather. The "wrong week" test uses the weather from a week later.
    con.execute("""
        CREATE TEMP TABLE hours AS
        SELECT station, b.hour + INTERVAL 1 HOUR AS hour, weather
        FROM common b JOIN common a USING (station, weather) WHERE a.hour = b.hour + INTERVAL 2 HOUR""")
    con.execute("""
        CREATE TEMP TABLE tests AS
        SELECT h.station, h.hour, h.weather, later.weather AS wrong_week, coalesce(c.accidents, 0) AS accidents,
               (b.rain + a.rain) / 2 AS rain, (b.sight + a.sight) / 2 AS sight
        FROM hours h
        LEFT JOIN hours later ON later.station = h.station AND later.hour = h.hour + INTERVAL 7 DAY
        LEFT JOIN counts c ON c.station = h.station AND c.hour = h.hour
        LEFT JOIN counts b ON b.station = h.station AND b.hour = h.hour - INTERVAL 1 HOUR
        LEFT JOIN counts a ON a.station = h.station AND a.hour = h.hour + INTERVAL 1 HOUR""")

    wet = "CASE WHEN weather = 'Dry' THEN 'dry' WHEN weather <> 'Fog/haze' THEN 'wet' END"
    comparisons = [("weather", "weather", "Dry"), ("any bad weather", wet, "dry"), ("wrong week", "wrong_week", "Dry"),
                   ("rainfall", RAINFALL, "None"), ("visibility", VISIBILITY, "10+")]
    matches = " UNION ALL ".join(f"""
        SELECT '{name}' AS comparison, bad.level, station, ym, hour_of_day, bad.accidents AS bad, ref.accidents / ref.hours * bad.hours AS ref, bad.hours
        FROM (FROM {{0}} WHERE comparison = '{name}' AND level <> '{base}') bad
        JOIN (FROM {{0}} WHERE comparison = '{name}' AND level = '{base}') ref USING (station, ym, weekend, hour_of_day)""".format("strata")
                                for name, _, base in comparisons)
    strata = " UNION ALL ".join(f"""
        SELECT '{name}' AS comparison, {level} AS level, station, year(hour) * 100 + month(hour) AS ym, isodow(hour) >= 6 AS weekend,
               hour(hour) AS hour_of_day, sum(accidents)::DOUBLE AS accidents, count(*) AS hours
        FROM tests WHERE {level} IS NOT NULL GROUP BY ALL""" for name, level, _ in comparisons)
    con.execute(f"CREATE TEMP TABLE strata AS {strata}")
    con.execute(f"""
        CREATE TABLE weather_matches AS
        WITH home AS (SELECT station, first(state ORDER BY n DESC, state) AS state
                      FROM (SELECT station, state, count(*) AS n FROM located GROUP BY ALL) GROUP BY station)
        SELECT comparison, level, state, (ym // 100)::INT AS year, station,
               sum(bad) AS bad, sum(ref) AS ref, sum(hours)::BIGINT AS hours
        FROM ({matches}) JOIN home USING (station) GROUP BY ALL ORDER BY ALL""")
    for name in ("located", "counts", "common", "hours", "tests", "strata"):
        con.execute(f"DROP TABLE {name}")


def add_hotspots(con):
    """Accidents in each square (0.01 degrees, about 1 km) and year, plus a name and position for each square.
    Every tie is settled alphabetically or by date, so names don't change between runs."""
    con.execute(r"""
        CREATE TEMP TABLE squares AS
        SELECT State AS state, floor(Start_Lat / 0.01)::INT AS row, floor(Start_Lng / 0.01)::INT AS col, year(Start_Time)::INT AS year, Source AS source,
               coalesce(City, 'Unknown') AS city, regexp_replace(Street, ' +[NSEW]$', '') AS street,
               count(*)::BIGINT AS n, sum(round(Start_Lat * 1000000)::BIGINT)::BIGINT AS lat, sum(round(Start_Lng * 1000000)::BIGINT)::BIGINT AS lng
        FROM raw GROUP BY ALL""")
    # Each square's most common city in each year, from its first data source
    con.execute("""
        CREATE TABLE hotspot_years AS
        WITH totals AS (SELECT state, "row", col, year, sum(n)::BIGINT AS n FROM squares GROUP BY ALL),
             cities AS (SELECT state, "row", col, year, city FROM (SELECT state, "row", col, year, source, city, sum(n)::BIGINT AS n FROM squares GROUP BY ALL)
                        QUALIFY row_number() OVER (PARTITION BY state, "row", col, year ORDER BY source, n DESC, city) = 1)
        SELECT state, "row", col, year, n, city FROM totals JOIN cities USING (state, "row", col, year) ORDER BY ALL""")
    # Name each square after its biggest entry: the year and data source with the most accidents
    con.execute("""
        CREATE TABLE hotspot_names AS
        WITH totals AS (SELECT state, "row", col, year, source, sum(n)::BIGINT AS n, sum(lat) / sum(n) / 1000000 AS lat, sum(lng) / sum(n) / 1000000 AS lng
                        FROM squares GROUP BY ALL),
             biggest AS (FROM totals QUALIFY row_number() OVER (PARTITION BY state, "row", col ORDER BY n DESC, year DESC, source) = 1),
             entries AS (SELECT squares.* FROM squares JOIN biggest USING (state, "row", col, year, source)),
             streets AS (SELECT state, "row", col, street FROM (SELECT state, "row", col, street, sum(n)::BIGINT AS n FROM entries WHERE street IS NOT NULL GROUP BY ALL)
                         QUALIFY row_number() OVER (PARTITION BY state, "row", col ORDER BY n DESC, street) = 1),
             cities AS (SELECT state, "row", col, city FROM (SELECT state, "row", col, city, sum(n)::BIGINT AS n FROM entries GROUP BY ALL)
                        QUALIFY row_number() OVER (PARTITION BY state, "row", col ORDER BY n DESC, city) = 1)
        SELECT state, "row", col, street, city, lat, lng FROM biggest JOIN cities USING (state, "row", col) LEFT JOIN streets USING (state, "row", col) ORDER BY ALL""")
    con.execute("DROP TABLE squares")
