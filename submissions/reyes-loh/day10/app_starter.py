"""
Day 10 Streamlit App (`CDA-P11`): Singapore Taxi Supply Live Operations Screen
Run with:
    streamlit run submissions/<team>/day10/app_starter.py
"""
from pathlib import Path
import json
import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="SG Taxi Supply Operations Desk", page_icon="🚕", layout="wide")

# Automatically locate the project root using this Python file's location
APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR
while not (REPO_ROOT / "data").exists() and REPO_ROOT != REPO_ROOT.parent:
    REPO_ROOT = REPO_ROOT.parent
DATA_DIR = REPO_ROOT / "data" / "raw" / "day10_datasets"

REGION_COLORS = {"Central": "#0072B2", "East": "#E69F00", "North": "#009E73",
                 "North-East": "#CC79A7", "West": "#56B4E9"}
SG_CENTER = {"lat": 1.35, "lon": 103.82}


@st.cache_data(ttl=300)
def load_ops_data():
    """Read the raw files ONCE; filters later reuse this cached result."""
    taxi_path = (DATA_DIR / "taxi_hourly_14d.csv").as_posix()
    rain_path = (DATA_DIR / "rainfall_hourly_14d.csv").as_posix()
    pts_path = DATA_DIR / "taxi_latest_points.csv"
    geo_path = DATA_DIR / "sg_planning_regions.geojson"

    con = duckdb.connect()
    # Timestamps read as text so +08:00 is never converted
    con.execute(f"""CREATE TABLE taxi AS SELECT * FROM read_csv('{taxi_path}', header=true,
                    types={{'timestamp_sgt': 'VARCHAR'}})""")
    con.execute(f"""CREATE TABLE rain AS SELECT * FROM read_csv('{rain_path}', header=true,
                    types={{'timestamp_sgt': 'VARCHAR'}})""")

    df = con.execute("""
        WITH totals AS (                      -- one islandwide total per hour
            SELECT timestamp_sgt, ANY_VALUE(total_islandwide) AS total,
                   SUBSTR(timestamp_sgt, 12, 2) AS hour_of_day
            FROM taxi GROUP BY timestamp_sgt
        ),
        usual AS (                            -- usual total for each hour of day
            SELECT hour_of_day, MEDIAN(total) AS usual_total FROM totals GROUP BY hour_of_day
        ),
        outages AS (                          -- under 40% of usual = API outage
            SELECT t.timestamp_sgt FROM totals t JOIN usual u USING (hour_of_day)
            WHERE t.total < 0.4 * u.usual_total
        ),
        clean AS (                            -- outage hours become NULL, never 0
            SELECT timestamp_sgt, region,
                   CASE WHEN timestamp_sgt IN (SELECT timestamp_sgt FROM outages)
                        THEN NULL ELSE available_taxis END AS available_taxis
            FROM taxi
        )
        SELECT c.timestamp_sgt, c.region, c.available_taxis,
               r.rainfall_mm,
               COALESCE(r.rainfall_mm >= 0.2, FALSE) AS is_raining,
               CASE WHEN c.available_taxis IS NULL THEN NULL
                    ELSE AVG(c.available_taxis) OVER (
                         PARTITION BY c.region ORDER BY c.timestamp_sgt
                         ROWS BETWEEN 23 PRECEDING AND CURRENT ROW)
               END AS rolling_24h
        FROM clean c
        LEFT JOIN rain r USING (timestamp_sgt)
        ORDER BY c.timestamp_sgt, c.region
    """).df()
    df["timestamp_sgt"] = pd.to_datetime(df["timestamp_sgt"])      # stays +08:00
    df["date"] = df["timestamp_sgt"].dt.date

    pts_df = pd.read_csv(pts_path)
    with open(geo_path, "r", encoding="utf-8") as f:
        geojson = json.load(f)
    return df, pts_df, geojson


df, pts_df, geojson = load_ops_data()

