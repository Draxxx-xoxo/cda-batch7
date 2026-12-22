import html
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

try:
    import folium  # only for the Hotspots map; the rest of the dashboard works without it
except ImportError:
    folium = None

import prepare

HERE = Path(__file__).parent
ACCIDENTS = HERE.parent / "data" / "clean" / "accidents_clean.parquet"  # the only data file

BLUE, ORANGE, GREY, PALE_BLUE = "#2a78d6", "#eb6834", "#a3a19b", "#b7d3f6"
# State map: legend label, tile color, text color
STATE_STEPS = [("No increase", "#f3e3da", "#333333"), ("<10%", "#dfebfd", "#1e293b"), ("10–<20%", "#c5dbfb", "#1e293b"), ("20–<30%", "#a5c7f8", "#1e293b"),
               ("30–<40%", "#82b0f4", "#1e293b"), ("40–<50%", "#5e96ee", "#1e293b"), ("50–<60%", "#3a79de", "white"), ("60–<80%", "#215bbd", "white"),
               ("80%+", "#103a86", "white"), ("Too little data", "#eeeeec", "#8a8984")]
STATE_EDGES = [-np.inf, 1, 10, 20, 30, 40, 50, 60, 80, np.inf]  # where each step starts, in whole %
WEATHER_GROUPS = {
    "Dry": ["Dry"],
    "Rain or storms": ["Light rain", "Rain", "Heavy rain", "Thunderstorm"],
    "Snow or ice": ["Snow/ice"],
    "Fog or haze": ["Fog/haze"],
    "Unknown": ["Unknown"],
}
ROAD_TYPES = ["Ordinary street or road", "Interstate", "US, state or other highway", "Freeway, expressway or toll road", "Parkway", "Unknown"]
NEARBY = {"signal": "Traffic signal", "crossing": "Crossing", "junction": "Junction", "stop_sign": "Stop sign", "roundabout": "Roundabout"}
FULL_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FIRST_YEAR, LAST_YEAR = 2016, 2023
BAD_WEATHER = ["Heavy rain", "Rain", "Snow/ice", "Thunderstorm", "Light rain", "Fog/haze"]

# Below these, a result is shown as "too little data" because it would mostly be noise
MIN_HOURS, MIN_STATIONS, MIN_STATE_HOURS = 100, 5, 200
MIN_TO_ACT = 1000  # accidents needed on the Explore page before it suggests an action
MIN_FOR_SHARE = 100  # accidents a state needs before its severe share is shown

