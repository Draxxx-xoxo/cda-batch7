"""
Day 10 Starter Streamlit App (`CDA-P11`): Singapore Taxi Supply Live Operations Screen
Run with:
    streamlit run starter/day10/app_starter.py
"""
from pathlib import Path
import json
import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

st.set_page_config(
    page_title="SG Taxi Supply Operations Desk",
    page_icon="🚕",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Subtle dark-mode CSS polish for KPI cards, dividers, and spacing
st.markdown("""
<style>
    .block-container {
        padding-top: 1.6rem;
        padding-bottom: 2.5rem;
    }
    div[data-testid="stMetric"] {
        background: rgba(30, 41, 59, 0.45);
        border: 1px solid rgba(148, 163, 184, 0.18);
        border-radius: 12px;
        padding: 14px 18px;
    }
    div[data-testid="stMetric"] label {
        font-size: 0.82rem !important;
        color: #94A3B8 !important;
        letter-spacing: 0.02em;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.75rem !important;
        font-weight: 700 !important;
    }
    .ops-subtitle {
        color: #94A3B8;
        font-size: 0.92rem;
        margin-top: -0.6rem;
        margin-bottom: 1.1rem;
    }
</style>
""", unsafe_allow_html=True)

REPO_ROOT = Path.cwd()
while not (REPO_ROOT / "data").exists() and REPO_ROOT != REPO_ROOT.parent:
    REPO_ROOT = REPO_ROOT.parent
DATA_DIR = REPO_ROOT / "data/raw/day10_datasets"

REGION_COLOR_MAP = {
    "Central Region": "#14B8A6",     # Vibrant Teal
    "East Region": "#F97316",        # Vivid Tangerine
    "North Region": "#3B82F6",       # Electric Blue
    "North-East Region": "#FACC15",  # Crisp Amber
    "West Region": "#A855F7",        # Bright Violet
    "Offshore / Other": "#94A3B8",   # Muted Slate
}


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
            t.timestamp_sgt AS ts_local,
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


def normalize_region(name: str) -> str:
    s = str(name).strip().upper()
    return s if s.endswith("REGION") else f"{s} REGION"


def point_in_ring(lon: float, lat: float, ring: list) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / (yj - yi + 1e-15) + xi
        ):
            inside = not inside
        j = i
    return inside


def point_in_geometry(lon: float, lat: float, geom: dict) -> bool:
    if geom["type"] == "Polygon":
        return point_in_ring(lon, lat, geom["coordinates"][0])
    if geom["type"] == "MultiPolygon":
        return any(point_in_ring(lon, lat, poly[0]) for poly in geom["coordinates"])
    return False


# ==============================================================================
# LOAD & PREPARE DATA (PRESERVE +08:00 SGT & NULL GAPS)
# ==============================================================================
df, pts_df, geojson = load_ops_data()
regions = sorted(df["region"].unique())

df_sgt = df.copy()
df_sgt["ts_local"] = pd.to_datetime(df_sgt["ts_local"]).dt.tz_convert("Asia/Singapore")

full_hours = pd.date_range(
    start=df_sgt["ts_local"].min(),
    end=df_sgt["ts_local"].max(),
    freq="1h",
    tz="Asia/Singapore",
)
spine_index = pd.MultiIndex.from_product([full_hours, regions], names=["ts_local", "region"])
df_spine = (
    df_sgt.set_index(["ts_local", "region"])
    .reindex(spine_index)
    .reset_index()
    .sort_values(["region", "ts_local"])
)
df_spine["rolling_24h_taxis"] = (
    df_spine.groupby("region")["available_taxis"]
    .transform(lambda s: s.rolling(24, min_periods=1).mean())
)

# ==============================================================================
# HEADER
# ==============================================================================
st.title("🚕 Singapore Taxi Supply Operations Desk")
st.markdown(
    '<div class="ops-subtitle">'
    'Live supply & weather monitoring · Source: data.gov.sg Taxi Availability & NEA Rainfall (+08:00 SGT) · '
    'Missing API readings preserved as NULL gaps'
    '</div>',
    unsafe_allow_html=True,
)

# ==============================================================================
# SIDEBAR FILTERS
# ==============================================================================
st.sidebar.header("🎛️ Operations Filters")

selected_regions = st.sidebar.multiselect(
    "Planning Regions",
    options=regions,
    default=regions,
)