st.title("🚕 Live Operations Screen: Singapore Taxi Supply")
st.caption("Source: data.gov.sg Taxi Availability & NEA Rainfall Feeds (+08:00 SGT) · "
           "Missing API readings preserved as NULL gaps")

# ---------- Sidebar filters ----------
st.sidebar.header("Operations Desk Filters")
regions = sorted(df["region"].unique())
selected_regions = st.sidebar.multiselect("Select Planning Regions", options=regions, default=regions)

min_d, max_d = df["date"].min(), df["date"].max()
date_range = st.sidebar.date_input("Date range (SGT)", value=(min_d, max_d),
                                   min_value=min_d, max_value=max_d)
rain_filter = st.sidebar.radio("Weather Condition",
                               options=["All Hours", "Dry Only (< 0.2 mm)", "Raining Only (>= 0.2 mm)"])

if not selected_regions:
    st.warning("Select at least one region in the sidebar.")
    st.stop()
if not isinstance(date_range, (tuple, list)) or len(date_range) != 2:
    st.info("Pick an end date to finish the date range.")
    st.stop()
start_d, end_d = date_range

# ---------- Apply filters (in memory, no re-reading files) ----------
base = df[df["region"].isin(selected_regions) & df["date"].between(start_d, end_d)]
view = base
if rain_filter.startswith("Dry"):
    view = base[~base["is_raining"]]
elif rain_filter.startswith("Raining"):
    view = base[base["is_raining"]]

if view.empty:
    st.warning("No hours match these filters. Try a wider date range or 'All Hours'.")
    st.stop()

# ---------- KPI cards ----------
hourly_total = view.groupby("timestamp_sgt")["available_taxis"].sum(min_count=1)
dry_avg = base.loc[~base["is_raining"]].groupby("timestamp_sgt")["available_taxis"].sum(min_count=1).mean()
rain_avg = base.loc[base["is_raining"]].groupby("timestamp_sgt")["available_taxis"].sum(min_count=1).mean()
missing_hours = view.loc[view["available_taxis"].isna(), "timestamp_sgt"].nunique()

k1, k2, k3, k4 = st.columns(4)
k1.metric("Avg available taxis / hour", f"{hourly_total.mean():,.0f}")
k2.metric("Rainy hours (≥ 0.2 mm)", f"{base.loc[base['is_raining'], 'timestamp_sgt'].nunique()}")
if pd.notna(rain_avg) and pd.notna(dry_avg):
    k3.metric("Supply in rain vs dry", f"{rain_avg:,.0f}", f"{100 * (rain_avg / dry_avg - 1):+.1f}% vs dry")
else:
    k3.metric("Supply in rain vs dry", "No rainy hours")
k4.metric("Missing hours (API outage)", f"{missing_hours}")

# ---------- 1. Hourly taxi supply + 24h rolling trend ----------
ts = view.sort_values("timestamp_sgt")
fig_ts = px.line(
    ts, x="timestamp_sgt", y="available_taxis", color="region",
    color_discrete_map=REGION_COLORS,
    labels={"timestamp_sgt": "Time (SGT)", "available_taxis": "Available taxis", "region": "Region"},
    title="Hourly taxi supply (faint) and 24-hour rolling trend (bold); gaps = missing API readings",
)
fig_ts.update_traces(opacity=0.25, line={"width": 1}, showlegend=False)
for region, g in ts.groupby("region"):
    fig_ts.add_scatter(x=g["timestamp_sgt"], y=g["rolling_24h"], mode="lines", name=region,
                       line={"color": REGION_COLORS[region], "width": 3})
fig_ts.update_traces(connectgaps=False)              # applies to every line
fig_ts.update_xaxes(rangeslider_visible=True)
fig_ts.update_yaxes(rangemode="tozero")
fig_ts.update_layout(template="simple_white", hovermode="x unified", height=450)
st.plotly_chart(fig_ts, width="stretch")

# ---------- Dry vs Rain + Map ----------
left, right = st.columns(2)