STATE_NAMES = {
    "AL": "Alabama", "AZ": "Arizona", "AR": "Arkansas", "CA": "California", "CO": "Colorado", "CT": "Connecticut",
    "DE": "Delaware", "DC": "District of Columbia", "FL": "Florida", "GA": "Georgia", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania",
    "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah",
    "VT": "Vermont", "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}

# State map: the states in each row, with their column
STATE_GRID = {
    "ME": (11, 0),
    "VT": (10, 1), "NH": (11, 1),
    "WA": (1, 2), "ID": (2, 2), "MT": (3, 2), "ND": (4, 2), "MN": (5, 2), "WI": (6, 2), "MI": (7, 2), "NY": (9, 2), "MA": (10, 2), "RI": (11, 2),
    "OR": (1, 3), "NV": (2, 3), "WY": (3, 3), "SD": (4, 3), "IA": (5, 3), "IL": (6, 3), "IN": (7, 3), "OH": (8, 3), "PA": (9, 3), "NJ": (10, 3), "CT": (11, 3),
    "CA": (1, 4), "UT": (2, 4), "CO": (3, 4), "NE": (4, 4), "MO": (5, 4), "KY": (6, 4), "WV": (7, 4), "VA": (8, 4), "MD": (9, 4), "DE": (10, 4),
    "AZ": (2, 5), "NM": (3, 5), "KS": (4, 5), "AR": (5, 5), "TN": (6, 5), "NC": (7, 5), "SC": (8, 5), "DC": (9, 5),
    "OK": (4, 6), "LA": (5, 6), "MS": (6, 6), "AL": (7, 6), "GA": (8, 6),
    "TX": (4, 7), "FL": (9, 7),
}

st.set_page_config(page_title="US accidents and weather", page_icon="🚗", layout="wide")


# ---------- Data ----------

@st.cache_resource(max_entries=1, show_spinner="Preparing the data. This takes about 20 seconds the first time...")
def build_database(modified):  # `modified` makes a rebuilt file replace the cached one
    st.cache_data.clear()
    return prepare.build(ACCIDENTS)


def database():
    return build_database(ACCIDENTS.stat().st_mtime)


@st.cache_data(max_entries=200, show_spinner=False)
def query(sql, params=()):
    cursor = database().cursor()
    cursor.execute("USE store")  # a new cursor starts in DuckDB's empty default database
    return cursor.execute(sql, list(params)).df()


def table(name):
    return query(f"SELECT * FROM {name}")


def selected(data, use_states=True):
    """Keep the rows that match the state and year filters."""
    keep = data["year"].between(*years)
    if states and use_states:
        keep &= data["state"].isin(states)
    return data[keep]


def effect(rows, min_hours=MIN_HOURS):
    """Actual accidents (`bad`) vs those expected from matched normal hours (`ref`), as a % change with a 95% range."""
    by_station = rows.groupby("station")[["bad", "ref"]].sum().to_numpy()
    hours = int(rows["hours"].sum())
    if hours < min_hours or len(by_station) < MIN_STATIONS or by_station[:, 1].sum() == 0:
        return {"change": np.nan, "low": np.nan, "high": np.nan, "hours": hours}
    draws = by_station[np.random.default_rng(0).integers(0, len(by_station), (1000, len(by_station)))].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        low, high = np.nanpercentile(draws[:, 0] / draws[:, 1], [2.5, 97.5])
    return {"change": 100 * (by_station[:, 0].sum() / by_station[:, 1].sum() - 1), "low": 100 * (low - 1), "high": 100 * (high - 1), "hours": hours}


def effects(comparison, levels, use_filters=True):
    rows = table("weather_matches")
    rows = rows[rows["comparison"] == comparison]
    rows = selected(rows) if use_filters else rows
    return pd.DataFrame([{"level": level, **effect(rows[rows["level"] == level])} for level in levels])


# ---------- Chart helpers ----------

def more_or_fewer(change):
    """A % change in words."""
    return "about the same" if round(change) == 0 else f"{abs(change):.0f}% {'more' if change > 0 else 'fewer'}"


def more_fewer_bars(data, label):
    """Bars to the right for more accidents and to the left for fewer. Pale bars are not a clear difference."""
    data = data.assign(text=[more_or_fewer(c) if sure else "no clear difference" for c, sure in zip(data["change"], data["clear"])],
                       color=np.where(~data["clear"], "#d9d8d3", np.where(data["change"] > 0, ORANGE, BLUE)))
    low, high = min(data["change"].min(), 0), max(data["change"].max(), 0)
    room = 0.3 * (high - low or 1)  # for the text beside the bars
    x = alt.X("change:Q", axis=None, scale=alt.Scale(domain=[low - (room if low < 0 else 0), high + room], nice=False))
    base = alt.Chart(data).encode(
        x=x, y=alt.Y(f"{label}:N", sort=None, title=None, axis=alt.Axis(labelLimit=380, labelFontSize=14, ticks=False, domain=False)),
        tooltip=[alt.Tooltip(f"{label}:N", title="Compared"), alt.Tooltip("text:N", title="Accidents")])
    zero = alt.Chart(pd.DataFrame({"change": [0]})).mark_rule(color="#777777").encode(x=x)
    return alt.layer(
        base.mark_bar(size=24, cornerRadiusEnd=4).encode(color=alt.Color("color:N", scale=None)), zero,
        base.transform_filter("datum.change >= 0").mark_text(align="left", dx=8, fontSize=14).encode(text="text:N"),
        base.transform_filter("datum.change < 0").mark_text(align="right", dx=-8, fontSize=14).encode(text="text:N"),
    ).properties(height=42 * len(data)).configure_view(stroke=None)


def per_100_bars(data, baseline):
    """Accidents for every 100 in normal conditions. The first bar is the normal conditions themselves.
    Pale bars have a 95% range that includes no change."""
    clear = (data["low"] > 0) | (data["high"] < 0)
    data = data.assign(
        per_100=100 + data["change"], color=np.where(clear, BLUE, PALE_BLUE),
        text=[f"{100 + c:.0f}  ({c:+.0f}%)" if sure else f"{100 + c:.0f}  (no clear difference)" for c, sure in zip(data["change"], clear)],
        range=[f"{100 + lo:.0f} to {100 + hi:.0f}" for lo, hi in zip(data["low"], data["high"])])
    normal = pd.DataFrame([{"level": baseline, "per_100": 100, "color": GREY, "text": "100", "range": "Starting point"}])
    data = pd.concat([normal, data[["level", "per_100", "color", "text", "range"]]])
    base = alt.Chart(data).encode(
        y=alt.Y("level:N", sort=None, title=None, axis=alt.Axis(ticks=False, domain=False, labelFontSize=14, labelLimit=200)),
        x=alt.X("per_100:Q", axis=None, scale=alt.Scale(domain=[0, data["per_100"].max() * 1.45], nice=False)),
        tooltip=[alt.Tooltip("level:N", title="Conditions"), alt.Tooltip("per_100:Q", title="Accidents", format=".0f"), alt.Tooltip("range:N", title="Likely range")])
    line = alt.Chart(normal).mark_rule(color="#777777", strokeDash=[4, 4]).encode(x=alt.X("per_100:Q", axis=None))
    return (base.mark_bar(size=24, cornerRadiusEnd=4).encode(color=alt.Color("color:N", scale=None)) + line
            + base.mark_text(align="left", dx=8, fontSize=14).encode(text="text:N")).properties(height=42 * len(data)).configure_view(stroke=None)


def share_bars(data, label, height):
    """Horizontal bars of % share, labelled with the share and the count."""
    data = data.assign(text=[f"{share:.1f}%" if share >= 0.1 or n == 0 else "<0.1%" for share, n in zip(data["share"], data["n"])])
    base = alt.Chart(data).encode(
        y=alt.Y(f"{label}:N", sort=None, title=None, axis=alt.Axis(ticks=False, domain=False, labelLimit=260)),
        x=alt.X("share:Q", title="Share of accidents (%)", axis=alt.Axis(tickCount=5), scale=alt.Scale(domain=[0, max(data["share"].max(), 1) * 1.2], nice=False)),
        tooltip=[alt.Tooltip(f"{label}:N", title="Road" if label == "road" else "Nearby"), alt.Tooltip("n:Q", title="Accidents", format=","), alt.Tooltip("text:N", title="Share")])
    return (base.mark_bar(color=BLUE, size=20, cornerRadiusEnd=3) + base.mark_text(align="left", dx=6, fontSize=13).encode(text="text:N")).properties(height=height)


# ---------- Pages ----------

def too_little(data, label="level"):
    missing = data.loc[data["change"].isna(), label].tolist()
    if missing:
        st.caption(f"Too little data for this selection: {', '.join(missing)}.")


def action(text):
    """The call to action under a heading. Skipped when there is nothing the data supports."""
    if text:
        st.markdown(f":blue-background[:material/campaign: **Action:** {text}]")


def listing(names):
    names = list(names)
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"


def clock(hour):
    return f"{(hour - 1) % 12 + 1}{'am' if hour < 12 else 'pm'}"


def findings_page():
    st.title("Does weather affect car accidents?")
    overall = effects("any bad weather", ["wet"]).iloc[0]
    action(overall["low"] > 0 and "Use the forecast. Warn drivers and have response crews ready before rain, snow or storms arrive.")
    if pd.isna(overall["change"]):
        st.info(f"**There isn't enough data to judge {selection}.** Try more states or years.")
    elif overall["low"] > 0:
        st.markdown(f"**Yes. In {selection}, rain, snow and storms go with {overall['change']:.0f}% more accidents per hour than dry weather** (likely range {overall['low']:.0f}% to {overall['high']:.0f}%).")
    elif overall["high"] < 0:
        st.markdown(f"**No. In {selection}, rain, snow and storms go with {-overall['change']:.0f}% fewer accidents per hour than dry weather** (likely range {overall['low']:+.0f}% to {overall['high']:+.0f}%).")
    else:
        st.markdown(f"**No clear difference in {selection}.** Rain, snow and storms: {overall['change']:+.0f}% vs dry weather (likely range {overall['low']:+.0f}% to {overall['high']:+.0f}%).")

    weather = effects("weather", BAD_WEATHER)
    st.subheader("Which weather goes with the most accidents?")
    worst = weather[weather["low"] > 0].nlargest(3, "change")
    action(len(worst) and f"Give the strongest warnings for {listing(worst['level'].str.lower().replace('thunderstorm', 'thunderstorms'))}. {'It has' if len(worst) == 1 else 'They have'} the biggest increases.")
    st.markdown("Accidents for every 100 in **dry weather**")
    known = weather.dropna(subset=["change"]).sort_values("change", ascending=False)
    if len(known):
        st.altair_chart(per_100_bars(known, "Dry weather"), width="stretch")
    too_little(weather)
    st.caption("Hover over a bar for its likely range.")

    with st.expander("How do we know this isn't a fluke?"):
        rows = table("weather_matches")
        normal, wrong_week = (selected(rows[rows["comparison"] == c]) for c in ("weather", "wrong week"))
        splits = {"Real weather": normal, "Wrong week's weather": wrong_week}
        checks = pd.DataFrame({name: {w: effect(part[part["level"] == w])["change"] for w in BAD_WEATHER} for name, part in splits.items()})
        st.dataframe(checks.map(lambda v: "n/a" if pd.isna(v) else f"{round(v):+d}%"), width="stretch")

    left, right = st.columns(2, gap="large")
    for column, heading, comparison, levels, baseline, names in [
            (left, "Does more rain mean more accidents?", "rainfall", ["Trace-0.01", "0.01-0.05", "0.05-0.1", "0.1-0.25", "Over 0.25"], "No rain",
             ["Up to 0.01 inches", "0.01-0.05 inches", "0.05-0.1 inches", "0.1-0.25 inches", "Over 0.25 inches"]),
            (right, "Does seeing less far mean more accidents?", "visibility", ["6-10", "3-6", "1-3", "Under 1"], "10+ miles (clear)",
             ["6-10 miles", "3-6 miles", "1-3 miles", "Under 1 mile"])]:
        with column:
            st.subheader(heading)
            data = effects(comparison, levels).assign(level=names)
            clear = (data["low"] > 0).tolist()
            if comparison == "rainfall":
                action(f"Don't wait for heavy rain. Warn drivers when any rain is forecast: even the lightest goes with {data['change'][0]:.0f}% more accidents."
                       if clear[0] else any(clear) and "Warn drivers when rain is forecast.")
            else:
                limit = 6 if clear[1] else 3 if clear[2] else 1 if clear[3] else None
                action(limit and f"Tell drivers to slow down and leave more space when they can see less than {limit} mile{'s' if limit > 1 else ''} ahead.")
            st.markdown(f"Accidents for every 100 with **{baseline.lower()}**")
            if data["change"].notna().any():
                st.altair_chart(per_100_bars(data.dropna(subset=["change"]), baseline), width="stretch")
            too_little(data)

    st.subheader(f"Where does bad weather matter most? ({year_label})")
    rows = selected(table("weather_matches").query("comparison == 'any bad weather'"), use_states=False)
    by_state = pd.DataFrame([{"state": name, **effect(part, MIN_STATE_HOURS)} for name, part in rows.groupby("state")])
    grid = pd.DataFrame([(state, x, y) for state, (x, y) in STATE_GRID.items()], columns=["state", "x", "y"]).merge(by_state, on="state", how="left")
    grid["name"] = grid["state"].map(STATE_NAMES)
    grid["picked"] = grid["state"].isin(states)
    biggest = grid[(grid["low"] > 0) & (grid["picked"] | (not states))].nlargest(3, "change")
    action(len(biggest) and f"Plan for bad weather first in {listing(biggest['name'])}"
           + (", where accidents clearly rise." if states else ". The estimated increase is biggest there."))
    st.markdown("Increase in accidents per hour in rain, snow or storms. **Darker means a bigger increase.**")
    grid["text"] = grid["change"].map(lambda v: "" if pd.isna(v) else f"{v:+.0f}%")
    grid["range"] = [f"{lo:+.0f}% to {hi:+.0f}%" if pd.notna(lo) else "Too little data" for lo, hi in zip(grid["low"], grid["high"])]
    labels, fills, inks = zip(*STATE_STEPS)
    grid["step"] = pd.cut(grid["change"].round(), STATE_EDGES, right=False, labels=labels[:-1]).astype(object).fillna(labels[-1])
    grid["ink"] = grid["step"].map(dict(zip(labels, inks)))
    shown = [i for i, label in enumerate(labels) if (grid["step"] == label).any()]
    base = alt.Chart(grid).encode(
        x=alt.X("x:O", axis=None), y=alt.Y("y:O", axis=None),
        tooltip=[alt.Tooltip("name:N", title="State"), alt.Tooltip("step:N", title="Increase"), alt.Tooltip("range:N", title="Likely range")])
    tiles = base.mark_rect(cornerRadius=4, stroke="white", strokeWidth=3).encode(color=alt.Color(
        "step:N", scale=alt.Scale(domain=[labels[i] for i in shown], range=[fills[i] for i in shown]),
        legend=alt.Legend(title=None, orient="top", symbolType="square", symbolSize=250, labelFontSize=13)))
    outline = base.transform_filter("datum.picked").mark_rect(cornerRadius=4, filled=False, stroke=ORANGE, strokeWidth=3)
    ink = alt.Color("ink:N", scale=None)
    st.altair_chart((tiles + outline + base.mark_text(dy=-8, fontWeight="bold", fontSize=14).encode(text="state:N", color=ink)
                     + base.mark_text(dy=10, fontSize=13).encode(text="text:N", color=ink)).resolve_scale(color="independent"), width="stretch", height=540)
    st.caption("Hover over a state for its likely range.")


MEASURES = ["Accidents", "Severe accidents", "Severe share"]
MAP_BLUES = ["#e0ebfd", "#bcd5fb", "#8fb9f8", "#5a95f2", "#2a69de", "#123f9c"]
# States too small for a label: (center lat, lng), (label lat, lng)
SMALL_STATES = {"VT": ((44.1, -72.7), (46.5, -73.6)), "NH": ((43.6, -71.6), (43.2, -68.4)), "MA": ((42.3, -71.9), (42.0, -67.8)),
                "RI": ((41.6, -71.5), (40.7, -68.6)), "CT": ((41.6, -72.7), (39.8, -70.0)), "NJ": ((40.1, -74.6), (38.9, -71.3)),
                "DE": ((39.0, -75.5), (37.8, -72.1)), "MD": ((39.3, -76.7), (36.6, -73.0)), "DC": ((38.9, -77.0), (35.4, -73.9))}
MOVED_LABELS = {"FL": (28.3, -81.6), "LA": (31.0, -92.5), "MI": (43.3, -84.6)}  # odd shapes, where the middle is off the land


def measure_text(value, measure):
    return "n/a" if pd.isna(value) else f"{value:.1f}%" if measure == "Severe share" else f"{value:,.0f}"


def pick_state(code):
    """Set the States filter at the top of the page. A new map key clears the old click."""
    st.session_state["states"] = [code] if code else []
    st.session_state["map_version"] = st.session_state.get("map_version", 0) + 1


def map_click(key):
    points = st.session_state[key]["selection"]["points"]
    code = points[-1].get("location") if points else None
    if code in STATE_NAMES:
        pick_state(None if st.session_state["states"] == [code] else code)


def map_steps(values, measure):
    """Where the map's six color steps start, after the first. Counts shrink with the filters, so the steps do too."""
    if measure == "Severe share":
        return [10, 15, 20, 30, 40]
    sizes = [n * 10**power for power in range(3, -1, -1) for n in (10, 5, 2)]
    size = next((n for n in sizes if n * 50 <= values.max()), 1)
    return [size * n for n in (2, 5, 10, 25, 50)]


def step_legend(steps, measure):
    def short(n):
        return f"{n}%" if measure == "Severe share" else f"{n / 1000:g}k" if n >= 1000 else str(n)
    labels = [f"&lt;{short(steps[0])}", *(f"{short(a)}–&lt;{short(b)}" for a, b in zip(steps, steps[1:])), f"{short(steps[-1])}+"]
    keys = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px;white-space:nowrap"><span style="width:20px;height:13px;border-radius:4px;'
                   f'background:{color}"></span>{label}</span>' for color, label in zip(MAP_BLUES, labels))
    return f'<div style="display:flex;flex-wrap:wrap;gap:4px 14px;font-size:14px;color:#475569"><b>{measure}</b>{keys}</div>'


