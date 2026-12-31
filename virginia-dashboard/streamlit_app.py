"""Labor Market Tracker for Virginia. Run with:  streamlit run streamlit_app.py"""
import sys
import threading
from pathlib import Path

import pandas as pd
import streamlit as st


@st.cache_resource(show_spinner=False)
def import_lock():
    """One lock for all visitors, so nobody imports the modules while they are being replaced."""
    return threading.Lock()


# After an update is published, Streamlit can run this new file with the old dashboard modules still in memory.
# Forget them when their files have changed, so these imports always match this file.
with import_lock():
    newest_change = max(f.stat().st_mtime_ns for f in (Path(__file__).parent / "dashboard").glob("*.py"))
    if getattr(sys.modules.get("dashboard"), "LOADED", None) != newest_change:
        for name in [m for m in list(sys.modules) if m.split(".")[0] == "dashboard"]:
            del sys.modules[name]
    from dashboard import charts, data, style
    from dashboard.theme import KOFI, SERIES

st.set_page_config(page_title="Virginia Labor Market Tracker", page_icon=":material/bar_chart:", layout="wide",
                   initial_sidebar_state=320)  # menu width in pixels, so the title fits on one line

FIRST = pd.Timestamp("2007-01-01")
RANGES = {"Last 2 years": 24, "Last 5 years": 60, "Last 10 years": 120, "Since 2007": None, "Custom": None}


# ---------- Formatting ----------
def minus(text):
    return text.replace("-", "\u2212")


def people(value):
    return "Not published" if pd.isna(value) else minus(f"{value:,.0f}")


def people_short(value):
    return f"{value / 1e6:.2f}M" if value >= 1e6 else people(value)


def signed(value):
    return people(value) if pd.isna(value) or value <= 0 else "+" + people(value)


def dollars(value):
    return "Not published" if pd.isna(value) else f"${value:,.0f}"


def dollars_short(value):
    return f"${value / 1e6:.1f}M" if value >= 1e6 else f"${value / 1e3:.0f}K"


def percent(value):
    return minus(f"{value:.1f}%")


def signed_percent(value):
    return ("+" if round(value, 1) > 0 else "") + percent(value)


def hours(value):
    return f"{value:.1f}"


def quarter(month):
    return f"Q{month.quarter} {month.year}"


def title_case(text):
    """Capitalize an industry name in a title, except small words."""
    return " ".join(w if w in {"and", "of"} else w[:1].upper() + w[1:] for w in text.split(" "))


def short(area_name):
    """A name that fits beside a line: "Richmond" for "Richmond, VA"."""
    return area_name.split(" (")[0].split("-")[0].split(",")[0] if level == "MSA" else area_name


# ---------- Page pieces ----------
@st.cache_data(show_spinner="Loading data")
def load(level, version):
    return data.load(level)


@st.cache_data(show_spinner="Loading data")
def load_industries(version):
    return data.load_industries()


@st.cache_data(show_spinner=False)
def load_map(version):
    return data.load_map()


def buttons(label, options, default, **options_for_streamlit):
    """A column of buttons where one is always selected. Lists too long for buttons use st.selectbox instead."""
    return st.pills(label, options, default=default, required=True, **options_for_streamlit)


def filters_and_chart(key):
    """Two places side by side: a narrow one for a section's filters, and the rest for its chart. They stack on phones."""
    left, right = st.columns([1, 4], gap="medium")
    return left.container(key=f"filters_{key}"), right


def show(fig, key, table, column_format):
    st.plotly_chart(fig, theme=None, config=charts.CONFIG, key=key)
    with st.expander("Show data table"):
        if isinstance(table.index, pd.DatetimeIndex):
            by_quarter = table.index.freqstr.startswith("QS")
            table = table.sort_index(ascending=False)
            labels = [quarter(m) for m in table.index] if by_quarter else table.index.strftime("%Y-%m")
            table = table.set_axis(labels, axis=0).rename_axis("Quarter" if by_quarter else "Month")
        st.dataframe(table, column_config={c: st.column_config.NumberColumn(format=column_format) for c in table.columns})


