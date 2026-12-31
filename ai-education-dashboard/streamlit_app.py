"""AI and Education Tracker. Run with:  streamlit run streamlit_app.py"""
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
    from dashboard.data import US, school_year
    from dashboard.theme import KOFI, NO_FIGURE, SERIES

st.set_page_config(page_title="AI and Education Tracker", page_icon=":material/school:", layout="wide",
                   initial_sidebar_state=374)  # menu width in pixels, so the title fits on one line

RANGES = {"Last 5 years": 5, "Last 10 years": 10, "Since 2010": None}


# ---------- Formatting ----------
def count(value):
    return "No figure" if pd.isna(value) else f"{value:,.0f}".replace("-", "\u2212")


def signed(value):
    return ("+" if value > 0 else "") + count(value)


def rate(value):
    return "No figure" if pd.isna(value) else f"{value:.2f}" if 0 < value < 0.95 else f"{value:.1f}"


def percent(value):
    return f"{value:.0f}%"


def percent_1(value):
    return f"{value:.1f}%"


def title_case(text):
    return " ".join(w if w in {"and", "of", "per"} else w[:1].upper() + w[1:] for w in text.split(" "))


# ---------- Page pieces ----------
@st.cache_data(show_spinner="Loading data")
def load(version):
    return data.load()


@st.cache_data(show_spinner=False)
def load_notes(version):
    return data.load_notes()


def buttons(label, options, default, **options_for_streamlit):
    """A column of buttons where one is always selected. Lists too long for buttons use st.selectbox instead."""
    return st.pills(label, options, default=default, required=True, **options_for_streamlit)


def filters_and_chart(key):
    """Two places side by side: a narrow one for a section's filters, and the rest for its chart. They stack on phones."""
    left, right = st.columns([1, 4], gap="medium")
    return left.container(key=f"filters_{key}"), right


def show(fig, key, table, column_format="localized"):
    st.plotly_chart(fig, theme=None, config=charts.CONFIG, key=key)
    with st.expander("Show data table"):
        st.dataframe(table, column_config={c: st.column_config.NumberColumn(format=column_format) for c in table.columns})


def newest_first(table):
    return table.sort_index(ascending=False).rename_axis("School year")


def by_school_year(table):
    """Only the chosen years that have figures, named by school year."""
    table = table.loc[start:end].dropna(how="all")
    return table.set_axis([school_year(y) for y in table.index], axis=0)


# ---------- Filters that apply to the whole page ----------
states, colleges = load((data.version("states.parquet"), data.version("colleges.parquet")))
notes, shapes = load_notes((data.version("notes.json"), data.version("map.json")))
end = int(states["year"].max())
style.apply()
with st.sidebar:
    menu_title = st.container()
    st.header("Filters", anchor=False)
    level = buttons("Level", [US, "State"], US)
    names = sorted(data.STATES.values())
    area = US if level == US else st.selectbox("State", names, index=names.index("Virginia"), key="state")
    field = buttons("Field of Study", data.FIELDS, data.FIELDS[0])
    chosen = buttons("Time Range", list(RANGES), "Last 10 years")
start = end - RANGES[chosen] + 1 if RANGES[chosen] else data.FIRST_YEAR
code = {name: c for c, name in data.STATES.items()}.get(area)
place = "the United States" if area == US else area

title = style.title("AI and Education Tracker", "Degrees, schools and students in every state")
menu_title.html(title)
with st.container(key="page_title"):
    st.html(title)
with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center", key="top_line"):
    st.caption(f":material/calendar_month: {data.refresh_note()}", width="content")
    if KOFI:
        st.link_button("Tip on Ko-fi", KOFI, icon=":material/local_cafe:", type="primary")


# ---------- Key figures ----------
st.header(area, anchor=False)
figures_header = st.container(horizontal=True, vertical_alignment="center", gap="medium", key="figures_header")
figures_row = st.container(key="key_figures")
with figures_header:
    st.container(width="content").header(school_year(end), anchor=False)
    compare = st.segmented_control("Compare", ["Year over Year", "Over 5 Years"], default="Year over Year", required=True,
                                   label_visibility="collapsed")
back = 1 if compare == "Year over Year" else 5
figures = []