def zoom_area():
    """Longitude and latitude range around the picked states, or None to show the whole country."""
    if not states:
        return None
    west, east, south, north = query(f"SELECT min(lng), max(lng), min(lat), max(lat) FROM accidents WHERE state IN ({', '.join('?' * len(states))})", tuple(states)).iloc[0]
    if east - west > 30:
        return None
    # Room around the states, widened to the panel's shape. A degree of longitude shrinks towards the poles.
    middle = (south + north) / 2
    stretch = np.cos(np.radians(middle))
    width, height = max(1.3 * (east - west), 3), max(1.3 * (north - south), 3)  # not too close on tiny states
    width, height = max(width, 1.65 * height / stretch), max(height, width * stretch / 1.65)
    center = (west + east) / 2
    return [center - width / 2, center + width / 2], [middle - height / 2, middle + height / 2]


def state_map(by_state, measure, steps):
    """US map shaded in steps, with every state labeled. The picked states get an orange outline, and the map zooms to them."""
    zoom = zoom_area()
    by_state = by_state.assign(picked=by_state["state"].isin(states)).sort_values("picked")  # drawn last, so neighbors don't cover the outline
    step = pd.Series(np.searchsorted(steps, by_state[measure], side="right"), index=by_state.index).where(by_state[measure].notna())
    hover = [f"<b>{name}</b><br>{n:,} accidents<br>{severe:,} severe ({measure_text(share, 'Severe share')})"
             for name, n, severe, share in zip(by_state["name"], *(by_state[m] for m in MEASURES))]
    fig = go.Figure(go.Choropleth(
        locations=by_state["state"], locationmode="USA-states", z=step, zmin=0, zmax=5, text=hover, hovertemplate="%{text}<extra></extra>",
        colorscale=[[(i + end) / 6, color] for i, color in enumerate(MAP_BLUES) for end in (0, 1)], showscale=False,
        marker={"line": {"color": np.where(by_state["picked"], ORANGE, "white"), "width": np.where(by_state["picked"], 3, 1)}}))
    ink = dict(zip(by_state["state"], np.where(step >= 4, "white", "#1e293b")))
    inside = [code for code in by_state["state"] if code not in MOVED_LABELS and (zoom or code not in SMALL_STATES)]
    moved = [code for code in MOVED_LABELS if code in ink]
    fig.add_scattergeo(locations=inside, locationmode="USA-states", text=inside, mode="text", hoverinfo="skip", textfont={"size": 12, "color": [ink[c] for c in inside]})
    fig.add_scattergeo(lat=[MOVED_LABELS[c][0] for c in moved], lon=[MOVED_LABELS[c][1] for c in moved], text=moved, mode="text", hoverinfo="skip",
                       textfont={"size": 12, "color": [ink[c] for c in moved]})
    if not zoom:  # up close, every state has room for its own label
        lines = [point for center, label in SMALL_STATES.values() for point in (center, label, (None, None))]
        fig.add_scattergeo(lat=[p[0] for p in lines], lon=[p[1] for p in lines], mode="lines", line={"color": "#94a3b8", "width": 1}, hoverinfo="skip")
        fig.add_scattergeo(lat=[label[0] for _, label in SMALL_STATES.values()], lon=[label[1] for _, label in SMALL_STATES.values()], text=list(SMALL_STATES),
                           mode="text", textposition=["top center" if code == "VT" else "middle right" for code in SMALL_STATES], hoverinfo="skip",
                           textfont={"size": 12, "color": "#1e293b"})
    fig.update_layout(geo={"scope": "usa", "bgcolor": "rgba(0,0,0,0)", "showlakes": False, "showcoastlines": False, "showcountries": False, "showsubunits": False, "showland": True, "landcolor": "#eeeeec"},
                      margin={"l": 0, "r": 0, "t": 0, "b": 0}, height=470, dragmode=False, showlegend=False, paper_bgcolor="rgba(0,0,0,0)")
    if zoom:
        fig.update_geos(scope="north america", resolution=50, projection={"type": "mercator"}, lonaxis_range=zoom[0], lataxis_range=zoom[1], showframe=False)
    return fig