def line_section(title, note, wide, key, unit="%"):
    """`wide` has the chosen area first, then what it is compared with."""
    with st.container(border=True):
        st.subheader(title, anchor=False)
        st.caption(note)
        view = data.window(wide, start, end).dropna(axis=1, how="all")
        if not len(view.columns):
            st.info("No figures were published for these dates.")
            return
        colors = dict(zip(wide.columns, SERIES))
        if len(view.columns) > 1:
            st.html(charts.legend({name: colors[name] for name in view.columns}))
        by_quarter = wide.index.freqstr.startswith("QS")
        show(charts.rate_lines(view, colors, unit=unit, when="Quarter starting %B %Y" if by_quarter else "%B %Y"), key, view,
             "%.1f%%" if unit == "%" else "%.1f")


def count_section(title, note, series, key, text=people, is_change=False, prefix="", column_format="localized"):
    with st.container(border=True):
        st.subheader(title, anchor=False)
        view = data.window(series, start, end)
        if not view.notna().any():
            st.info("No figures were published for these dates.")
            return
        clip = charts.clip_limit(view) if is_change else None
        if clip:
            month = view.abs().idxmax()
            note += f" Bars beyond {text(clip).lstrip('+')} run off the scale; the largest was {text(view[month])} in {month:%B %Y}."
        st.caption(note)
        show(charts.count_bars(view, text, clip, prefix=prefix), key, view.to_frame(title), column_format)


# ---------- Filters that apply to the whole page ----------
style.apply()
with st.sidebar:
    menu_title = st.container()
    st.header("Filters", anchor=False)
    level = buttons("Level", list(data.LEVELS), "State")
    table = load(level, data.version(level))
    if level == "State":
        area_name = "Virginia"
        adjusted = st.segmented_control(
            "Seasonal Adjustment", ["Adjusted", "Not adjusted"], default="Adjusted", required=True,
            help="Adjusted figures remove patterns that repeat every year, such as holiday hiring, so months can "
                 "be compared with each other. Unadjusted figures are the actual counts. Metro areas and counties "
                 "have unadjusted figures only.") == "Adjusted"
    else:
        areas = sorted(table["area"].unique())
        area_name = st.selectbox({"MSA": "Metro Area", "County": "County or City"}[level], areas,
                                 index=areas.index(data.largest(table)), key=f"area {level}")
        adjusted = False
    chosen = buttons("Time Range", list(RANGES), "Last 2 years")
    latest = table["month"].max()
    if chosen == "Custom":
        months = list(pd.date_range(FIRST, latest, freq="MS"))
        start, end = st.select_slider("Months", months, value=(months[-24], months[-1]), format_func=lambda m: f"{m:%b %Y}")
        if (end - start).days < 180:
            start = max(FIRST, end - pd.DateOffset(months=6))
            end = max(end, start + pd.DateOffset(months=6))
            st.caption(f"Showing the shortest range, six months: {start:%b %Y} to {end:%b %Y}.")
    else:
        end = latest
        start = latest - pd.DateOffset(months=RANGES[chosen] - 1) if RANGES[chosen] else FIRST
    with st.container(key="tip"):
        st.link_button("Tip on Ko-fi", KOFI, icon=":material/local_cafe:", type="primary")

area = data.Area(table, area_name, adjusted)
kind = "Seasonally adjusted" if adjusted else "Not seasonally adjusted"

title = style.title("Labor Market Tracker", "Virginia: state, metro areas and counties")
menu_title.html(title)
with st.container(key="page_title"):
    st.html(title)
st.caption(f":material/calendar_month: {data.refresh_note()}")


# ---------- Key figures ----------
figures = []
st.header(area_name, anchor=False)
figures_header = st.container(horizontal=True, vertical_alignment="center", gap="medium", key="figures_header")
figures_row = st.container(key="key_figures")
with figures_header:
    month_header = st.container(width="content")
    compare = st.segmented_control(
        "Compare", ["Month over Month", "Year over Year"], default="Month over Month", required=True, label_visibility="collapsed")
by_month = compare == "Month over Month"