min_date = df_spine["ts_local"].dt.date.min()
max_date = df_spine["ts_local"].dt.date.max()
date_range = st.sidebar.date_input(
    "Date Range (SGT)",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)

day_type = st.sidebar.radio(
    "Day Type",
    options=["All Days", "Weekdays (Mon–Fri)", "Weekends (Sat–Sun)"],
)

hour_range = st.sidebar.slider(
    "Hour Window (SGT)",
    min_value=0,
    max_value=23,
    value=(0, 23),
    format="%02d:00",
)

st.sidebar.markdown("---")
st.sidebar.subheader("🌧️ Weather Settings")
rain_threshold = st.sidebar.slider(
    "Rain Threshold (mm/hr)",
    min_value=0.1,
    max_value=2.0,
    value=0.2,
    step=0.1,
)
rain_filter = st.sidebar.radio(
    "Weather Condition",
    options=[
        "All Hours",
        f"Dry Only (< {rain_threshold:.1f} mm)",
        f"Raining Only (>= {rain_threshold:.1f} mm)",
    ],
)

st.sidebar.markdown("---")
st.sidebar.caption("Tip: Set Hour Window to **07:00–09:00** for AM Peak or **17:00–19:00** for PM Peak.")

# ==============================================================================
# APPLY FILTERS
# ==============================================================================
if not selected_regions:
    st.warning("Please select at least one planning region in the sidebar.")
    st.stop()

filtered_df = df_spine[df_spine["region"].isin(selected_regions)].copy()

# Time mask (used for NULL hour count so it reflects the selected window accurately)
time_mask = pd.Series(True, index=filtered_df.index)
if isinstance(date_range, tuple) and len(date_range) == 2:
    start_d, end_d = date_range
    time_mask &= (filtered_df["ts_local"].dt.date >= start_d) & (filtered_df["ts_local"].dt.date <= end_d)
elif isinstance(date_range, tuple) and len(date_range) == 1:
    time_mask &= filtered_df["ts_local"].dt.date == date_range[0]

is_weekday = filtered_df["ts_local"].dt.dayofweek < 5
if day_type == "Weekdays (Mon–Fri)":
    time_mask &= is_weekday
elif day_type == "Weekends (Sat–Sun)":
    time_mask &= ~is_weekday

time_mask &= filtered_df["ts_local"].dt.hour.between(hour_range[0], hour_range[1])

# Full mask adds weather filter
mask = time_mask.copy()
if rain_filter.startswith("Dry Only"):
    mask &= filtered_df["rainfall_mm"].notna() & (filtered_df["rainfall_mm"] < rain_threshold)
elif rain_filter.startswith("Raining Only"):
    mask &= filtered_df["rainfall_mm"].notna() & (filtered_df["rainfall_mm"] >= rain_threshold)

filtered_df["display_taxis"] = filtered_df["available_taxis"].where(mask, np.nan)

# Tag latest taxi points using sg_planning_regions.geojson ONLY for classification & labels
pts_tagged = pts_df.copy()
lat_col = next(c for c in pts_tagged.columns if c.lower() in ["lat", "latitude"])
lon_col = next(c for c in pts_tagged.columns if c.lower() in ["lon", "lng", "longitude"])
existing_reg = next((c for c in pts_tagged.columns if "region" in c.lower()), None)

geo_key = next(
    k for k in geojson["features"][0]["properties"].keys()
    if "region" in k.lower() or "name" in k.lower()
)
region_geoms = {}
centroids = {}

for feat in geojson["features"]:
    norm_name = normalize_region(feat["properties"][geo_key])
    geom = feat["geometry"]
    region_geoms[norm_name] = geom
    coords = (
        geom["coordinates"][0]
        if geom["type"] == "Polygon"
        else max((p[0] for p in geom["coordinates"]), key=len)
    )
    centroids[norm_name] = (
        sum(pt[1] for pt in coords) / len(coords),
        sum(pt[0] for pt in coords) / len(coords),
    )

if existing_reg:
    pts_tagged["Region"] = pts_tagged[existing_reg].apply(lambda r: normalize_region(r).title())
else:
    def assign_region(row):
        lon, lat = row[lon_col], row[lat_col]
        for reg_name, geom in region_geoms.items():
            if point_in_geometry(lon, lat, geom):
                return reg_name.title()
        return "Offshore / Other"

    pts_tagged["Region"] = pts_tagged.apply(assign_region, axis=1)