def state_section(where_everywhere, params_everywhere):
    """Map and state rankings side by side. Clicking a state in either one filters the whole dashboard."""
    by_state = query(f"SELECT state, count(*) AS n, count(*) FILTER (severity >= 3) AS severe FROM accidents WHERE {where_everywhere} GROUP BY state", params_everywhere)
    by_state = by_state.rename(columns={"n": "Accidents", "severe": "Severe accidents"})
    by_state["name"] = by_state["state"].map(STATE_NAMES)
    by_state["Severe share"] = (100 * by_state["Severe accidents"] / by_state["Accidents"]).where(by_state["Accidents"] >= MIN_FOR_SHARE)

    left, right = st.columns([1.95, 1], border=True)
    with right:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.subheader("State rankings", anchor=False)
            st.space("stretch")
            measure = st.selectbox("Ranking measure", MEASURES, label_visibility="collapsed", width=175, key="measure")
        ranked = by_state.sort_values([measure, "name"], ascending=[False, True]).reset_index(drop=True)
        top = ranked.dropna(subset=[measure]).head(7)
        st.caption(f"Top {len(top)} by {measure.lower()}")
        if measure == "Severe share":
            action("Check how each state's severity is rated before acting on this.")
        else:
            share = 100 * top[measure].head(3).sum() / max(by_state[measure].sum(), 1)
            action(not states and len(top) > 3 and f"Start with {listing(top['name'].head(3))}: {share:.0f}% of all {measure.lower()}.")
        highest = top[measure].max()
        with st.container(gap=None):
            for rank, row in top.iterrows():
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.button(f"{rank + 1}\u2003{row['name']}", type="tertiary", key=f"rank_{row['state']}", on_click=pick_state, args=(row["state"],))
                    st.space("stretch")
                    st.markdown(f"**{measure_text(row[measure], measure)}**", width="content")
                st.progress(float(row[measure] / highest) if highest else 0.0)
        with st.popover(f"View all {len(ranked)} areas", icon=":material/list:", width="stretch"):
            st.dataframe(ranked[["name", *MEASURES]], hide_index=True, column_config={
                "name": "State", "Accidents": st.column_config.NumberColumn(format="localized"),
                "Severe accidents": st.column_config.NumberColumn(format="localized"), "Severe share": st.column_config.NumberColumn(format="%.1f%%")})

    with left:
        with st.container(horizontal=True, vertical_alignment="center"):
            st.subheader("Where they happened", anchor=False)
        action("Pick your state to find the cities, roads and times to focus on." if not states
               else "Use the cities, roads and times below to choose where to focus.")
        if len(states) == 1:
            row = by_state[by_state["state"] == states[0]].iloc[0]
            st.caption(f"**{row['name']}**: {row['Accidents']:,} accidents, {row['Severe accidents']:,} severe ({measure_text(row['Severe share'], 'Severe share')}). Click it again to zoom out.")
        else:
            st.caption("Click a state to zoom in and filter the dashboard.")
        steps = map_steps(by_state[measure], measure)
        st.markdown(step_legend(steps, measure), unsafe_allow_html=True)
        key = f"us_map_{st.session_state.get('map_version', 0)}"
        st.plotly_chart(state_map(by_state, measure, steps), key=key, theme=None, on_select=lambda: map_click(key), selection_mode="points",
                        width="stretch", config={"displayModeBar": False, "scrollZoom": False})
        if states:
            st.button("Clear states", icon=":material/close:", on_click=pick_state, args=(None,))
    st.caption("Recorded accidents, not risk. Severe means a big disruption to traffic, not injuries.")


