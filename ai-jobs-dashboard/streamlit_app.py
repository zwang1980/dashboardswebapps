"""AI and Jobs Tracker. Run with:  streamlit run streamlit_app.py"""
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
    from dashboard.theme import KOFI

st.set_page_config(page_title="AI and Jobs Tracker", page_icon=":material/bar_chart:", layout="wide",
                   initial_sidebar_state=320)  # menu width in pixels, so the title fits on one line


# ---------- Formatting ----------
def minus(text):
    return text.replace("-", "\u2212")


def people(value):
    return minus(f"{value:,.0f}")


def people_short(value):
    return f"{value / 1e6:.1f}M" if value >= 1e6 else f"{value / 1e3:.0f}K" if value >= 1e4 else people(value)


def signed(value):
    return ("+" if value > 0 else "") + people(value)


def dollars(value):
    return "Not published" if pd.isna(value) else f"${value:,.0f}"


def dollars_short(value):
    return "" if pd.isna(value) else f"${value / 1e3:.0f}K"


def percent(value):
    return minus(f"{value:.1f}%")


def signed_percent(value):
    return ("+" if round(value, 1) > 0 else "") + percent(value)


def times(value):
    return f"{value:.1f} times"


def ordinal(n):
    return f"{n}{'th' if n % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def title_case(text):
    return " ".join(w if w in {"and", "of", "in", "or", "than"} else w[:1].upper() + w[1:] for w in text.split(" "))


# ---------- Page pieces ----------
@st.cache_data(show_spinner="Loading data")
def load(version):
    return data.load()


@st.cache_data(show_spinner=False)
def load_map():
    return data.load_map()


@st.cache_data(show_spinner=False)
def compare(group, version):
    return data.compare(jobs, areas, group)


def buttons(label, options, default, **options_for_streamlit):
    """A column of buttons where one is always selected. Lists too long for buttons use st.selectbox instead."""
    return st.pills(label, options, default=default, required=True, **options_for_streamlit)


def filters_and_chart(key):
    """Two places side by side: a narrow one for a section's filters, and the rest for its chart. They stack on phones."""
    left, right = st.columns([1, 4], gap="medium")
    return left.container(key=f"filters_{key}"), right


def show(fig, key, table, formats):
    """`formats` has a number format for each column of the table."""
    st.plotly_chart(fig, theme=None, config=charts.CONFIG, key=key)
    with st.expander("Show data table"):
        st.dataframe(table, column_config={c: st.column_config.NumberColumn(format=f) for c, f in formats.items()})


# ---------- Filters that apply to the whole page ----------
style.apply()
title = style.title("AI and Jobs Tracker", "US, states and metro areas")
if not data.ready():
    st.html(title)
    st.info("This dashboard is waiting for its data files.")
    st.stop()
version = data.version()
about, areas, jobs, occupations = load(version)
period, years = about["period"], about["years"]
span = f"{years[0]}\u2013{str(years[1])[2:]}"
with st.sidebar:
    menu_title = st.container()
    st.header("Filters", anchor=False)
    level = buttons("Level", ["US", "State", "MSA"], "US")
    area = "US"
    if level != "US":
        names = areas[areas["kind"] == {"State": "state", "MSA": "metro"}[level]]["name"].sort_values()
        first = "Virginia" if level == "State" else next((n for n in names if n.startswith("Washington-")), names.iloc[0])
        options = list(names)
        chosen = st.selectbox({"State": "State", "MSA": "Metro Area"}[level], options, index=options.index(first) if first in options else 0,
                              key=f"area {level}")
        area = names.index[options.index(chosen)]
    with st.container(key="tip"):
        st.link_button("Tip on Ko-fi", KOFI, icon=":material/local_cafe:", type="primary")
area_name = areas.loc[area, "name"]
in_area = "the United States" if level == "US" else area_name  # for use in a sentence
here, national = jobs[jobs["area"] == area], jobs[jobs["area"] == "US"]
levels, us_levels = data.by_level(here), data.by_level(national)

menu_title.html(title)
with st.container(key="page_title"):
    st.html(title)
st.caption(":material/calendar_month: Data is refreshed once a year, when the Bureau of Labor Statistics (BLS) publishes new figures.")
st.info("**Exposure is not a forecast of job losses.** It ranks how well today's AI matches the tasks of an occupation, compared "
        "with other occupations. It doesn't say whether AI will replace workers or help them.")