selected_norms = {normalize_region(r) for r in selected_regions}
filtered_pts = pts_tagged[
    pts_tagged["Region"].apply(lambda r: normalize_region(r) in selected_norms)
].copy()

# ==============================================================================
# KPI STRIP (4 CARDS)
# ==============================================================================
combined_window = filtered_df[time_mask].copy()
valid_taxis = filtered_df["display_taxis"].dropna()

null_hours = int(
    combined_window.groupby("ts_local")["available_taxis"]
    .apply(lambda s: s.isna().all())
    .sum()
)

# Compute overall rain impact delta for the KPI card
hourly_sum_w = (
    combined_window.groupby("ts_local", as_index=False)
    .agg(
        total_taxis=("available_taxis", lambda s: s.sum(min_count=1)),
        rainfall_mm=("rainfall_mm", "mean"),
    )
    .dropna(subset=["total_taxis", "rainfall_mm"])
)
dry_mean_all = hourly_sum_w.loc[hourly_sum_w["rainfall_mm"] < rain_threshold, "total_taxis"].mean()
rain_mean_all = hourly_sum_w.loc[hourly_sum_w["rainfall_mm"] >= rain_threshold, "total_taxis"].mean()
rain_delta_pct = (
    ((rain_mean_all - dry_mean_all) / dry_mean_all) * 100
    if pd.notna(dry_mean_all) and pd.notna(rain_mean_all) and dry_mean_all > 0
    else None
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("Avg Available Taxis", f"{valid_taxis.mean():,.0f}" if len(valid_taxis) else "N/A")
k2.metric("Live Snapshot Fleet", f"{len(filtered_pts):,} taxis")
k3.metric(
    f"Rain Impact (>= {rain_threshold:.1f} mm)",
    f"{rain_delta_pct:+.1f}%" if rain_delta_pct is not None else "N/A",
    delta=f"vs. dry baseline" if rain_delta_pct is not None else None,
    delta_color="normal",
)
k4.metric("Missing API Hours (NULL)", f"{null_hours} hrs")

st.markdown("")

# ==============================================================================
# ROW 1: (LEFT) Available Taxis Line Chart  |  (RIGHT) Day & Hour Heatmap
# ==============================================================================
col_ts, col_heat = st.columns([1.28, 1.0], gap="large")

with col_ts:
    st.subheader("Available Taxis by Region & Total (+08:00 SGT)")
    total_ts = (
        filtered_df.groupby("ts_local", as_index=False)["display_taxis"]
        .sum(min_count=1)
        .assign(region="Total Selected")
    )
    ts_plot_df = pd.concat(
        [filtered_df[["ts_local", "region", "display_taxis"]], total_ts],
        ignore_index=True,
    )

    fig_ts = px.line(
        ts_plot_df,
        x="ts_local",
        y="display_taxis",
        color="region",
        color_discrete_map={**REGION_COLOR_MAP, "Total Selected": "#F8FAFC"},
        labels={"ts_local": "Timestamp (SGT, +08:00)", "display_taxis": "Available Taxis", "region": ""},
    )
    fig_ts.update_traces(connectgaps=False, line=dict(width=1.8))
    fig_ts.update_traces(
        line=dict(color="#F8FAFC", width=3.0),
        selector=dict(name="Total Selected"),
    )
    fig_ts.update_layout(
        height=460,
        hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=95, b=40, l=20, r=20),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
        ),
        xaxis=dict(
            showgrid=False,
            rangeselector=dict(
                x=0.0,
                xanchor="left",
                y=1.22,
                yanchor="top",
                bgcolor="rgba(30, 41, 59, 0.8)",
                activecolor="#14B8A6",
                buttons=[
                    dict(count=24, label="24h", step="hour", stepmode="backward"),
                    dict(count=3, label="3d", step="day", stepmode="backward"),
                    dict(count=7, label="7d", step="day", stepmode="backward"),
                    dict(step="all", label="All 14d"),
                ],
            ),
            rangeslider=dict(visible=True, thickness=0.07),
        ),
        yaxis=dict(gridcolor="rgba(148, 163, 184, 0.16)"),
    )
    st.plotly_chart(fig_ts, use_container_width=True)