def explore_page():
    st.title("Explore the accidents")

    left, middle, right = st.columns([2, 2, 1])
    weather = left.multiselect("Weather", list(WEATHER_GROUPS), placeholder="All weather", key="weather")
    roads = middle.multiselect("Road type", ROAD_TYPES, placeholder="All roads", key="roads")
    light = right.selectbox("Light", ["Day and night", "Day", "Night"], key="light")

    where, params = ["year BETWEEN ? AND ?"], list(years)
    if weather:
        members = [m for w in weather for m in WEATHER_GROUPS[w]]
        where.append(f"weather IN ({', '.join('?' * len(members))})")
        params += members
    if roads:
        where.append(f"road IN ({', '.join('?' * len(roads))})")
        params += roads
    if light != "Day and night":
        where.append("light = ?")
        params.append(light)
    everywhere = " AND ".join(where), tuple(params)  # the state comparison ignores the States filter
    if states:
        where.append(f"state IN ({', '.join('?' * len(states))})")
        params += states
    where, params = " AND ".join(where), tuple(params)

    totals = query(f"""SELECT count(*) AS n, mode(hour) AS hour, 100 * avg((light = 'Night')::INT) AS night,
                       100 * avg((weather IN ('Light rain', 'Rain', 'Heavy rain', 'Thunderstorm', 'Snow/ice'))::INT) AS wet
                       FROM accidents WHERE {where}""", params).iloc[0]
    if totals["n"] == 0:
        st.info("No accidents match these filters. Try widening them.")
        st.stop()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Accidents", f"{int(totals['n']):,}", border=True)
    m2.metric("Hour with most accidents", f"{int(totals['hour']):02d}:00", border=True)
    m3.metric("In rain, storms or snow", f"{totals['wet']:.0f}%", border=True)
    m4.metric("After dark", "n/a" if pd.isna(totals["night"]) else f"{totals['night']:.0f}%", border=True)

    state_section(*everywhere)

    st.subheader("Cities with the most accidents")
    cities = query(f"SELECT city || ', ' || state AS city, count(*) AS n FROM accidents WHERE {where} AND city IS NOT NULL GROUP BY ALL ORDER BY n DESC, city LIMIT 10", params)
    action(totals["n"] >= MIN_TO_ACT and len(cities) > 3 and f"Run local safety campaigns in {listing(cities['city'].head(3).str.replace(', ', ' (') + ')')} first.")
    bars = alt.Chart(cities).encode(y=alt.Y("city:N", sort=None, title=None, axis=alt.Axis(ticks=False, domain=False, labelLimit=200)),
                                    x=alt.X("n:Q", axis=None, scale=alt.Scale(domain=[0, int(cities["n"].max()) * 1.15], nice=False)),
                                    tooltip=[alt.Tooltip("city:N", title="City"), alt.Tooltip("n:Q", title="Accidents", format=",")])
    st.altair_chart((bars.mark_bar(color=BLUE, size=18, cornerRadiusEnd=3)
                     + bars.mark_text(align="left", dx=5).encode(text=alt.Text("n:Q", format=","))).configure_view(stroke=None), width="stretch", height=300)

    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("What kind of road?")
        by_road = query(f"SELECT road, count(*) AS n FROM accidents WHERE {where} GROUP BY road ORDER BY n DESC", params)
        roads_known = by_road[by_road["road"] != "Unknown"]
        if totals["n"] >= MIN_TO_ACT and len(roads_known) > 1:
            top_road, top_share = roads_known["road"].iloc[0], 100 * roads_known["n"].iloc[0] / totals["n"]
            action(f"Don't only check highways. {top_share:.0f}% of these accidents were on ordinary streets and roads." if top_road == ROAD_TYPES[0]
                   else f"Put this road type first in safety checks: {top_road.lower()} ({top_share:.0f}% of these accidents).")
        st.altair_chart(share_bars(by_road.assign(share=100 * by_road["n"] / totals["n"]), "road", 270), width="stretch")
        st.caption("Estimated from street names.")
    with right:
        st.subheader("What was nearby?")
        counts = query(f"SELECT {', '.join(f'sum({c}::INT) AS {c}' for c in NEARBY)} FROM accidents WHERE {where}", params).iloc[0]
        nearby = pd.DataFrame({"feature": list(NEARBY.values()), "n": [int(counts[c]) for c in NEARBY]})
        nearby = nearby.assign(share=100 * nearby["n"] / totals["n"]).sort_values("n", ascending=False)
        near = nearby.head(2)
        action(totals["n"] >= MIN_TO_ACT and near["share"].min() >= 1 and
               f"Check {listing(near['feature'].str.lower() + 's')} first. They're the features most often near an accident.")
        st.altair_chart(share_bars(nearby, "feature", 270), width="stretch")

    st.subheader("When they happened")
    week = query(f"SELECT weekday, hour, count(*) AS n FROM accidents WHERE {where} GROUP BY ALL", params)
    week["day"] = week["weekday"].map(lambda d: DAYS[d - 1])
    peak = week.loc[week["n"].idxmax()]
    action(totals["n"] >= MIN_TO_ACT and f"Time patrols and driver reminders for the peak: {FULL_DAYS[peak['weekday'] - 1]} from {clock(peak['hour'])} to {clock((peak['hour'] + 1) % 24)}.")
    st.altair_chart(alt.Chart(week).mark_rect(stroke="white", strokeWidth=2).encode(
        x=alt.X("hour:O", title="Hour of day (local time)", axis=alt.Axis(labelAngle=0)), y=alt.Y("day:N", sort=DAYS, title=None),
        color=alt.Color("n:Q", title="Accidents", scale=alt.Scale(scheme="blues", zero=True)),
        tooltip=[alt.Tooltip("day:N", title="Day"), alt.Tooltip("hour:O", title="Hour"), alt.Tooltip("n:Q", title="Accidents", format=",")]),
        width="stretch", height=270)

    st.subheader("Accidents per month")
    months = query(f"SELECT date_trunc('month', date) AS month, count(*) AS n FROM accidents WHERE {where} GROUP BY 1 ORDER BY 1", params)
    st.altair_chart(alt.Chart(months).mark_line(color=BLUE, strokeWidth=2, point=alt.OverlayMarkDef(size=25, color=BLUE)).encode(
        x=alt.X("month:T", title=None, axis=alt.Axis(format="%Y", tickCount="year")), y=alt.Y("n:Q", title="Accidents"),
        tooltip=[alt.Tooltip("month:T", title="Month", format="%b %Y"), alt.Tooltip("n:Q", title="Accidents", format=",")]),
        width="stretch", height=260)
    st.caption("Recording changed over the years, so this isn't a trend.")