# ---------- Key figures ----------
def place(group):
    """Such as "3rd highest of 51 states"."""
    table = compare(group, version)
    table = table[table["kind"] == areas.loc[area, "kind"]]
    position, tied = data.rank(table["share"], area)
    return (f"{'Tied for ' if tied else ''}{'highest' if position == 1 else f'{ordinal(position)} highest'} of {len(table)}")


def first_up(text):
    return text[:1].upper() + text[1:]


st.header(area_name, anchor=False)
st.header(period, anchor=False)
high = levels.loc[["High", "Very high"]]
style.key_figure_columns(4)
with st.container(key="key_figures"):
    is_us = level == "US"
    us_high = us_levels["share"][["High", "Very high"]].sum()
    for label, value, us_note, note in [
        ("Very High Exposure", percent(levels["share"]["Very high"]), "Share of rated jobs",
         "" if is_us else f"{first_up(place('Very high'))}. US: {percent(us_levels['share']['Very high'])}"),
        ("High or Very High Exposure", percent(high["share"].sum()), "Share of rated jobs",
         "" if is_us else f"{first_up(place('High or very high'))}. US: {percent(us_high)}"),
        ("Jobs With Very High Exposure", people_short(levels["jobs"]["Very high"]),
         f"Of {people_short(levels['jobs'].sum())} rated jobs", f"Of {people_short(levels['jobs'].sum())} rated jobs"),
        ("Average Pay, Very High Exposure", dollars(levels["pay"]["Very high"]),
         f"All rated jobs: {dollars(data.average_pay(here))}", f"US: {dollars(us_levels['pay']['Very high'])}"),
    ]:
        st.metric(label, value, us_note if is_us else note, delta_color="gray", delta_arrow="off", border=True)
covered = areas.loc[area, "rated"] / areas.loc[area, "total"] * 100
if covered < 99.5:
    st.caption(f"BLS publishes and rates {covered:.0f}% of the jobs here by occupation, and shares are of those jobs."
               + (" Read this area's figures with care." if covered < data.WELL_COVERED * 100 else ""))


# ---------- Exposure levels ----------
st.header("Jobs and Pay by AI Exposure", anchor=False)
filters, chart = filters_and_chart("levels")
with filters:
    view = buttons("Show Jobs As", ["Share of jobs", "Number of jobs"], "Share of jobs")
with chart:
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("Jobs by AI Exposure", anchor=False)
        if view == "Share of jobs":
            st.caption(f"Share of rated jobs in {in_area}, {period}.")
            fig = charts.level_bars(levels["share"], percent, axis="%")
        else:
            st.caption(f"Number of jobs in {in_area}, {period}.")
            fig = charts.level_bars(levels["jobs"], people_short)
        show(fig, "levels_jobs", levels[["jobs", "share"]].set_axis(["Jobs", "Share (%)"], axis=1).rename_axis("AI exposure"),
             {"Jobs": "localized", "Share (%)": "%.1f%%"})
    with right.container(border=True):
        st.subheader("Average Pay by AI Exposure", anchor=False)
        everyone = data.average_pay(here)
        st.caption(f"Yearly pay in {in_area}, {period}. The dashed line is all rated jobs, {dollars(everyone)}.")
        show(charts.level_bars(levels["pay"], dollars_short, prefix="$", reference=("All rated jobs", everyone), inside=True), "levels_pay",
             pd.concat([levels["pay"], pd.Series({"All rated jobs": everyone})]).to_frame("Average pay").rename_axis("AI exposure"),
             {"Average pay": "dollar"})


# ---------- Map ----------
st.header("US Map", anchor=False)
filters, chart = filters_and_chart("map")
with filters:
    group = buttons("Shade States By", list(data.GROUPS), "Very high", key="map_group")
states = compare(group, version)
states = states[states["kind"] == "state"].sort_values("share", ascending=False)
with chart.container(border=True):
    st.subheader(f"Share of Jobs With {title_case(group)} AI Exposure by State", anchor=False)
    st.caption(f"{period}. Each shade covers about a fifth of the states and Washington, DC."
               + (f" {area_name} is outlined." if level == "State" else ""))
    shares = states["share"].round(1)
    groups = data.shade_groups(shares)
    ranges = [shares[groups == g] for g in sorted(groups.unique())]
    st.html(charts.map_legend([percent(r.min()) if r.min() == r.max() else f"{percent(r.min())} to {percent(r.max())}" for r in ranges]))
    hover = {a: f"{row['name']}<br><b>{percent(row['share'])}</b><br>{people_short(row['jobs'])} jobs" for a, row in states.iterrows()}
    show(charts.state_map(load_map(), groups, hover, area), "map",
         states.set_index("name")[["share", "jobs"]].set_axis(["Share (%)", "Jobs"], axis=1).rename_axis("State"),
         {"Share (%)": "%.1f%%", "Jobs": "localized"})