def key_figure(label, series, text):
    """A figure compared with an earlier year: green for growth, red for decline, gray for no change as shown."""
    value, before = series[end], series.get(end - back)
    if before is None or pd.isna(before):
        note, direction = f"No figure in {school_year(end - back)}", 0
    else:
        note = f"Was {text(before)} in {school_year(end - back)}"
        direction = 0 if text(value) == text(before) else 1 if value > before else -1
    figures.append((label, text(value), note, {1: "green", -1: "red", 0: "gray"}[direction], {1: "up", -1: "down", 0: "off"}[direction]))


for name in data.FIELD_CODES:
    key_figure({"Artificial intelligence": "AI Degrees"}.get(name, f"{title_case(name)} Degrees"), data.by_state(states, name)[area], count)
key_figure("All Three, per 1,000 Degrees", data.rates(states, data.FIELDS[0])[area], rate)
courses, guidance = notes["courses"], notes["guidance"]
offering, taking = pd.Series(courses["access"], dtype=float), pd.Series(courses["participation"], dtype=float).reindex(list(data.STATES))
published = pd.Series({c: "Guidance published" if c in guidance["states"] else "Task force only" if c in guidance["task_force"]
                       else "Neither listed" for c in data.STATES})
if area == US:
    figures += [("High Schools Offering a Course, 2026", percent(courses["us_access"]), "CS, AI or data science", "gray", "off"),
                ("High School Students Taking One, 2026", percent_1(courses["us_participation"]), "CS, AI or data science", "gray", "off"),
                ("States With School AI Guidance, Apr 2026", count(len(guidance["states"])), "Counting DC as a state: out of 51", "gray", "off")]
else:
    figures += [("High Schools Offering a Course, 2026", percent(offering[code]), f"US: {percent(courses['us_access'])}", "gray", "off"),
                ("High School Students Taking One, 2026", "No figure" if pd.isna(taking[code]) else percent_1(taking[code]),
                 f"US: {percent_1(courses['us_participation'])}", "gray", "off"),
                ("State AI Guidance for Schools, Apr 2026", "Yes" if code in guidance["states"] else "None listed",
                 "Has or had an AI task force" if code in guidance["task_force"] else "No AI task force listed", "gray", "off")]
style.key_figure_columns(len(figures))
with figures_row:
    for label, value, note, color, arrow in figures:
        st.metric(label, value, note, delta_color=color, delta_arrow=arrow, border=True)
if code in guidance["states"]:
    name, address = guidance["states"][code]
    st.caption(f"{area}'s guidance for schools: [{name}]({address})")


# ---------- Map ----------
st.header("US Map", anchor=False)
filters, chart = filters_and_chart("map")
with filters:
    shade = buttons("Shade States By", ["Degrees per 1,000", "Number of degrees", "High schools offering", "Students taking", "AI guidance"],
                    "Degrees per 1,000")
field_name = "AI-Related" if field == data.FIELDS[0] else field
by_code = {name: c for c, name in data.STATES.items()}
if shade in ("Degrees per 1,000", "Number of degrees"):
    per = shade == "Degrees per 1,000"
    values = (data.rates if per else data.by_state)(states, field).loc[end].drop(US).rename(by_code)
    map_title = f"{title_case(field_name)} Degrees{' per 1,000 Degrees' if per else ''} by State"
    note = f"{school_year(end)}." + (" Out of every 1,000 degrees of any kind that the state's colleges awarded." if per else "")
    text, nothing, column_format = (rate, "None", "%.2f") if per else (count, "None", "localized")
elif shade == "AI guidance":
    values, map_title = None, "State AI Guidance for Schools"
    note = f"Guidance published by a state agency, as of {guidance['as_of']}. Task forces include some that have ended."
else:
    values = offering if shade == "High schools offering" else taking
    text, nothing, column_format = (percent if shade == "High schools offering" else percent_1), "Not reported", "%.1f%%"
    map_title = "High Schools Offering a Course" if shade == "High schools offering" else "High School Students Taking a Course"
    note = (f"Share of {'public high schools that offer' if shade == 'High schools offering' else 'high school students who take'} "
            "computer science, AI or data science, 2026.")
if values is None:
    key = {"Guidance published": SERIES[0], "Task force only": charts.shades(5)[1], "Neither listed": NO_FIGURE}
    colors, hover = published.map(key), published
    items = [(f"{name} ({(published == name).sum()})", color) for name, color in key.items()]
    table = pd.DataFrame({"State": list(data.STATES.values()), "Guidance or task force": published.to_list()}).set_index("State")