def key_figure(label, series, text, up_is_good, by_quarter=False):
    """A figure compared with the month before or a year ago: green for good news, red for bad news, gray for no change
    as shown, or where neither direction is good or bad (`up_is_good` is None)."""
    month, value = data.last_value(series.loc[:end])
    if month is None:
        return
    earlier = month - pd.DateOffset(months=(3 if by_quarter else 1) if by_month else 12)
    before = series.get(earlier)
    when = "a year ago" if not by_month else f"in {quarter(earlier)}" if by_quarter else f"in {earlier:%b}"
    if before is None or pd.isna(before):
        note, direction = f"No figure {when}", 0
    else:
        note = f"Was {text(before)} {when}"
        direction = 0 if text(value) == text(before) else 1 if value > before else -1
    color = "gray" if direction == 0 or up_is_good is None else "green" if (direction > 0) == up_is_good else "red"
    figures.append((label, month, by_quarter, text(value), note, color, {1: "up", -1: "down", 0: "off"}[direction]))


key_figure("Unemployment Rate", area.one("unemployment_rate"), percent, up_is_good=False)
key_figure("Unemployment", area.one("unemployed"), people_short, up_is_good=False)
key_figure("Labor Force", area.one("labor_force"), people_short, up_is_good=True)
key_figure("Employment", area.one("employed"), people_short, up_is_good=True)
key_figure("Sales Tax Collections", area.one("sales_tax"), dollars_short, up_is_good=True)
if level == "MSA":
    key_figure("Average Weekly Hours", area.one("hours"), hours, up_is_good=True)
    house_prices = data.percent_change(area.get("house_prices"), 4)
    key_figure("House Price Growth", house_prices["Metro"], signed_percent, up_is_good=None, by_quarter=True)
    key_figure("Job Growth", data.percent_change(area.get("jobs")["All industries"], 12), signed_percent, up_is_good=True)

header_month = figures[0][1]  # the unemployment rate's month; a figure for any other month says so
month_header.header(f"{header_month:%b %Y}", anchor=False)
style.key_figure_columns(len(figures))
with figures_row:
    for label, month, by_quarter, value, note, color, arrow in figures:
        if by_quarter or month != header_month:
            label = f"{label}, {quarter(month) if by_quarter else f'{month:%b %Y}'}"
        st.metric(label, value, note, delta_color=color, delta_arrow=arrow, border=True)


# ---------- Map ----------
INDICATORS = {"Unemployment rate": ("unemployment_rate", percent, "%.1f%%"), "Unemployment": ("unemployed", people, "localized"),
              "Labor force": ("labor_force", people, "localized"), "Employment": ("employed", people, "localized"),
              "Sales tax collections": ("sales_tax", dollars, "dollar")}
st.header("Virginia Map", anchor=False)
filters, chart = filters_and_chart("map")
with filters:
    indicator = buttons("Shade Counties By", list(INDICATORS), "Unemployment rate")
measure, text, column_format = INDICATORS[indicator]
shapes, places = load_map(data.version("map.json"))
counties = load("County", data.version("County"))
counties = counties[(counties["measure"] == measure) & (counties["month"] <= end)].dropna(subset="value")
map_month = counties["month"].max()
values = counties[counties["month"] == map_month].set_index("area")["value"]
with chart.container(border=True):
    st.subheader(f"{title_case(indicator)} by County and City", anchor=False)
    outlined = places.loc[(places["metro_name"] if level == "MSA" else places["name"]) == area_name, "fips"]
    note = f"{map_month:%B %Y}. Each shade covers about a fifth of Virginia's 133 counties and cities."
    if measure != "sales_tax":
        note += " Not seasonally adjusted."
    if len(outlined):
        note += f" {short(area_name)} is outlined."
    st.caption(note)
    groups = data.shade_groups(values)
    ranges = [values[groups == g] for g in sorted(groups.unique())]
    st.html(charts.map_legend([text(r.min()) if r.min() == r.max() else f"{text(r.min())} to {text(r.max())}" for r in ranges]))
    codes = places.set_index("name")["fips"]
    hover = pd.Series({codes[name]: f"{name}<br><b>{text(value)}</b>" for name, value in values.items()})
    show(charts.county_map(shapes, groups.rename(codes), hover, outlined), "map",
         values.sort_values(ascending=False).to_frame(title_case(indicator)).rename_axis("County or City"), column_format)


# ---------- Labor force ----------
st.header("Labor Force", anchor=False)
filters, chart = filters_and_chart("labor")
with filters:
    view = buttons("Show Counts As", ["Total", "Monthly change", "12-month change"], "Total")
    with_state = level != "State" and st.segmented_control("Compare Rate With Virginia", ["On", "Off"], default="On", required=True) == "On"