# ---------- Metro areas ----------
st.header("Top 10 Metro Areas", anchor=False)
filters, chart = filters_and_chart("metros")
metros = areas[areas["kind"] == "metro"]
in_states = metros["name"].map(data.states_of)
with filters:
    group = buttons("AI Exposure", list(data.GROUPS), "Very high", key="metros_group")
    ranking = buttons("Rank By", ["Highest share", "Lowest share", "Most jobs"], "Highest share", key="metros_rank")
    choices = {states["name"][s]: s for s in states.index if any(s in names for names in in_states)}
    options = ["All states", *sorted(choices)]
    default = area_name if level == "State" and area_name in options else "All states"
    chosen = st.selectbox("Metro Areas In", options, index=options.index(default), key=f"metros in {default}")
    where = choices.get(chosen)
with chart.container(border=True):
    table = compare(group, version).loc[metros.index]
    if where:
        table = table[in_states.map(lambda names: where in names)]
    column, text = ("jobs", people) if ranking == "Most jobs" else ("share", percent)
    covered_well = table["rated"] / table["total"] >= data.WELL_COVERED
    ranked, left_out = table, 0
    if column == "share" and covered_well.any():  # a few hidden occupations could put a small metro area at the top
        ranked, left_out = table[covered_well], int((~covered_well).sum())
    ranked = ranked.sort_values(column, ascending=ranking == "Lowest share", kind="stable")
    table = table.sort_values(column, ascending=ranking == "Lowest share", kind="stable")
    st.subheader(f"{title_case(ranking)}: {title_case(group)} AI Exposure", anchor=False)
    st.caption(f"{'Number' if column == 'jobs' else 'Share'} of jobs with {group.lower()} AI exposure, {period}. "
               f"{len(table)} metro area{'s' if len(table) != 1 else ''}"
               + (" nationwide." if not where else f" with a part in {chosen}.")
               + (f" The ranking leaves out {left_out} where BLS publishes less than {data.WELL_COVERED:.0%} of jobs by occupation." if left_out else ""))
    show(charts.ranking_bars(ranked.set_index("name")[column].head(10), text), "metros",
         table.set_index("name")[["share", "jobs"]].set_axis(["Share (%)", "Jobs"], axis=1).rename_axis("Metro area"),
         {"Share (%)": "%.1f%%", "Jobs": "localized"})


# ---------- Occupations ----------
st.header("Top 10 Occupations", anchor=False)
filters, chart = filters_and_chart("occupations")
with filters:
    chosen = buttons("AI Exposure", ["Very high", "High", "Moderate", "Low"], "Very high", key="occupations_level")
    ranking = buttons("Rank By", data.RANKINGS[:2] if is_us else data.RANKINGS, data.RANKINGS[0], key=f"occupations_rank {is_us}")
with chart.container(border=True):
    st.subheader(f"{title_case(ranking)}: {chosen.capitalize() if ' ' not in chosen else 'Very High'} AI Exposure", anchor=False)
    number = data.LEVELS.index(chosen)
    mine, theirs = (t.assign(share=t["jobs"] / t["jobs"].sum() * 100).query("level == @number") for t in (here, national))
    values = data.top_occupations(mine, theirs, ranking)
    note = {"Most jobs": "Number of jobs", "Highest average pay": "Average yearly pay",
            "More common than in US": "Share of jobs here compared with the share nationally"}[ranking]
    st.caption(f"{note} in {in_area}, {period}."
               + ("" if ranking == "Most jobs" else " Only occupations with at least 1 in every 2,000 jobs."))
    if values.empty:
        st.info("No occupation qualifies.")
    else:
        text = {"Most jobs": people, "Highest average pay": dollars, "More common than in US": times}[ranking]
        table = mine.sort_values("jobs", ascending=False).set_index("title")[["jobs", "pay"]].set_axis(["Jobs", "Average pay"], axis=1)
        show(charts.ranking_bars(values, text), "occupations", table.rename_axis("Occupation"), {"Jobs": "localized", "Average pay": "dollar"})


