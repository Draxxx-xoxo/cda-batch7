# US accidents and weather: documentation

How the dashboard's numbers are made, and what they can and can't tell you. All figures are for all states, 2016 to March 2023, unless stated.

## Main findings

| Finding | Result | Idea to test |
|---|---|---|
| **Bad weather** | 51% more accidents per hour in rain, snow or storms than expected in dry weather (likely range 45% to 58%) | Warn drivers and ready response crews when bad weather is forecast |
| **Same hotspots every year** | The 5% of places with the most accidents in one year had 32-44% of the next year's | Start road safety checks at the places that come back every year |
| **Dark evenings** | About 25% more accidents from 5pm to 7pm when the November clock change makes those hours dark | Time campaigns and street lighting checks for early November |

These are links, not proof of cause. The data doesn't show whether any of the actions would reduce accidents.

## Running it

- **Live dashboard:** `uv run streamlit run app/app.py` (from the capstone folder)
- **Offline copy:** open `report/capstone_report.html`. To rebuild it: `quarto render report/capstone_report.qmd`
- **Data file:** the dashboard needs only `data/clean/accidents_clean.parquet`. `app/prepare.py` builds everything else in memory, which takes about 20 seconds at startup.
- **Rebuild the data:** run `fetch_and_clean.ipynb`. Run `weather_analysis.ipynb` to redo the analysis and charts. The offline copy's text and tables are typed in, so check them afterwards.

## Data

The [US Accidents dataset](https://www.kaggle.com/datasets/sobhanmoosavi/us-accidents) from Kaggle covers 48 states and DC. Alaska and Hawaii aren't in it.

| | Rows |
|---|--:|
| Raw | 7,728,394 |
| Exact duplicates removed | 117,695 |
| **Clean** | **7,610,699** |

**Cleaning.** Only rows that were identical except for their ID were removed. Impossible weather readings were blanked and the accident was kept. City names, wind directions and ZIP codes were made consistent. Durations over 30 days were left blank. Missing values were not filled in.

**Sources.** Records come from three feeds that the dataset only calls `Source1` (55%), `Source2` (43%) and `Source3` (1%).

### Weather groups

| Group | Weather descriptions |
|---|---|
| Light rain, rain, heavy rain | Rain, drizzle and showers, split by "light" and "heavy" |
| Thunderstorm | Thunder, T-storm, tornado, funnel cloud |
| Snow/ice | Snow, sleet, ice, wintry mix, freezing rain, hail |
| Fog/haze | Fog, mist, haze, smoke, dust |
| Dry | Everything else, including cloudy and windy |

"Bad weather" means rain, snow/ice or thunderstorms. Fog/haze is not included.

## Weather: actual vs expected

About 87% of accidents happen in dry weather, but that is because most hours are dry. To be fair, we compare accidents **per hour**, at the same place and time.

1. Count the accidents at each weather station in each hour, including hours with none.
2. Take an hour's weather from the hours just before and after it. Both must agree. If two kinds of weather tie within an hour, the first alphabetically is used, so every computer gets the same result.
3. Match each bad-weather hour with dry hours at the same station, year and month, hour of day, and weekday or weekend.
4. **Expected accidents** = average accidents per matched dry hour × number of bad-weather hours.
5. **Result** = actual ÷ expected.

For all bad weather: 77,792 actual ÷ 51,459 expected = 1.51, or **+51%**.

| Weather | Change | Likely range |
|---|--:|--:|
| Heavy rain | +114% | +86% to +151% |
| Rain | +89% | +71% to +110% |
| Snow/ice | +85% | +74% to +99% |
| Thunderstorm | +41% | +32% to +54% |
| Light rain | +33% | +29% to +37% |
| Fog/haze | 0% | -3% to +3% (no clear difference) |

**Likely ranges** are 95% ranges, from recalculating 1,000 times with a random mix of stations.

**Rainfall and visibility** use the same method. Rainfall is the amount in each weather reading. The estimate for over 0.25 inches is lower than for 0.1-0.25 inches, but its range is wide. Low visibility often comes with rain or snow, so it isn't a separate effect.

### Is it a fluke?

This is the **placebo test**. We redid the comparison using the weather from a week later, which can't affect today's accidents. The increases mostly disappear (0.92 to 1.11, where 1 is no difference), so they are linked to the weather at the time.

### State map

- +50% means 150 accidents in bad weather for every 100 expected. It doesn't show which state has the most accidents.
- A state needs at least **200 matched bad-weather hours** and **5 weather stations**. With all years selected, 26 areas pass and 23 are grey.
- Grey means too little data, not that weather has no effect.
- Ranges are wide for some states, so small differences between two states may not be real.

## Hotspots

The map is split into squares of 0.01 degrees, about 1 km across.

- **Hotspot:** a square in the top 5% for accidents that year, among squares with any accident.
- **Hotspot every year:** in the top 5%, with at least 5 accidents, in every full year selected. There are 2,057 for 2016-2022: 0.5% of squares, with 18% of accidents. 2023 only has three months, so it is left out unless it is the only year picked.
- **Prediction test:** pick one year's hotspots, then count their share of the next year's accidents. The result was 32-44% in seven tests. The same number of random squares in the same cities would have 10-17%.
- The road shown is the most common street name in that square.

## Other factors

Each bar has its own comparison, so the order is only a rough guide.

| Bar | Compared with |
|---|---|
| Weather | Matched dry hours, as above |
| Morning rush (7-9am) and evening rush (4-6pm) | Late morning (10am-noon) on weekdays |
| Evenings that turn dark (5-7pm) | The two weeks before the November clock change, relative to midday |
| Weekend | Weekdays |

Rush hour mostly reflects more cars on the road.

**Dark evenings.** When the clocks go back, 5-7pm turns dark overnight while work and school times stay the same. Weekday accidents rose 22% for 5-6pm and 27% for 6-7pm compared with midday. Both hours rose in all 7 years from 2016 to 2022. Arizona doesn't change its clocks.

**Severity.** `Severity` runs from 1 to 4 and measures disruption to **traffic**, not injuries. "Severe" means 3 or 4. The sources rate it very differently: `Source1` went from 34% severe in 2018 to under 3% from 2021. Because of this, the dashboard doesn't compare severity in bad and dry weather.

## Explore page

- Maps and rankings count **recorded accidents**, not risk. Busy places always stand out.
- States can't be compared fairly on severe share, because the sources rate severity differently.
- Road type is estimated from the street name. Some highways are recorded under local names, so their share is probably a little low.
- An accident can be near several road features, or none. Roundabouts are marked on only 248 accidents, so they may be rarely recorded rather than safe.
- Monthly totals don't show whether accidents are rising. Recording changed over the years and some months have missing days.

## Limits

- **Cause.** Everything here is a link between conditions and accidents.
- **Risk per driver.** There is no traffic volume, so results are per hour or per place, not per car.
- **Drivers and vehicles.** Speeding, alcohol, phone use, driver age and vehicle condition aren't recorded.
- **Injuries.** Harm to people isn't recorded.
- **Quiet areas.** The weather comparison needs accidents in the hours just before and after, so it mostly reflects busy places.
- **Small selections.** The fewer states and years you pick, the more the numbers move by chance.
- **Duplicates.** The same crash reported differently by two sources may still be counted twice.