CLOCK_CHANGES = ["2016-11-06", "2017-11-05", "2018-11-04", "2019-11-03", "2020-11-01", "2021-11-07", "2022-11-06"]


def calendar_counts():
    """Accidents for each date (rows) and hour (columns) in the selection, with 0 where there were none."""
    data = table("hourly_counts")
    data = data.assign(date=pd.to_datetime(data["date"]))
    data = data.assign(year=data["date"].dt.year)
    recorded = selected(data, use_states=False)["date"].unique()  # days with any records nationally
    counts = selected(data).groupby(["date", "hour"])["n"].sum().unstack()
    return counts.reindex(index=sorted(recorded), columns=range(24)).fillna(0)


def clock_change(weekdays):
    """Change in each hour over the two weeks after the November clock change, relative to midday."""
    rows = []
    for day in pd.to_datetime(CLOCK_CHANGES):
        gap = (weekdays.index - day).days
        before, after = weekdays[(gap >= -14) & (gap < 0)].sum(), weekdays[(gap > 0) & (gap <= 14)].sum()
        midday = [11, 12, 13]
        if min(before[[17, 18]].min(), after[[17, 18]].min(), before[midday].sum(), after[midday].sum()) < 50:
            continue
        change = 100 * ((after / before) / (after[midday].sum() / before[midday].sum()) - 1)
        rows.append(pd.DataFrame({"hour": range(5, 21), "change": change.loc[5:20].to_numpy(), "year": day.year}))
    return pd.concat(rows).replace([np.inf, -np.inf], np.nan).dropna() if rows else pd.DataFrame(columns=["hour", "change", "year"])


