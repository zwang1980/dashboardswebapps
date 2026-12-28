"""The house chart rules, one function each:

    count_bars     vertical bars for counts
    rate_lines     lines for rates and averages
    ranking_bars   horizontal bars for ranked lists
    county_map     counties and cities shaded in groups
"""
import html
import math
import textwrap

import pandas as pd
import plotly.graph_objects as go

from dashboard.theme import GRID, PAGE, SERIES, SHADES, TEXT, TEXT_2

CONFIG = {"displayModeBar": False, "scrollZoom": False}


def _figure(height, **layout):
    fig = go.Figure()
    fig.update_layout(
        height=height, paper_bgcolor=PAGE, plot_bgcolor=PAGE, dragmode=False,
        font=dict(family='"Source Sans", sans-serif', size=14, color=TEXT_2),
        hoverlabel=dict(bgcolor=PAGE, bordercolor=GRID, font=dict(color=TEXT, size=14)),
        margin=dict(l=48, r=8, t=12, b=44), showlegend=False, **layout)
    fig.update_xaxes(fixedrange=True, showgrid=False, linecolor=GRID, tickcolor=GRID)
    fig.update_yaxes(fixedrange=True, gridcolor=GRID, gridwidth=1, zeroline=False)
    return fig


def _date_axis(index):
    """Year ticks for long ranges, month ticks for short ones."""
    pad = "15D"
    span = dict(range=[index[0] - pd.Timedelta(pad), index[-1] + pd.Timedelta(pad)])
    years = (index[-1] - index[0]).days / 365
    if years <= 2.5:
        return dict(**span, tickformat="%b<br>%Y", nticks=5)
    return dict(**span, tickformat="%Y", dtick=f"M{12 * max(1, math.ceil(years / 8))}", tick0="2000-01-01")


def nice_ceiling(value):
    if value <= 0:
        return 1
    step = 10 ** math.floor(math.log10(value))
    return next(m * step for m in (1, 1.5, 2, 2.5, 3, 4, 5, 7.5, 10) if m * step >= value * 0.999)


def clip_limit(series):
    """A y-axis limit when a few extreme months (spring 2020) would flatten all the others."""
    size = series.dropna().abs()
    if len(size) < 24:
        return None
    usual = size.quantile(0.95)
    return nice_ceiling(usual * 1.2) if usual > 0 and size.max() > 4 * usual else None


def count_bars(series, hover, clip=None, height=320, prefix=""):
    fig = _figure(height, bargap=0.25 if len(series) < 80 else 0.12)
    fig.add_bar(x=series.index, y=series, marker=dict(color=SERIES[0], line_width=0,
                cornerradius=4 if len(series) < 80 else 0),
                customdata=[hover(v) for v in series], hovertemplate="%{x|%B %Y}<br><b>%{customdata}</b><extra></extra>")
    fig.update_xaxes(**_date_axis(series.index))
    fig.update_yaxes(tickformat="~s", tickprefix=prefix, rangemode="tozero", nticks=6)
    if clip:
        low = -clip if series.min() < 0 else 0
        fig.update_yaxes(range=[low, clip])
    if series.min() < 0:
        fig.update_yaxes(zeroline=True, zerolinecolor=TEXT_2, zerolinewidth=1)
    return fig


def rate_lines(wide, colors, height=320, unit="%", when="%B %Y"):
    """`colors` maps each column to its palette color, so a series keeps its color when filtered."""
    fig = _figure(height, hovermode="x unified")
    several = wide.shape[1] > 1
    for name in wide.columns:
        fig.add_scatter(x=wide.index, y=wide[name], name=name, mode="lines+markers", connectgaps=False, cliponaxis=False,
                        marker=dict(size=_dots(wide[name]), color=colors[name], line_width=0, opacity=1),
                        line=dict(color=colors[name], width=2.5), hovertemplate="%{y:.1f}" + unit)
    fig.update_xaxes(**_date_axis(wide.index), hoverformat=when)
    fig.update_yaxes(ticksuffix="%" if unit == "%" else "", nticks=6)
    if several:
        fig.update_layout(margin_r=96)
    else:
        fig.update_layout(margin_r=48)
    _end_labels(fig, wide, several, height, unit)
    return fig


def _dots(series):
    """Dot sizes: one on the latest figure, and on any month whose neighbors are missing, which a line can't show."""
    there = series.notna()
    alone = there & ~there.shift(1, fill_value=False) & ~there.shift(-1, fill_value=False)
    alone.loc[series.last_valid_index()] = True
    return [8 if dot else 0 for dot in alone]


def legend(colors):
    """A legend as HTML, so it wraps on phones without squeezing the chart."""
    key = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px"><i style="width:18px;height:3px;'
                  f'background:{color}"></i>{html.escape(name)}</span>' for name, color in colors.items())
    return f'<div style="display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px;color:{TEXT}">{key}</div>'


