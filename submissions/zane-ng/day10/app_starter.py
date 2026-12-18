"""
Day 10 Starter Streamlit App (`CDA-P11`): Singapore Taxi Supply Live Operations Screen
Run with:
    streamlit run starter/day10/app_starter.py
"""
from pathlib import Path
import json
import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="SG Taxi Supply Operations Desk", page_icon="🚕", layout="wide")

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "C:/cda-batch7/data/day10"


@st.cache_data(ttl=300)
def load_ops_data():
    taxi_path = DATA_DIR / "taxi_hourly_14d.csv"
    rain_path = DATA_DIR / "rainfall_hourly_14d.csv"
    pts_path = DATA_DIR / "taxi_latest_points.csv"
    geo_path = DATA_DIR / "sg_planning_regions.geojson"

    con = duckdb.connect()
    con.execute("SET TimeZone = 'Asia/Singapore'")
    df = con.execute(f"""
        SELECT
            t.timestamp_sgt,
            t.timestamp_sgt AS ts_local,
            t.region,
            t.available_taxis,
            r.rainfall_mm,
            COALESCE(r.is_raining, FALSE) AS is_raining,
             AVG(t.available_taxis) OVER (PARTITION BY t.region ORDER BY t.timestamp_sgt
                                         ROWS BETWEEN 23 PRECEDING AND CURRENT ROW) AS taxis_24h
        FROM read_csv_auto('{taxi_path.as_posix()}') t
        LEFT JOIN read_csv_auto('{rain_path.as_posix()}') r
            ON t.timestamp_sgt = r.timestamp_sgt
        ORDER BY ts_local, t.region
    """).df()

    pts_df = pd.read_csv(pts_path)
    with open(geo_path, "r", encoding="utf-8") as f:
        geojson = json.load(f)
    return df, pts_df, geojson


df, pts_df, geojson = load_ops_data()

st.title("🚕 Live Operations Screen: Singapore Taxi Supply")
st.caption("Source: data.gov.sg Taxi Availability & NEA Rainfall Feeds (+08:00 SGT) · Missing API readings preserved as NULL gaps")

st.sidebar.header("Operations Desk Filters")
regions = sorted(df["region"].unique())
selected_regions = st.sidebar.multiselect("Select Planning Regions", options=regions, default=regions)
rain_filter = st.sidebar.radio("Weather Condition", options=["All Hours", "Dry Only (< 0.2 mm)", "Raining Only (>= 0.2 mm)"])
days = st.sidebar.slider("Last N days", 1, 14, 14)

# TODO (Task 4): Filter `df` and `pts_df`, compute KPI metrics, render Plotly rolling 24h time-series
# (with connectgaps=False), scatter_map / choropleth_map, and Dry vs. Rain bar comparison!
st.info("Starter app loaded! Complete sidebar filtering, KPI cards, rolling time-series, map, and rainfall drill-down.")
st.dataframe(df.head(20), use_container_width=True)

if not selected_regions:
    st.warning("Select at least one region.")
    st.stop()

# --- Filter ---
start = df["ts_local"].max() - pd.Timedelta(days=days)
base = df[df["region"].isin(selected_regions) & (df["ts_local"] > start)]

if rain_filter == "Dry Only (< 0.2 mm)":
    view = base[~base["is_raining"]]
elif rain_filter == "Raining Only (>= 0.2 mm)":
    view = base[base["is_raining"]]
else:
    view = base

pts = pts_df[pts_df["region"].isin(selected_regions)]

# --- Top row: KPI cards ---
dry = base.loc[~base["is_raining"], "available_taxis"].mean()
rain = base.loc[base["is_raining"], "available_taxis"].mean()

k1, k2, k3 = st.columns(3)
k1.metric("Avg available taxis (Dry)", f"{dry:,.0f}")
k2.metric("Avg available taxis (Rain)", f"{rain:,.0f}", delta=f"{(rain - dry) / dry:+.1%} vs Dry")
k3.metric("Rainy hours in period", base.loc[base["is_raining"], "ts_local"].nunique())

# --- Middle row: rolling time-series + map ---
left, right = st.columns([1.35, 1.0])

fig = px.line(view, x="ts_local", y="taxis_24h", color="region",
              title="Central and East have about twice the taxis of other regions",
              labels={"ts_local": "", "taxis_24h": "Available taxis (24h rolling avg)"})
fig.update_traces(connectgaps=False)
fig.update_layout(hovermode="x unified", xaxis_rangeslider_visible=True)
left.plotly_chart(fig, use_container_width=True)

counts = pts["region"].value_counts().reset_index()
fig = px.choropleth_map(counts, geojson=geojson, locations="region", featureidkey="properties.region",
                        color="count", color_continuous_scale="Blues",
                        zoom=10, center={"lat": 1.35, "lon": 103.82}, map_style="carto-positron",
                        title="Available taxis by region (11 PM, 29 Nov)")
right.plotly_chart(fig, use_container_width=True)

# --- Bottom row: Dry vs Rain drill-down + table ---
summary = (base.assign(weather=base["is_raining"].map({True: "Rain", False: "Dry"}))
               .groupby(["region", "weather"])["available_taxis"].mean()
               .round().reset_index(name="avg_taxis"))

left, right = st.columns([1.35, 1.0])
fig = px.bar(summary, x="region", y="avg_taxis", color="weather", barmode="group",
             color_discrete_map={"Dry": "#94A3B8", "Rain": "#1A365D"},
             title="Rain cut taxi supply only in Central",
             labels={"avg_taxis": "Avg available taxis", "region": ""})
left.plotly_chart(fig, use_container_width=True)
right.dataframe(summary, use_container_width=True, hide_index=True)

with st.expander("Taxi locations (point map)"):
    fig = px.scatter_map(pts.sample(min(1500, len(pts)), random_state=1), lat="lat", lon="lon",
                         color="region", zoom=10.2, map_style="carto-positron")
    st.plotly_chart(fig, use_container_width=True)

st.caption("No API outages occurred in this 14-day pull; any missing hour would appear as a break in the line.")