def factors_page():
    st.title("What else goes with more accidents?")

    calendar = calendar_counts()
    daily = calendar.sum(axis=1)
    weekdays = calendar[calendar.index.day_of_week < 5]
    weekend = daily.index.day_of_week >= 5
    clocks = clock_change(weekdays if states != ["AZ"] else weekdays.iloc[:0])  # Arizona keeps the same time all year
    middle = clocks.groupby("hour", as_index=False)["change"].median()
    hourly = weekdays.mean()
    enough = daily.sum() >= 2000
    weather = effects("weather", ["Heavy rain", "Snow/ice", "Light rain", "Fog/haze"]).set_index("level")
    unclear = weather.index[(weather["low"] <= 0) & (weather["high"] >= 0)]
    weather = weather["change"]

    def against_late_morning(hours):
        return 100 * (hourly[hours].mean() / hourly[[10, 11]].mean() - 1) if enough else np.nan

    factors = pd.DataFrame([
        ("Heavy rain, vs dry weather", weather["Heavy rain"]),
        ("Snow/ice, vs dry weather", weather["Snow/ice"]),
        ("Light rain, vs dry weather", weather["Light rain"]),
        ("Fog/haze, vs dry weather", weather["Fog/haze"]),
        ("Morning rush, vs late morning", against_late_morning([7, 8])),
        ("Evening rush, vs late morning", against_late_morning([16, 17])),
        ("Evenings that turn dark, vs still light", middle.loc[middle["hour"].isin([17, 18]), "change"].mean() if len(middle) else np.nan),
        ("Weekend, vs weekday", 100 * (daily[weekend].mean() / daily[~weekend].mean() - 1) if enough else np.nan),
    ], columns=["factor", "change"])
    known = factors.dropna().sort_values("change", ascending=False)
    known["clear"] = ~known["factor"].isin([f"{level}, vs dry weather" for level in unclear])
    rush = factors.set_index("factor")["change"][["Morning rush, vs late morning", "Evening rush, vs late morning"]]
    times = [time for time, change in zip(["7-9am", "4-6pm"], rush) if change > 20]
    action(times and f"Have patrols and tow trucks ready at rush hour ({listing(times)}), and encourage people to travel at quieter times.")
    st.markdown(":orange[**Orange means more accidents**], :blue[**blue means fewer**]")
    if len(known):
        st.altair_chart(more_fewer_bars(known, "factor"), width="stretch")
    too_little(factors, "factor")
    st.caption("Rush hour mostly reflects more cars on the road.")


SQUARE = ["state", "row", "col"]  # a square is 0.01 degrees, about 1 km
TOP_SHARE = 0.05
MAP_SPOTS = 1000


def next_year_test(data, year):
    """Share of the next year's accidents in this year's hotspots, or None if there is too little data."""
    now = data[data["year"] == year].set_index(SQUARE)[["n", "city"]]
    later = data[data["year"] == year + 1].set_index(SQUARE)["n"]
    if len(now) < 200 or now["n"].sum() < 1000 or later.sum() < 1000:
        return None
    now["later"] = later.reindex(now.index).fillna(0)
    # Weight 1 for squares in the top 5%. Squares tied at the cutoff share the remaining places.
    ties = now.groupby("n").size().sort_index(ascending=False)
    weight = now["n"].map(((TOP_SHARE * len(now) - (ties.cumsum() - ties)) / ties).clip(0, 1))
    same_city = now.groupby(["state", "city"])["later"].transform("mean")
    return {"year": year + 1, HOT: 100 * (weight * now["later"]).sum() / later.sum(), RANDOM: 100 * (weight * same_city).sum() / later.sum()}


HOT, RANDOM = "Last year's hotspots", "Random squares, same cities"


@st.cache_data(max_entries=50, show_spinner="Finding hotspots...")
def hotspots(states, years):
    """The year-ahead tests, and the squares that were hotspots in every selected year."""
    where = f"WHERE state IN ({', '.join('?' * len(states))})" if states else ""
    data = query(f"SELECT * FROM hotspot_years {where}", states)
    data = data[data["year"].between(*years)]
    tests = [next_year_test(data, year) for year in range(years[0], years[1])]
    tests = pd.DataFrame([t for t in tests if t], columns=["year", HOT, RANDOM])

    # 2023 only has three months, so it only counts when it is the only year picked
    full = data if years[0] == LAST_YEAR else data[data["year"] < LAST_YEAR]
    yearly = full.pivot_table(index=SQUARE, columns="year", values="n", aggfunc="sum", fill_value=0)
    cutoff = yearly.apply(lambda n: max(5, n[n > 0].quantile(1 - TOP_SHARE)))
    spots = yearly[(yearly >= cutoff).all(axis=1)]
    names = query(f"SELECT * FROM hotspot_names {where}", states).set_index(SQUARE)
    spots = names.join(pd.DataFrame({"n": spots.sum(axis=1), "by_year": spots.to_numpy().tolist()}, index=spots.index), how="inner")
    spots = spots.reset_index().sort_values(["n", *SQUARE], ascending=[False, True, True, True], ignore_index=True)
    spots["street"] = spots["street"].fillna("Unnamed road")
    return tests, spots, len(yearly), int(yearly.to_numpy().sum())