with left:
    comp = (base.assign(weather=base["is_raining"].map({True: "Rain", False: "Dry"}))
            .groupby(["region", "weather"], as_index=False)["available_taxis"].mean())
    fig_bar = px.bar(
        comp, x="region", y="available_taxis", color="weather", barmode="group",
        color_discrete_map={"Dry": "#BFC5CC", "Rain": "#0072B2"},
        labels={"available_taxis": "Avg available taxis per hour", "region": "", "weather": ""},
        title="Dry vs rain: average taxis per hour by region",
    )
    fig_bar.update_layout(template="simple_white", height=450)
    st.plotly_chart(fig_bar, width="stretch")

with right:
    pts = pts_df[pts_df["region"].isin(selected_regions)]
    map_type = st.radio("Map view", ["Taxi points", "Region totals"], horizontal=True)
    snapshot = pd.to_datetime(pts_df["timestamp_sgt"].iloc[0]).strftime("%d %b, %I:%M %p SGT")
    if map_type == "Taxi points":
        fig_map = px.scatter_map(
            pts, lat="lat", lon="lon", color="region", color_discrete_map=REGION_COLORS,
            center=SG_CENTER, zoom=9.8, map_style="carto-positron", opacity=0.6, height=400,
            title=f"Available taxis right now ({snapshot})",
        )
        fig_map.update_traces(marker={"size": 5})
    else:
        counts = pts.groupby("region", as_index=False).size().rename(columns={"size": "available_taxis"})
        fig_map = px.choropleth_map(
            counts, geojson=geojson, locations="region", featureidkey="properties.region",
            color="available_taxis", color_continuous_scale="Blues",
            range_color=(0, counts["available_taxis"].max()),
            center=SG_CENTER, zoom=9.8, map_style="carto-positron", opacity=0.6, height=400,
            labels={"available_taxis": "Available taxis"},
            title=f"Available taxis per region ({snapshot})",
        )
    fig_map.update_layout(margin={"l": 0, "r": 0, "t": 40, "b": 0})
    st.plotly_chart(fig_map, width="stretch")

# ---------- 4. Regional summary table ----------
st.subheader("Regional summary")
summary = (base.groupby("region")
           .agg(avg_taxis=("available_taxis", "mean"),
                min_taxis=("available_taxis", "min"),
                max_taxis=("available_taxis", "max"),
                missing_hours=("available_taxis", lambda x: int(x.isna().sum())))
           .reset_index())
dry = base[~base["is_raining"]].groupby("region")["available_taxis"].mean()
rain = base[base["is_raining"]].groupby("region")["available_taxis"].mean()
summary["avg_dry"] = summary["region"].map(dry)
summary["avg_rain"] = summary["region"].map(rain)
summary["rain_vs_dry_pct"] = 100 * (summary["avg_rain"] / summary["avg_dry"] - 1)
summary["taxis_now"] = summary["region"].map(pts_df["region"].value_counts())
summary = summary.sort_values("avg_taxis", ascending=False)
st.dataframe(
    summary, hide_index=True, width="stretch",
    column_config={
        "region": "Region",
        "avg_taxis": st.column_config.NumberColumn("Avg taxis / hour", format="%.0f"),
        "min_taxis": st.column_config.NumberColumn("Lowest", format="%.0f"),
        "max_taxis": st.column_config.NumberColumn("Highest", format="%.0f"),
        "missing_hours": "Missing hours",
        "avg_dry": st.column_config.NumberColumn("Avg (dry)", format="%.0f"),
        "avg_rain": st.column_config.NumberColumn("Avg (rain)", format="%.0f"),
        "rain_vs_dry_pct": st.column_config.NumberColumn("Rain vs dry", format="%+.1f%%"),
        "taxis_now": st.column_config.NumberColumn("Taxis now (snapshot)", format="%d"),
    },
)

st.caption("Notes: rain is an islandwide average, not per region. Hours whose islandwide total is "
           "under 40% of the usual for that hour are treated as API outages (NULL). Maps show one "
           "snapshot; region boundaries are approximate rectangles.")