COUNTS = {"unemployed": ("Unemployment", "People without a job who are looking for one."),
          "labor_force": ("Labor Force", "People who are working or looking for work."),
          "employed": ("Employment", "People who live here and have a job, wherever they work.")}


def labor_count(measure):
    name, note = COUNTS[measure]
    series = area.one(measure)
    if view == "Total":
        count_section(name, f"{note} {kind}.", series, measure)
    else:
        periods = 1 if view == "Monthly change" else 12
        since = "the month before" if periods == 1 else "the same month a year earlier"
        count_section(f"{name}: {view.replace('change', 'Change')}", f"Change since {since}. {kind}.",
                      data.change(series, periods), measure, signed, True)


with chart:
    top, bottom = st.columns(2), st.columns(2)
    with top[0]:
        rates = area.one("unemployment_rate").rename(short(area_name)).to_frame()
        if with_state:
            state = data.Area(load("State", data.version("State")), "Virginia", adjusted)
            rates["Virginia"] = state.one("unemployment_rate")
        line_section("Unemployment Rate", f"Share of the labor force that has no job. {kind}.", rates, "unemployment_rate")
    with top[1]:
        labor_count("unemployed")
    with bottom[0]:
        labor_count("labor_force")
    with bottom[1]:
        labor_count("employed")


# ---------- Sales tax ----------
st.header("Sales Tax Collections", anchor=False)
filters, chart = filters_and_chart("sales_tax")
with filters:
    view = buttons("Show", ["Collections", "12-month change (%)"], "Collections")
tax = area.one("sales_tax")
about = {"State": "The local 1% sales tax, added up over every county and city in Virginia.",
         "MSA": "The local 1% sales tax, added up over the metro area's Virginia counties and cities.",
         "County": "The local 1% sales tax. Collections can jump or drop when the state corrects earlier payments."}[level]
with chart:
    if view == "Collections":
        count_section("Local Sales Tax Collections", f"{about} By month of sale. Not seasonally adjusted.", tax, "sales_tax",
                      dollars, prefix="$", column_format="dollar")
    else:
        line_section("Local Sales Tax Collections: 12-Month Change", f"{about} Change from the same month a year earlier.",
                     data.percent_change(tax, 12).rename(short(area_name)).to_frame(), "sales_tax")


# ---------- Metro areas only ----------
if level == "MSA":
    st.header("Hours and House Prices", anchor=False)
    left, right = st.columns(2)
    with left:
        line_section("Average Weekly Hours", "Paid hours per week, all employees of private businesses. Not seasonally adjusted.",
                     area.one("hours").rename(short(area_name)).to_frame(), "hours", unit=" hours")
    with right:
        line_section("House Price Index: Year over Year", "Change from the same quarter a year earlier. Not seasonally adjusted.",
                     house_prices[["Metro", "United States"]].rename(columns={"Metro": short(area_name)}), "house_prices")


# ---------- Industries ----------
jobs_data = data.Jobs(area, level, load_industries(data.version("industries.parquet")))


def source_note(wide):
    if wide.attrs["quarterly"]:
        return "From the quarterly count of jobs, which comes out about five months later. Not seasonally adjusted."
    return ("Seasonally adjusted." if wide.attrs["adjusted"] else "Not seasonally adjusted.")


def hidden_note(count):
    return (f" {count} {'industry is' if count == 1 else 'industries are'} not shown because BLS does not publish "
            f"{'it' if count == 1 else 'them'} here, to protect employers' privacy." if count else "")


st.header("Employment Growth by Industry", anchor=False)
filters, chart = filters_and_chart("jobs")
jobs, all_jobs = jobs_data.get("Sector"), jobs_data.get("Total")["All industries"]
with filters:
    industry = st.selectbox("Industry", ["All industries", *jobs.columns])
    view = buttons("Show Industry As", ["12-month change (%)", "12-month change", "Total jobs"], "12-month change (%)")