with col_heat:
    st.subheader("Avg Available Taxis by Day & Hour (SGT)")
    hourly_totals = (
        filtered_df.groupby("ts_local", as_index=False)["available_taxis"]
        .sum(min_count=1)
    )
    hourly_totals["day_name"] = hourly_totals["ts_local"].dt.strftime("%a")
    hourly_totals["hour_sgt"] = hourly_totals["ts_local"].dt.hour

    day_order = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    pivot_heat = (
        hourly_totals.pivot_table(index="day_name", columns="hour_sgt", values="available_taxis", aggfunc="mean")
        .reindex(day_order)
        .reindex(columns=range(24))
    )

    fig_heat = px.imshow(
        pivot_heat,
        x=[f"{h:02d}:00" for h in range(24)],
        y=day_order,
        color_continuous_scale=[
            [0.0, "#0F172A"],   # Deep slate (low)
            [0.25, "#1E3A8A"],  # Navy
            [0.55, "#0284C7"],  # Ocean blue
            [0.8, "#14B8A6"],   # Vibrant teal
            [1.0, "#99F6E4"],   # Bright aqua (peak)
        ],
        aspect="auto",
        labels=dict(x="Hour (SGT)", y="Day", color="Avg Taxis"),
    )
    fig_heat.update_traces(xgap=1.8, ygap=1.8)
    fig_heat.update_layout(
        height=460,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=45, b=40, l=40, r=20),
        xaxis=dict(tickangle=-45),
    )
    st.plotly_chart(fig_heat, use_container_width=True)

st.divider()

# ==============================================================================
# ROW 2 (FULL WIDTH): Singapore Available Taxis by Planning Region Map
# ==============================================================================
st.subheader("Singapore Available Taxis by Planning Region")

fig_map = px.scatter_map(
    filtered_pts,
    lat=lat_col,
    lon=lon_col,
    color="Region",
    color_discrete_map=REGION_COLOR_MAP,
    center={"lat": 1.355, "lon": 103.825},
    zoom=10.8,
    map_style="carto-positron",
    opacity=0.88,
    hover_data={lat_col: ":.4f", lon_col: ":.4f"},
)
fig_map.update_traces(marker=dict(size=5.8))

visible_centroids = {r: c for r, c in centroids.items() if r in selected_norms}
label_lats = [c[0] for c in visible_centroids.values()]
label_lons = [c[1] for c in visible_centroids.values()]
label_names = [r.title().replace(" Region", "") for r in visible_centroids]

fig_map.add_trace(
    go.Scattermap(
        lat=label_lats,
        lon=label_lons,
        mode="text",
        text=label_names,
        textfont=dict(size=12, color="#0F172A", weight="bold"),
        hoverinfo="skip",
        showlegend=False,
    )
)

fig_map.update_layout(
    height=560,
    paper_bgcolor="rgba(0,0,0,0)",
    margin=dict(t=45, b=20, l=10, r=10),
    legend=dict(
        orientation="h",
        yanchor="bottom",
        y=1.01,
        xanchor="left",
        x=0.0,
        title_text="",
    ),
)
st.plotly_chart(fig_map, use_container_width=True)

st.divider()

# ==============================================================================
# ROW 3: (LEFT) Total Taxis vs. Rainfall Over Time  |  (RIGHT) Summary Table
# ==============================================================================
col_rain_ts, col_table = st.columns([1.25, 1.0], gap="large")

combined_ts = (
    filtered_df.groupby("ts_local", as_index=False)
    .agg(
        total_taxis=("display_taxis", lambda s: s.sum(min_count=1)),
        rainfall_mm=("rainfall_mm", "mean"),
    )
    .sort_values("ts_local")
)

