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

APP_DIR = Path.cwd()
REPO_ROOT = APP_DIR
while not (REPO_ROOT / "data").exists() and REPO_ROOT != REPO_ROOT.parent:
    REPO_ROOT = REPO_ROOT.parent

DATA_DIR = REPO_ROOT / "data/day10_datasets"


@st.cache_data(ttl=300)
def load_ops_data():
    taxi_path = DATA_DIR / "taxi_hourly_14d.csv"
    rain_path = DATA_DIR / "rainfall_hourly_14d.csv"
    pts_path = DATA_DIR / "taxi_latest_points.csv"
    geo_path = DATA_DIR / "sg_planning_regions.geojson"

    con = duckdb.connect()
    df = con.execute(f"""
        SELECT
            t.timestamp_sgt,
            STRPTIME(SUBSTR(t.timestamp_sgt, 1, 19), '%Y-%m-%dT%H:%M:%S') AS ts_local,
            t.region,
            t.available_taxis,
            r.rainfall_mm,
            COALESCE(r.is_raining, FALSE) AS is_raining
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

# TODO (Task 4): Filter `df` and `pts_df`, compute KPI metrics, render Plotly rolling 24h time-series
# (with connectgaps=False), scatter_map / choropleth_map, and Dry vs. Rain bar comparison!
st.info("Starter app loaded! Complete sidebar filtering, KPI cards, rolling time-series, map, and rainfall drill-down.")
st.dataframe(df.head(20), use_container_width=True)