# ---------- Outlook ----------
st.header(f"US Job Outlook, {span}", anchor=False)
filters, chart = filters_and_chart("outlook")
rated = occupations.dropna(subset=["jobs", "future"])
with filters:
    chosen = buttons("AI Exposure", ["All", "Very high", "High", "Moderate", "Low"], "All", key="outlook_level")
    ranking = buttons("Rank By", data.OUTLOOKS, data.OUTLOOKS[0], key="outlook_rank")
with chart:
    with st.container(border=True):
        st.subheader("Projected Job Growth by AI Exposure", anchor=False)
        growth, everyone = data.outlook(rated)
        st.caption(f"Projected change in US jobs from {years[0]} to {years[1]}. The dashed line is all occupations, {signed_percent(everyone)}. "
                   "These figures are national and don't change with the area you choose.")
        show(charts.level_bars(growth, signed_percent, axis="%", reference=("All occupations", everyone),
                               inside=growth.min() > growth.max() * 0.25), "outlook",
             pd.concat([growth, pd.Series({"All occupations": everyone})]).to_frame("Growth (%)").rename_axis("AI exposure"),
             {"Growth (%)": "%.1f%%"})
    with st.container(border=True):
        picked = rated if chosen == "All" else rated[rated["level"] == data.LEVELS.index(chosen)]
        st.subheader(f"Top 10 Occupations: {title_case(ranking)}", anchor=False)
        st.caption(f"Projected change in US jobs from {years[0]} to {years[1]}, "
                   f"{'all occupations' if chosen == 'All' else f'occupations with {chosen.lower()} AI exposure'}.")
        values = data.top_outlook(picked, ranking)
        if values.empty:
            st.info("No occupation qualifies.")
        else:
            is_percent = ranking.endswith("(%)")
            show(charts.ranking_bars(values, signed_percent if is_percent else signed), "outlook_top",
                 values.to_frame(ranking).rename_axis("Occupation"), {ranking: "%.1f%%" if is_percent else "localized"})


# ---------- Every occupation ----------
st.header("Find an Occupation", anchor=False)
filters, chart = filters_and_chart("find")
with filters:
    chosen = buttons("AI Exposure", ["All", "Very high", "High", "Moderate", "Low"], "All", key="find_level")
with chart.container(border=True):
    words = st.text_input("Search by Name", placeholder="Such as accountant").lower().split()
    found = rated if chosen == "All" else rated[rated["level"] == data.LEVELS.index(chosen)]
    found = found[found["title"].str.lower().map(lambda t: all(w in t for w in words))].sort_values("jobs", ascending=False)
    st.caption(f"{len(found)} occupation{'s' if len(found) != 1 else ''}. Click a column name to sort. US figures."
               + (f" For the best paid occupations, BLS only says that median pay is at least {dollars(found.loc[found['top'], 'pay'].max())}."
                  if found["top"].any() else ""))
    st.dataframe(pd.DataFrame({"Occupation": found["title"], "AI exposure": found["level"].map(dict(enumerate(data.LEVELS))),
                               f"Jobs, {years[0]}": found["jobs"], f"Change, {span} (%)": found["change"], "Median pay": found["pay"]}),
                 hide_index=True, height=420, column_config={
                     f"Jobs, {years[0]}": st.column_config.NumberColumn(format="localized"),
                     f"Change, {span} (%)": st.column_config.NumberColumn(format="%.1f%%"),
                     "Median pay": st.column_config.NumberColumn(format="dollar")})


st.caption(
    "Sources: US Bureau of Labor Statistics (BLS), [AI exposure categories](https://www.bls.gov/emp/publications/ai-exposure-categories.htm) and "
    f"{span} employment projections, and [Occupational Employment and Wage Statistics](https://www.bls.gov/oes/), {period}. BLS combined five "
    "outside studies into the four exposure levels, which its files call \"SI exposure\". Three estimate what AI could do, as of mid-2023, and two measure how people use Claude and "
    "Microsoft Copilot. The levels compare occupations with each other. An area's figures reflect its mix of occupations, because BLS doesn't "
    "rate how AI is used in each area. Jobs and pay leave out self-employed people, but the outlook includes them. BLS hides some occupations in "
    "smaller areas to protect employers' privacy, and those jobs are left out. This dashboard is not affiliated with BLS.")