with col_rain_ts:
    st.subheader("Total Available Taxis vs. Rainfall Over Time (+08:00 SGT)")

    fig_rain_taxi = make_subplots(specs=[[{"secondary_y": True}]])

    fig_rain_taxi.add_trace(
        go.Bar(
            x=combined_ts["ts_local"],
            y=combined_ts["rainfall_mm"],
            name="Rainfall (mm)",
            marker=dict(
                color="rgba(56, 189, 248, 0.55)",
                line=dict(color="rgba(14, 165, 233, 0.9)", width=0.5),
            ),
            hovertemplate="%{y:.1f} mm<extra>Rainfall</extra>",
        ),
        secondary_y=True,
    )

    fig_rain_taxi.add_trace(
        go.Scatter(
            x=combined_ts["ts_local"],
            y=combined_ts["total_taxis"],
            name="Total Available Taxis",
            mode="lines",
            line=dict(color="#F97316", width=2.6),
            connectgaps=False,
            hovertemplate="%{y:,.0f} taxis<extra>Total Taxis</extra>",
        ),
        secondary_y=False,
    )

    fig_rain_taxi.update_layout(
        height=460,
        hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=95, b=40, l=20, r=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
        xaxis=dict(
            title="Timestamp (SGT, +08:00)",
            showgrid=False,
            rangeselector=dict(
                x=0.0,
                xanchor="left",
                y=1.22,
                yanchor="top",
                bgcolor="rgba(30, 41, 59, 0.8)",
                activecolor="#14B8A6",
                buttons=[
                    dict(count=24, label="24h", step="hour", stepmode="backward"),
                    dict(count=3, label="3d", step="day", stepmode="backward"),
                    dict(count=7, label="7d", step="day", stepmode="backward"),
                    dict(step="all", label="All 14d"),
                ],
            ),
            rangeslider=dict(visible=True, thickness=0.07),
        ),
    )

    fig_rain_taxi.update_yaxes(
        title_text="Total Available Taxis",
        title_font=dict(color="#F97316"),
        tickfont=dict(color="#FB923C"),
        gridcolor="rgba(148, 163, 184, 0.16)",
        secondary_y=False,
    )
    fig_rain_taxi.update_yaxes(
        title_text="Rainfall (mm)",
        title_font=dict(color="#38BDF8"),
        tickfont=dict(color="#38BDF8"),
        showgrid=False,
        secondary_y=True,
    )

    st.plotly_chart(fig_rain_taxi, use_container_width=True)

with col_table:
    st.subheader("Regional Supply & Rain Impact Summary")

    summary_base = combined_window.dropna(subset=["available_taxis"]).copy()

    reg_stats = (
        summary_base.groupby("region", as_index=False)
        .agg(
            avg_taxis=("available_taxis", "mean"),
            peak_taxis=("available_taxis", "max"),
            low_taxis=("available_taxis", "min"),
        )
    )

    dry_avg = (
        summary_base[summary_base["rainfall_mm"].notna() & (summary_base["rainfall_mm"] < rain_threshold)]
        .groupby("region")["available_taxis"]
        .mean()
        .rename("dry_avg")
    )
    rain_avg = (
        summary_base[summary_base["rainfall_mm"].notna() & (summary_base["rainfall_mm"] >= rain_threshold)]
        .groupby("region")["available_taxis"]
        .mean()
        .rename("rain_avg")
    )

    live_counts = (
        filtered_pts.groupby("Region")
        .size()
        .rename("live_now")
        .reset_index()
    )
    live_counts["region_norm"] = live_counts["Region"].apply(normalize_region)

    table_df = (
        reg_stats.merge(dry_avg, on="region", how="left")
        .merge(rain_avg, on="region", how="left")
        .assign(region_norm=lambda d: d["region"].apply(normalize_region))
        .merge(live_counts[["region_norm", "live_now"]], on="region_norm", how="left")
    )

    table_df["rain_diff_pct"] = (
        (table_df["rain_avg"] - table_df["dry_avg"]) / table_df["dry_avg"] * 100
    )

    display_table = table_df[[
        "region",
        "live_now",
        "avg_taxis",
        "dry_avg",
        "rain_avg",
        "rain_diff_pct",
        "low_taxis",
        "peak_taxis",
    ]].sort_values("avg_taxis", ascending=False)

    max_avg = float(display_table["avg_taxis"].max()) if len(display_table) else 1.0

    st.dataframe(
        display_table,
        use_container_width=True,
        hide_index=True,
        height=390,
        column_config={
            "region": st.column_config.TextColumn("Region"),
            "live_now": st.column_config.NumberColumn("Live Now", format="%d"),
            "avg_taxis": st.column_config.ProgressColumn(
                "Avg Taxis",
                format="%.0f",
                min_value=0,
                max_value=max_avg,
            ),
            "dry_avg": st.column_config.NumberColumn("Dry Avg", format="%.0f"),
            "rain_avg": st.column_config.NumberColumn("Rain Avg", format="%.0f"),
            "rain_diff_pct": st.column_config.NumberColumn("Rain Δ (%)", format="%+.1f%%"),
            "low_taxis": st.column_config.NumberColumn("Min", format="%.0f"),
            "peak_taxis": st.column_config.NumberColumn("Max", format="%.0f"),
        },
    )
    st.caption(
        f"Rain Δ (%) = percentage change in mean available taxis during raining hours (>= {rain_threshold:.1f} mm) "
        f"vs. dry hours (< {rain_threshold:.1f} mm) within the selected window."
    )