else:
    known = values[values > 0]
    groups = data.shade_groups(known)
    steps = charts.shades(groups.max() + 1)
    colors = groups.map(lambda g: steps[g]).reindex(list(data.STATES), fill_value=NO_FIGURE)
    hover = pd.Series({c: text(known[c]) if c in known else nothing for c in data.STATES})
    parts = [known[groups == g] for g in range(len(steps))]
    items = [(nothing, NO_FIGURE)] if len(known) < len(data.STATES) else []
    items += [(text(p.min()) if text(p.min()) == text(p.max()) else f"{text(p.min())} to {text(p.max())}", c) for p, c in zip(parts, steps)]
    table = values.rename(data.STATES).sort_values(ascending=False).to_frame(shade).rename_axis("State")
hover = pd.Series({c: f"{data.STATES[c]}<br><b>{hover[c]}</b>" for c in data.STATES})
with chart.container(border=True):
    st.subheader(map_title, anchor=False)
    st.caption(note + (f" {area} is outlined." if code else ""))
    st.html(charts.map_legend(items))
    show(charts.state_map(shapes, colors, hover, code), "map", table, *([] if values is None else [column_format]))


# ---------- Degrees ----------
st.header("AI-Related Degrees", anchor=False)
filters, chart = filters_and_chart("degrees")
with filters:
    view = buttons("Show Counts As", ["Total", "Yearly change"], "Total")
    with_us = area != US and st.segmented_control("Compare Rate With US", ["On", "Off"], default="On", required=True) == "On"
FIELD_NOTES = {
    "All AI-related": "Artificial intelligence, data science and analytics, and computer science together.",
    "Artificial intelligence": "Only programs filed under the federal code for artificial intelligence, so read this as a minimum.",
    "Data science and analytics": "Includes business analytics. The codes were new in 2019\u201320, so part of the rise is likely relabeling.",
    "Computer science": "Computer science and general computing, without information technology or cybersecurity.",
}
totals, all_rates = data.by_state(states, field), data.rates(states, field)
nothing_here = f"No college in {place} reported a degree in this field in {school_year(end)}."
with chart:
    top, bottom = st.columns(2), st.columns(2)
    with top[0].container(border=True):
        st.subheader("Degrees per 1,000", anchor=False)
        st.caption(f"{'AI-related' if field == data.FIELDS[0] else field} degrees out of every 1,000 degrees of any kind.")
        wide = by_school_year(all_rates[[area, US] if with_us else [area]])
        line_colors = dict(zip(wide.columns, SERIES))
        if len(wide.columns) > 1:
            st.html(charts.legend(line_colors))
        show(charts.rate_lines(wide, line_colors, rate), "rates", newest_first(wide), "%.2f")
    with top[1].container(border=True):
        change = view == "Yearly change"
        st.subheader("Degrees: Yearly Change" if change else "Degrees", anchor=False)
        st.caption(("Change from the year before. " if change else "") + FIELD_NOTES[field])
        bars = by_school_year((totals.diff() if change else totals)[area])
        show(charts.count_bars(bars, signed if change else count), "degrees", newest_first(bars.to_frame("Degrees")))
    with bottom[0].container(border=True):
        st.subheader("Degrees by Level", anchor=False)
        st.caption(f"{field}, {school_year(end)}.")
        levels = data.by_level(states, field, area, end)
        if levels.sum():
            show(charts.count_bars(levels, count, labels=True), "levels", levels.to_frame("Degrees").rename_axis("Level"))
        else:
            st.info(nothing_here)
    with bottom[1].container(border=True):
        st.subheader("Degrees by Field", anchor=False)
        st.caption(f"All three fields, {school_year(end)}.")
        fields = pd.Series({name: data.by_state(states, name).loc[end, area] for name in data.FIELD_CODES}).sort_values(ascending=False)
        show(charts.ranking_bars(fields, count), "fields", fields.to_frame("Degrees").rename_axis("Field"))


# ---------- Top 10 ----------
st.header("Top 10 Colleges", anchor=False)
filters, chart = filters_and_chart("colleges")
with filters:
    ranking = buttons("Rank By", data.RANKINGS, data.RANKINGS[0])
    spans = {"1 year": 1, "5 years": 5}
    span = buttons("Change Over", list(spans), "1 year", disabled=ranking == data.RANKINGS[0])
