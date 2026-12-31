"""Labor Market Tracker. Run with:  streamlit run streamlit_app.py"""
import re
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
    from dashboard import charts, data
    from dashboard.theme import BRAND, KOFI, ON_BRAND, SERIES, TEXT, TEXT_2, TITLE_FONT, TITLE_FONT_CSS

st.set_page_config(page_title="Labor Market Tracker", page_icon=":material/bar_chart:", layout="wide",
                   initial_sidebar_state=320)  # menu width in pixels, so the title fits on one line

FIRST = pd.Timestamp("2007-01-01")
RANGES = {"Last 2 years": 24, "Last 5 years": 60, "Last 10 years": 120, "Since 2007": None, "Custom": None}


# ---------- Formatting ----------
def people(thousands):
    """BLS publishes counts in thousands."""
    if pd.isna(thousands):
        return "Not published"
    size = abs(thousands)
    text = f"{size / 1000:.1f} million" if size >= 1000 else f"{size * 1000:,.0f}"
    return ("\u2212" if thousands < 0 else "") + text


def signed(thousands):
    return people(thousands) if pd.isna(thousands) or thousands <= 0 else "+" + people(thousands)


def percent(value):
    return f"{value:.1f}%".replace("-", "\u2212")


def signed_percent(value):
    return ("+" if value > 0 else "") + percent(value)