growth, all_growth = data.percent_change(jobs, 12), data.percent_change(all_jobs, 12)
month = growth.loc[:end].dropna(how="all").index[-1]
latest_growth = growth.loc[month].dropna().sort_values(ascending=False, kind="stable")
with chart:
    with st.container(border=True):
        st.subheader("Job Growth by Industry: Year over Year", anchor=False)
        st.caption(f"Change in jobs from {month - pd.DateOffset(months=12):%B %Y} to {month:%B %Y}. "
                   f"All industries together: {signed_percent(all_growth[month])}. {source_note(jobs)}"
                   + hidden_note(len(jobs.columns) - len(latest_growth)))
        show(charts.ranking_bars(latest_growth, signed_percent), "growth",
             pd.DataFrame({"Growth (%)": latest_growth}).rename_axis("Industry"), "%.1f%%")
    series, name = all_jobs if industry == "All industries" else jobs[industry], title_case(industry)
    if view == "Total jobs":
        count_section(f"Total Jobs: {name}", f"Number of jobs each month. {source_note(jobs)}", series, "industry")
    elif view == "12-month change":
        count_section(f"12-Month Change in Jobs: {name}", f"Jobs added or lost since the same month a year earlier. {source_note(jobs)}",
                      data.change(series, 12), "industry", signed, True)
    else:
        lines = pd.DataFrame({industry: data.percent_change(series, 12), "All industries": all_growth}).asfreq("MS")
        line_section(f"Job Growth: {name}", f"Change from the same month a year earlier. {source_note(jobs)}", lines, "industry")


st.header("Top 10 Industries", anchor=False)
filters, chart = filters_and_chart("top10")
with filters:
    ranking = buttons("Rank By", data.RANKINGS, data.RANKINGS[0])
    spans = {"12 months": 12, "5 years": 60}
    span_name = buttons("Change Over", list(spans), "12 months", disabled=ranking == data.RANKINGS[0])
    details = jobs_data.groups()
    detail = details[0] if len(details) == 1 else buttons(
        "Industry Detail", details, details[0], format_func={"Detailed industry": "Detailed", "Sector": "Major sectors"}.get)
jobs = jobs_data.get(detail)
month, values = data.top10(jobs, ranking, spans[span_name], end) if jobs.loc[:end].notna().any(axis=None) else (None, [])
with chart.container(border=True):
    st.subheader(title_case(ranking), anchor=False)
    if not len(values):
        st.info("No industry qualifies for these dates.")
    else:
        by_size, is_percent = ranking == data.RANKINGS[0], ranking.endswith("(%)")
        when = f"Number of jobs in {month:%B %Y}" if by_size else f"Change over the {span_name} to {month:%B %Y}"
        note = f"{when}, out of {jobs.loc[month].notna().sum()} industries. {source_note(jobs)}"
        if is_percent:
            note += f" Only industries that started with at least {data.ENOUGH_JOBS} jobs."
        if jobs.attrs["quarterly"]:
            note += hidden_note(int(jobs.loc[month].isna().sum()))
            if detail == "Detailed industry" and not by_size and spans[span_name] == 60:
                note += " Industries that were redefined in 2022, such as some kinds of stores, have no 5-year change."
        st.caption(note)
        label = signed_percent if is_percent else people if by_size else signed
        show(charts.ranking_bars(values, label), "top10", values.to_frame(ranking).rename_axis("Industry"),
             "%.1f%%" if is_percent else "localized")


notes = {"State": "",
         "MSA": " Northern Virginia is the Virginia side of the Washington metro area. Kingsport-Bristol is left out because it is "
                "mostly in Tennessee. Virginia Beach and Winchester include a few North Carolina and West Virginia counties, and "
                "Northern Virginia includes one in West Virginia, except in the sales tax figures.",
         "County": " Virginia's independent cities are separate from its counties, so both are listed."}[level]
st.caption(
    "Sources: US Bureau of Labor Statistics (labor force, hours and jobs), "
    "[Virginia Department of Taxation](https://data.virginia.gov/organization/department-of-taxation) (sales tax)"
    + (", [Federal Housing Finance Agency](https://www.fhfa.gov/data/hpi) (house prices, all-transactions index)" if level == "MSA" else "")
    + ". This dashboard is not affiliated with these agencies. The latest month is preliminary and gets revised. BLS has no "
    "October 2025 labor force figures because of the federal government shutdown, so there is a gap there, and at October 2026 "
    "for 12-month changes." + notes)