by_college = data.by_college(colleges, field, area)
values = data.top10(by_college, ranking, spans[span], end)
by_size = ranking == data.RANKINGS[0]
with chart.container(border=True):
    st.subheader(title_case(ranking), anchor=False)
    if values is None:
        st.info(f"This field had no code of its own in {school_year(end - spans[span])}, so there is nothing to compare with.")
    elif not len(values):
        st.info(nothing_here if by_size else "No college qualifies.")
    else:
        when = f"{school_year(end)}" if by_size else f"Change from {school_year(end - spans[span])} to {school_year(end)}"
        having = int((by_college.loc[end] > 0).sum())
        st.caption(f"{field}, {when}, out of {having:,} {'college' if having == 1 else 'colleges'} in {place} with a graduate. "
                   "Online students count where the college is.")
        show(charts.ranking_bars(values, count if by_size else signed), "colleges", values.to_frame(ranking).rename_axis("College"))

st.header("Top 10 States", anchor=False)
filters, chart = filters_and_chart("states")
with filters:
    ranking = buttons("Rank States By", ["Degrees per 1,000", "Number of degrees"], "Degrees per 1,000")
per = ranking == "Degrees per 1,000"
ranked = (all_rates if per else totals).loc[end].drop(US)
ranked = ranked[ranked > 0].sort_values(ascending=False, kind="stable")
with chart.container(border=True):
    st.subheader(f"{title_case(field_name)} {'Degrees per 1,000' if per else 'Degrees'}", anchor=False)
    note = f"{school_year(end)}. United States: {(rate if per else count)((all_rates if per else totals).loc[end, US])}."
    if area in ranked.index:
        note += f" {area} ranks {list(ranked.index).index(area) + 1} of 51, counting DC."
    st.caption(note)
    show(charts.ranking_bars(ranked.head(10), rate if per else count), "states", ranked.to_frame(ranking).rename_axis("State"),
         "%.2f" if per else "localized")


# ---------- Surveys ----------
st.header("What National Surveys Show", anchor=False)
SURVEYS = [
    ("homework", "Students Using AI for Homework", "Middle school through college students. RAND."),
    ("thinking", "Students Who Say AI Harms Critical Thinking", "Share who agree that using AI for schoolwork harms critical thinking. RAND."),
    ("teens", "How Much Schoolwork Teens Do With Chatbots", "Ages 13 to 17, fall 2025. Pew Research Center."),
    ("schools", "AI in Public Schools", "Share of public schools, December 2024. School Pulse Panel."),
    ("policy", "Schools With a Written Policy on Student AI Use", "Share of public schools by level, December 2024. School Pulse Panel."),
]
places = [column for row in range(3) for column in st.columns(2)]
for column, (key, name, note) in zip(places, SURVEYS):
    with column.container(border=True):
        st.subheader(name, anchor=False)
        st.caption(note)
        answers = pd.Series(dict(notes["surveys"][key]["rows"]))
        show(charts.ranking_bars(answers, percent, top=100), key, answers.to_frame("Share").rename_axis("Answer"), "%d%%")

st.caption(
    "Sources: [IPEDS Completions survey](https://nces.ed.gov/ipeds/use-the-data), National Center for Education Statistics (degrees); "
    f"[Education Commission of the States]({guidance['source']}), {guidance['as_of']} (state guidance, a list that may not be complete); "
    f"[CodeAI, formerly Code.org]({courses['source']}), 2026 edition (high school courses; some states report a year behind); "
    f"[RAND]({notes['surveys']['homework']['source']}); [Pew Research Center]({notes['surveys']['teens']['source']}), 1,458 teens; and the "
    "[School Pulse Panel](https://nces.ed.gov/surveys/spp/results.asp), which the agency calls experimental. This dashboard is not affiliated with "
    f"these organizations. Degree figures for {school_year(end)} are provisional. Degrees are associate, bachelor's, master's and doctoral degrees by "
    "first major, without certificates or US territories, and count in the state where the college is. Colleges choose the federal code for each "
    "program: artificial intelligence is 11.0102, data science and analytics 30.70 and 30.71, computer science 11.0101 and 11.0701.")