def title_case(text):
    """Capitalize a title that is put together from filter choices, such as "Monthly change in jobs: All industries"."""
    small = {"a", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to"}
    words = re.split(r"([ -])", text)
    return "".join(w if w in small and i else w[:1].upper() + w[1:] for i, w in enumerate(words))


def kind(wide):
    return "Seasonally adjusted" if wide.attrs["adjusted"] else "Not seasonally adjusted"


# ---------- Page pieces ----------
@st.cache_data(show_spinner="Loading data")
def load(level, version):
    return data.load(level)


def show(fig, key, table, column_format):
    st.plotly_chart(fig, theme=None, config=charts.CONFIG, key=key)
    with st.expander("Show data table"):
        table = table.sort_index(ascending=False) if isinstance(table.index, pd.DatetimeIndex) else table
        if isinstance(table.index, pd.DatetimeIndex):
            table = table.set_axis(table.index.strftime("%Y-%m"), axis=0).rename_axis("Month")
        st.dataframe(table, column_config={c: st.column_config.NumberColumn(format=column_format) for c in table.columns})


def rate_section(title, note, wide, colors, key):
    with st.container(border=True):
        st.subheader(title, anchor=False)
        st.caption(note)
        view = data.window(wide, start, end)
        view = view.dropna(axis=1, how="all")
        if len(view.columns):
            if len(view.columns) > 1:
                st.html(charts.legend({name: colors[name] for name in view.columns}))
            show(charts.rate_lines(view, colors), key, view, "%.1f%%")
        else:
            st.info("No figures were published for these dates.")


def count_section(title, note, series, key, is_change=False):
    with st.container(border=True):
        st.subheader(title, anchor=False)
        view = data.window(series, start, end)
        if not view.notna().any():
            st.info("No figures were published for these dates.")
            return
        clip = charts.clip_limit(view) if is_change else None
        if clip:
            month = view.abs().idxmax()
            note += f" Bars beyond {people(clip)} run off the scale; the largest was {signed(view[month])} in {month:%B %Y}."
        st.caption(note)
        clip = clip * 1000 if clip else None
        show(charts.count_bars(view * 1000, lambda v: (signed if is_change else people)(v / 1000), clip), key,
             (view * 1000).to_frame(title), "localized")


def buttons(label, options, default, **options_for_streamlit):
    """A column of buttons where one is always selected. Lists too long for buttons use st.selectbox instead."""
    return st.pills(label, options, default=default, required=True, **options_for_streamlit)


def filters_and_chart(key):
    """Two places side by side: a narrow one for a section's filters, and the rest for its chart. They stack on phones."""
    left, right = st.columns([1, 4], gap="medium")
    return left.container(key=f"filters_{key}"), right


# ---------- Filters that apply to the whole page ----------
with st.sidebar:
    menu_title = st.container()
    st.header("Filters", anchor=False)
    levels = data.available_levels()
    level = st.selectbox("Level", levels) if len(levels) > 1 else levels[0]
    table = load(level, (data.DATA / data.LEVELS[level]).stat().st_mtime)
    areas = sorted(table["area"].unique())
    area_name = st.selectbox("Area", areas) if len(areas) > 1 else areas[0]
    if table.loc[table["area"] == area_name, "adjusted"].nunique() > 1:
        adjusted = st.segmented_control(
            "Seasonal Adjustment", ["Adjusted", "Not adjusted"], default="Adjusted", required=True,
            help="Adjusted figures remove patterns that repeat every year, such as holiday hiring, so months can "
                 "be compared with each other. Unadjusted figures are the actual counts.") == "Adjusted"
    else:
        adjusted = bool(table.loc[table["area"] == area_name, "adjusted"].iloc[0])
    chosen = buttons("Time Range", list(RANGES), "Last 2 years")
    latest = table["month"].max()
    if chosen == "Custom":
        months = list(pd.date_range(FIRST, latest, freq="MS"))
        start, end = st.select_slider("Months", months, value=(months[-24], months[-1]),
                                      format_func=lambda m: f"{m:%b %Y}")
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


# ---------- Title and key figures ----------
st.html(f"<style>[data-testid=stButtonGroup] button{{background:#FFFFFF;color:{TEXT}}} "
        f"[data-testid=stButtonGroup] button[data-selected=true]{{background:{BRAND}!important;border-color:{BRAND}!important;color:{ON_BRAND}!important}} "
        "[data-testid=stButtonGroup] button:disabled{opacity:.45} "
        # Filter buttons: one per row, lined up on the left
        "[data-testid=stButtonGroup]>div:has(>[data-variant=pills]){flex-direction:column;align-items:stretch;width:168px;min-width:168px;gap:6px} "
        "[data-testid=stButtonGroup] button[data-variant=pills]{border-radius:5px;justify-content:flex-start;max-width:none} "
        "[data-testid=stButtonGroup] button[data-variant=pills]>div{justify-content:flex-start} "
        # Two-part button: one shape with rounded outer corners
        "[data-testid=stButtonGroup] button:not([data-variant=pills]):first-child{border-radius:5px 0 0 5px} "
        "[data-testid=stButtonGroup] button:not([data-variant=pills]):last-child{border-radius:0 5px 5px 0} "
        # Filters keep one width beside every chart
        "@media(min-width:641px){[data-testid=stColumn]:has([class*=st-key-filters_]){flex:0 0 176px;min-width:176px} "
        "[data-testid=stColumn]:has([class*=st-key-filters_])+[data-testid=stColumn]{flex:1 1 0;min-width:0}}</style>")
st.html("<style>.stMainBlockContainer{padding:4.5rem 2rem 3rem} @media(max-width:640px){.stMainBlockContainer{padding:4.5rem 1rem 2rem} "
        ".st-key-key_figures>:last-child:nth-child(odd){grid-column:1/-1} "
        ".st-key-key_figures [data-testid=stMetricValue]{font-size:1.75rem}} "
        # The comparison button lines up with the month beside it, or sits just below it on phones
        ".st-key-figures_header{row-gap:0} .st-key-figures_header [data-testid=stButtonGroup]{position:relative;top:8px} "
        "@media(max-width:640px){.st-key-figures_header{row-gap:10px} .st-key-figures_header [data-testid=stButtonGroup]{top:0}} "
        # Key figures: four across, or two across where the page is narrower than 700px
        ".st-key-key_figures{display:grid;gap:12px;"
        "grid-template-columns:repeat(auto-fill,minmax(clamp(25% - 9px,(700px - 100%)*999,50% - 6px),1fr))} "
        ".st-key-key_figures>*{width:100%!important;min-width:0} "
        ".st-key-key_figures :is([data-testid=stElementContainer],[data-testid=stMetric],[data-testid=stMetric]>div){height:100%;box-sizing:border-box} "
        ".st-key-key_figures [data-testid=stMetricDelta]{border-radius:8px} "
        ".st-key-key_figures :is([data-testid=stMetricLabel],[data-testid=stMetricDelta],[data-testid=stMetricLabel] *,[data-testid=stMetricDelta] *)"
        "{white-space:normal;overflow:visible;height:auto}</style>")
# Dropdowns look like a selected filter button, and the choice in the open list is filled the same way.
# The list is wider than the button so long names fit.
BOX, OPTIONS = "[data-testid=stSelectbox] [role=group]", "[data-testid=stSelectboxVirtualDropdown]"
st.html(f"<style>{BOX}{{height:32px!important;min-height:32px!important;border-radius:5px!important;"
        f"background:{BRAND}!important;border-color:{BRAND}!important}} "
        f"{BOX}>*{{height:30px!important}} "
        f"{BOX} :is(input,button,svg){{color:{ON_BRAND}!important;-webkit-text-fill-color:{ON_BRAND};caret-color:{ON_BRAND}}} "
        f"{BOX} input{{padding-left:12px!important;padding-right:0!important;text-overflow:ellipsis}} "
        f"{BOX}:has(input:focus-visible){{outline:2px solid {BRAND};outline-offset:2px}} "
        f"[class*=st-key-filters_] {BOX}{{width:168px}} "
        f"{OPTIONS}{{border-radius:5px!important;min-width:264px!important}} {OPTIONS} [data-item-hl]{{border-radius:5px!important}} "
        f"{OPTIONS} [aria-selected=true] [data-item-hl]{{background:{BRAND}!important}} "
        f"{OPTIONS} [aria-selected=true] [data-item-hl],{OPTIONS} [aria-selected=true] [data-item-hl] *{{color:{ON_BRAND}!important}}</style>")
st.html("<style>.st-key-tip{margin-top:1rem} .st-key-tip [data-testid=stLinkButton] a{border-radius:5px;width:168px}</style>")
# The title sits above the filters. Where the left menu is closed, as on phones, the page shows it instead.
title = (f'<div style="white-space:nowrap">'
         f'<h1 style="margin:0;padding:0;font-size:1.5rem;font-weight:700;letter-spacing:-.02em;line-height:1.2;color:{TEXT};font-family:{TITLE_FONT}">Labor Market Tracker</h1>'
         f'<p style="margin:4px 0 0;font-size:.875rem;color:{TEXT_2};overflow:hidden;text-overflow:ellipsis">{area_name} jobs, prices and pay</p></div>')
st.html(f"<style>{TITLE_FONT_CSS}</style>")
menu_title.html(title)
with st.container(key="page_title"):
    st.html(title)
st.html("<style>.stMainBlockContainer :is([data-testid=stLayoutWrapper]:has(>.st-key-page_title),.st-key-page_title){display:none} "
        ".stApp:has([data-testid=stSidebar][data-collapsed=true]) .stMainBlockContainer "
        ":is([data-testid=stLayoutWrapper]:has(>.st-key-page_title),.st-key-page_title){display:flex} "
        "@media(max-width:640px){.stMainBlockContainer :is([data-testid=stLayoutWrapper]:has(>.st-key-page_title),.st-key-page_title){display:flex}}</style>")

refreshes = data.refresh_note(level, latest, pd.Timestamp.now("America/New_York").tz_localize(None).normalize())
if refreshes:
    st.caption(f":material/calendar_month: {refreshes}")

figures = []
figures_header = st.container(horizontal=True, vertical_alignment="center", gap="medium", key="figures_header")
figures_row = st.container(horizontal=True, key="key_figures")
with figures_header:
    month_header = st.container(width="content")
    compare = st.segmented_control(
        "Compare", ["Month over Month", "Year over Year"], default="Month over Month", required=True, label_visibility="collapsed")
span = 1 if compare == "Month over Month" else 12


def earlier(month):
    """The month to compare with, in words: "Oct" for the month before, or "a year ago"."""
    return f"{month - pd.DateOffset(months=1):%b}" if span == 1 else "a year ago"


def key_figure(label, series, text, up_is_good):
    """A figure compared with the month before or a year ago: green for good news, red for bad news, gray for no change as shown."""
    month, value = data.last_value(series.loc[:end])
    if month is None:
        return
    before = series.get(month - pd.DateOffset(months=span))
    when = f"in {earlier(month)}" if span == 1 else earlier(month)
    if before is None or pd.isna(before):
        note, direction = f"No figure {when}", 0
    else:
        note = f"Was {text(before)} {when}"
        direction = 0 if text(value) == text(before) else 1 if value > before else -1
    add_figure(label, month, text(value), note, direction, up_is_good)


def add_figure(label, month, value, note, direction, up_is_good):
    color = "gray" if direction == 0 else "green" if (direction > 0) == up_is_good else "red"
    arrow = {1: "up", -1: "down", 0: "off"}[direction]
    figures.append((label, month, value, note, color, arrow))


if area.has("unemployment_rate", "Everyone"):
    key_figure("Unemployment", area.get("unemployment_rate", "Everyone")["Everyone"], percent, up_is_good=False)
if area.has("jobs", "Total"):
    # The figure itself is the change over the chosen span, so its color shows whether jobs grew or fell.
    month, change = data.last_value(data.change(area.get("jobs", "Total").iloc[:, 0], span).loc[:end])
    if month is not None:
        direction = int(change > 0) - int(change < 0)
        note = {1: "More jobs than", -1: "Fewer jobs than", 0: "Same as"}[direction]
        add_figure("Change in Jobs", month, signed(change).replace(" million", "M"), f"{note} {earlier(month)}", direction, True)
if area.has("openings"):
    key_figure("Job Openings", area.get("openings", "Total")["Total"], lambda v: people(v).replace(" million", "M"), up_is_good=True)
if area.has("cpi"):
    inflation = data.percent_change(area.get("cpi", "Total"), 12)
if area.has("pay"):
    pay = area.get("pay", "Total")
    pay_growth = data.percent_change(pay, 12)["Total"].rename("Hourly pay")
    # Always growth over 12 months. The comparison shows whether that growth sped up or slowed down.
    key_figure("12-Month Pay Growth", pay_growth, percent, up_is_good=True)

if figures:
    # The newest month is the header. A figure that comes out later than the others shows its own month.
    newest = max(month for _, month, *_ in figures)
    month_header.header(f"{newest:%b %Y}", anchor=False)
    with figures_row:
        for label, month, value, note, color, arrow in figures:
            label = label if month == newest else f"{label}, {month:%b %Y}"
            st.metric(label, value, note, delta_color=color, delta_arrow=arrow, border=True)


# ---------- Jobs ----------
if area.has("jobs"):
    st.header("Jobs", anchor=False)
    groups = area.groups("jobs")
    choices = {name: "Total" for name in area.get("jobs", "Total").columns}
    if "Sector" in groups:
        choices |= {name: "Sector" for name in area.get("jobs", "Sector").columns}
    filters, chart = filters_and_chart("jobs")
    with filters:
        industry = st.selectbox("Industry", list(choices))
        view = buttons("Show", ["Monthly change", "12-month change", "Total jobs"], "Monthly change")
    jobs = area.get("jobs", choices[industry])
    series = jobs[industry]
    with chart:
        if view == "Total jobs":
            count_section(title_case(f"Total jobs: {industry}"), f"Number of jobs each month. {kind(jobs)}.", series, "jobs")
        else:
            span = 1 if view == "Monthly change" else 12
            note = "Jobs added or lost since the month before." if span == 1 else "Jobs added or lost since the same month a year earlier."
            count_section(title_case(f"{view} in jobs: {industry}"), f"{note} {kind(jobs)}.", data.change(series, span), "jobs", True)

    details = [g for g in ("Detailed industry", "Sector") if g in groups]
    if details:
        st.header("Top 10 Industries", anchor=False)
        spans = {"1 month": 1, "12 months": 12, "5 years": 60}
        filters, chart = filters_and_chart("top10")
        with filters:
            ranking = buttons("Rank By", list(data.RANKINGS), "Most jobs added")
            span_name = buttons("Change Over", list(spans), "12 months", disabled=ranking == "Largest employers")
            detail = buttons("Industry Detail", details, details[0],
                             format_func={"Detailed industry": "Detailed", "Sector": "Major sectors"}.get)
        jobs = area.get("jobs", detail)
        month, values = data.top10(jobs, ranking, spans[span_name], end)
        with chart.container(border=True):
            st.subheader(title_case(ranking), anchor=False)
            when = f"In {month:%B %Y}" if ranking == "Largest employers" else f"Change over the {span_name} to {month:%B %Y}".replace("the 1 month", "the month")
            few = f" Only {len(values)} qualify." if 0 < len(values) < 10 else ""
            st.caption(f"{when}, out of {jobs.shape[1]} {'industries' if detail != 'Sector' else 'sectors'}.{few} {kind(jobs)}.")
            is_percent = ranking.endswith("(%)")
            if len(values):
                label = signed_percent if is_percent else people if ranking == "Largest employers" else signed
                frame = (values if is_percent else values * 1000).to_frame(ranking).rename_axis("Industry")
                show(charts.top10_bars(values, label), "top10", frame, "%.1f%%" if is_percent else "localized")
            else:
                st.info("No industry qualifies for this month.")


# ---------- Unemployment ----------
if area.has("unemployment_rate"):
    st.header("Unemployment", anchor=False)
    groups = area.groups("unemployment_rate")
    order = [g for g in ("Everyone", "Sex", "Age", "Race or ethnicity", "Education (age 25+)") if g in groups]
    filters, chart = filters_and_chart("unemployment") if len(order) > 1 else (st.container(), st.container())
    with filters:
        group = buttons("Break Down By", order, order[0]) if len(order) > 1 else order[0]
    rates = area.get("unemployment_rate", group)
    items = list(table.loc[(table["measure"] == "unemployment_rate") & (table["group"] == group), "item"].unique())
    if group.startswith("Education"):
        items = ["No diploma", "High school", "Some college", "Bachelor's or higher"]
    colors = dict(zip(items, SERIES))
    if len(items) > 1:
        picked = filters.pills("Groups to Show", items, selection_mode="multi", default=items, key=f"groups {group}")
        items = [i for i in items if i in picked] or items
    with chart:
        rate_section("Unemployment Rate", f"Share of people working or looking for work who have no job. {kind(rates)}.",
                     rates[items], colors, "unemployment")

    pair = [m for m in ("unemployed", "openings") if area.has(m)]
    text = {"unemployed": ("Unemployed People", "People without a job who are looking for one."),
            "openings": ("Job Openings", "Unfilled jobs on the last business day of the month.")}
    for column, measure in zip(st.columns(len(pair) or 1), pair):
        with column:
            wide = area.get(measure, "Everyone" if measure == "unemployed" else "Total")
            count_section(text[measure][0], f"{text[measure][1]} {kind(wide)}.", wide.iloc[:, 0], measure)

    shares = {"Working or looking": "participation_rate", "Working": "employment_rate"}
    shares = {name: area.get(m, "Everyone")["Everyone"] for name, m in shares.items() if area.has(m)}
    if shares:
        rate_section("People in the Labor Force", "Share of everyone aged 16 and over who is working, or working or looking for work. "
                     + ("Seasonally adjusted." if adjusted else "Not seasonally adjusted."),
                     pd.DataFrame(shares), dict(zip(["Working or looking", "Working"], SERIES)), "participation")


# ---------- Prices and pay ----------
if area.has("cpi"):
    st.header("Prices and Pay", anchor=False)
    colors = {"All prices": SERIES[0], "Without food and energy": SERIES[1], "Hourly pay": SERIES[1]}
    left, right = st.columns(2)
    with left:
        rate_section("Inflation", "Change in consumer prices from a year earlier. Always unadjusted, as BLS reports it.",
                     inflation[["All prices", "Without food and energy"]], colors, "inflation")
    if area.has("pay"):
        with right:
            rate_section("Pay Growth and Inflation", f"Change from a year earlier. Average hourly pay is {kind(pay).lower()}.",
                         pd.concat([inflation["All prices"], pay_growth], axis=1), colors, "pay")

st.caption(
    "Source: US Bureau of Labor Statistics, downloaded from [FRED](https://fred.stlouisfed.org/), Federal Reserve Bank of "
    "St. Louis. This dashboard is not affiliated with either. The latest two months of job figures are preliminary and get "
    "revised. Some October 2025 figures were never published because of the federal government shutdown, so there are gaps "
    "at October 2025, and at October 2026 for yearly price changes.")