def _end_labels(fig, wide, with_names, height, unit):
    suffix = "%" if unit == "%" else ""
    ends = sorted((wide[c].dropna().iloc[-1], c) for c in wide.columns if wide[c].notna().any())
    low, high = wide.min().min(), wide.max().max()
    texts = [("<br>".join(textwrap.wrap(c, 12)) + f"<br><b>{v:.1f}{suffix}</b>") if with_names else f"<b>{v:.1f}{suffix}</b>" for v, c in ends]
    pad = max(high - low, 0.5) * 0.06
    bottom, top = low - pad, high + pad
    values = [v for v, _ in ends]
    lines = [t.count("<br>") + 1 for t in texts]
    spots = values
    for _ in range(4 if with_names else 0):  # making room for labels changes the scale, so settle in a few rounds
        px = (top - bottom) / (height - 56)
        spots = values[:1]
        for value, below, own in zip(values[1:], lines, lines[1:]):
            spots.append(max(value, spots[-1] + ((below + own) / 2 * 16 + 4) * px))
        shift = (sum(spots) - sum(values)) / len(values)
        spots = [s - shift for s in spots]
        bottom, top = min(low - pad, spots[0] - 8 * lines[0] * px), max(high + pad, spots[-1] + 8 * lines[-1] * px)
    for y, text in zip(spots, texts):
        fig.add_annotation(x=1, xref="paper", y=y, text=text, showarrow=False, xanchor="left", xshift=6,
                           align="left", font=dict(color=TEXT, size=12))
    fig.update_yaxes(range=[bottom, top])


def ranking_bars(values, label):
    """`values` comes sorted, biggest first. Losses go to the left of the zero line."""
    fig = _figure(max(42 * len(values), 120) + 20, bargap=0.35)
    names = ["<br>".join(textwrap.wrap(n, 20)) for n in values.index]
    text = [label(v) for v in values]
    fig.add_bar(y=names, x=values, orientation="h", marker=dict(color=SERIES[0], cornerradius=4, line_width=0),
                text=text, textposition="outside", textfont=dict(color=TEXT, size=14), cliponaxis=False,
                hovertemplate="%{y}<br><b>%{text}</b><extra></extra>")
    low, high = min(values.min(), 0), max(values.max(), 0)
    room = (high - low or 1) * 0.45  # for the figures at the ends of the bars, also on phones
    fig.update_xaxes(visible=False, range=[low - room if low < 0 else 0, high + room])
    if low < 0:
        fig.add_vline(x=0, line=dict(color=TEXT_2, width=1))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=TEXT, size=13), ticks="outside", ticklen=6, tickcolor=PAGE)
    fig.update_layout(margin=dict(l=144, r=0, t=4, b=4))
    return fig


def shades(count):
    """`count` steps of blue. With fewer than five groups they still run from the lightest to the darkest."""
    return [SHADES[round(i * (len(SHADES) - 1) / max(count - 1, 1))] for i in range(count)]


def county_map(shapes, groups, hover, outlined, names, height=440):
    """`groups` is each place's group number by map code, `hover` its text, and `outlined` the codes to draw a line around.
    Places without a figure are gray, with their name from `names`."""
    fig = _figure(height)
    colors = shades(groups.max() + 1)
    steps = [(edge / len(colors), c) for i, c in enumerate(colors) for edge in (i, i + 1)]
    common = dict(geojson=shapes, showscale=False)
    fig.add_choropleth(locations=groups.index, z=groups, zmin=-0.5, zmax=len(colors) - 0.5, colorscale=steps,
                       marker_line=dict(color=PAGE, width=0.7), customdata=hover.reindex(groups.index),
                       hovertemplate="%{customdata}<extra></extra>", **common)
    rest = [f["id"] for f in shapes["features"] if f["id"] not in groups.index]
    if rest:
        fig.add_choropleth(locations=rest, z=[0] * len(rest), colorscale=[(0, GRID), (1, GRID)], marker_line=dict(color=PAGE, width=0.7),
                           text=[names[i] for i in rest], hovertemplate="%{text}<br><b>Not published</b><extra></extra>", **common)
    if len(outlined):
        fig.add_choropleth(locations=outlined, z=[0] * len(outlined), colorscale=[(0, "rgba(0,0,0,0)"), (1, "rgba(0,0,0,0)")],
                           marker_line=dict(color=TEXT, width=2), hoverinfo="skip", **common)
    fig.update_geos(visible=False, projection_type="mercator", bgcolor="rgba(0,0,0,0)",
                    lonaxis_range=[-78.45, -76.61], lataxis_range=[37.96, 39.75])  # the edges of the metro area
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), hoverlabel_align="left",
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")  # see-through, as it overlaps its neighbors on phones
    return fig


def map_legend(labels, some_missing=False):
    keys = list(zip(shades(len(labels)), labels)) + [(GRID, "Not published")] * some_missing
    key = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px"><i style="width:18px;height:14px;border-radius:3px;'
                  f'background:{color}"></i>{html.escape(label)}</span>' for color, label in keys)
    return f'<div style="display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px;color:{TEXT}">{key}</div>'