def hotspot_map(spots):
    view = folium.Map(location=[38.5, -96], zoom_start=4, tiles="OpenStreetMap", prefer_canvas=True, zoom_snap=0.25)
    size = 11 if states else 5
    for rank, spot in enumerate(spots.itertuples(), 1):
        folium.CircleMarker([spot.lat, spot.lng], radius=size * (0.4 + 0.6 * spot.n / spots["n"].max()), color="#7a1f0a", weight=0.5,
                            fill_color=ORANGE, fill_opacity=0.75,
                            tooltip=f"#{rank} {html.escape(spot.street)}, {html.escape(spot.city)}, {spot.state}: {spot.n:,} accidents").add_to(view)
    if states:
        view.fit_bounds([[spots["lat"].min(), spots["lng"].min()], [spots["lat"].max(), spots["lng"].max()]], max_zoom=12)
    else:
        view.fit_bounds([[25, -124.5], [49, -67]])
    return view.get_root().render()


def hotspots_page():
    st.title("Can last year's hotspots predict this year's accidents?")
    tests, spots, squares, accidents = hotspots(tuple(states), tuple(years))
    if years[0] == years[1]:
        st.info(f"**Pick at least two years to test a prediction.** Below are the hotspots in {selection}.")
    elif not len(tests):
        st.info(f"**There isn't enough data to test a prediction for {selection}.** Try more states or years.")
    else:
        low, high = round(tests[HOT].min()), round(tests[HOT].max())
        verdict = "Yes" if (tests[HOT] > 1.5 * tests[RANDOM]).all() else "Only partly"
        action(verdict == "Yes" and "Use last year's hotspots to decide where to do road safety checks this year.")
        st.markdown(f"**{verdict}. In {selection}, the 5% of squares with the most accidents in one year had {f'{low}%' if low == high else f'{low}-{high}%'} of the next "
                    f"year's accidents.** A square is about 1 km across.")

    full_years = years[0] if years[0] == min(years[1], LAST_YEAR - 1) or years[0] == LAST_YEAR else f"{years[0]}-{min(years[1], LAST_YEAR - 1)}"
    several = isinstance(full_years, str)
    m1, m2, m3 = st.columns(3)
    m1.metric("Hotspots every year" if several else "Hotspots", f"{len(spots):,}", border=True, help=f"The 5% of squares with the most accidents {'in every year, ' if several else 'in '}{full_years}.")
    m2.metric("Their share of all squares", f"{100 * len(spots) / squares:.1f}%" if squares else "n/a", border=True, help="Out of squares with at least one accident.")
    m3.metric("Their share of all accidents", f"{100 * spots['n'].sum() / accidents:.0f}%" if accidents else "n/a", border=True)

    if not len(spots):
        st.info("No square was a hotspot in every year you picked.")
        return
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Places that are hotspots every year" if several else "Where the hotspots are")
        action("Inspect these places first. Look for things you can fix, such as signs, lighting or road layout.")
        if folium:
            st.iframe(hotspot_map(spots.head(MAP_SPOTS)), height=520)
        else:
            st.info("The map needs the folium package, which isn't installed. The list of hotspots is on the right.")
        shown = f"The {MAP_SPOTS:,} hotspots with the most accidents, out of {len(spots):,}" if len(spots) > MAP_SPOTS else f"All {len(spots):,} hotspots"
        st.caption(f"{shown}, {full_years}. Hover for the road.")
    with right:
        st.subheader("Hotspots with the most accidents")
        action(f"Start with {spots['street'][0]} in {spots['city'][0]}, {spots['state'][0]}: {spots['n'][0]:,} accidents.")
        listed = spots.head(100).assign(place=lambda d: d["city"] + ", " + d["state"])
        columns = {"street": st.column_config.TextColumn("Road", width=130), "place": st.column_config.TextColumn("City", width=115),
                   "n": st.column_config.NumberColumn("Accidents", format="localized", width=75)}
        if several:
            columns["by_year"] = st.column_config.BarChartColumn("Each year", y_min=0, width=110)
        st.dataframe(listed[list(columns)], hide_index=True, width="stretch", height=520, column_config=columns)
    st.caption("Recorded accidents, not risk per driver.")


# ---------- Layout ----------

def reset_filters():
    st.session_state["states"], st.session_state["years"] = [], (FIRST_YEAR, LAST_YEAR)
    for name in ("weather", "roads", "light"):  # the Explore page's own filters
        st.session_state.pop(name, None)


findings = st.Page(findings_page, title="Weather findings", icon=":material/rainy:", default=True)
explore = st.Page(explore_page, title="Explore the map", icon=":material/map:", url_path="explore")
spots_page = st.Page(hotspots_page, title="Hotspots", icon=":material/location_on:", url_path="hotspots")
factors = st.Page(factors_page, title="Other factors", icon=":material/schedule:", url_path="factors")
page = st.navigation([findings, explore, spots_page, factors], position="top")
# These filters sit above every page and keep their values when you switch page
st.session_state.setdefault("years", (FIRST_YEAR, LAST_YEAR))
with st.container(border=True):
    left, middle, right = st.columns([3, 3, 1], gap="medium", vertical_alignment="bottom")
    states = left.multiselect("States", list(STATE_NAMES), format_func=STATE_NAMES.get, placeholder="All states", key="states")
    years = middle.slider("Years", FIRST_YEAR, LAST_YEAR, key="years")
    right.button("Reset", on_click=reset_filters, width="stretch")

year_label = str(years[0]) if years[0] == years[1] else f"{years[0]}-{years[1]}"
place_label = "all states" if not states else ", ".join(STATE_NAMES[s] for s in states) if len(states) <= 3 else f"{len(states)} states"
selection = f"{place_label}, {year_label}"
if not ACCIDENTS.exists():
    st.error("The accident data isn't on this computer. Run `src/fetch_and_clean.ipynb` to create `accidents_clean.parquet`.")
    st.stop()
page.run()
st.divider()
st.caption("These are links, not proof of cause, and the actions are ideas to test. Data, methods and limits: `documentation.md`.")