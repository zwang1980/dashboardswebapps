"""The house chart rules, one function each:

    count_bars   vertical bars for counts
    rate_lines   lines for rates
    top10_bars   horizontal bars for top 10 lists
"""
import html
import math
import textwrap

import pandas as pd
import plotly.graph_objects as go

from dashboard.theme import GRID, PAGE, SERIES, TEXT, TEXT_2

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
    if len(index) <= 30:
        return dict(**span, tickformat="%b<br>%Y", nticks=5)  # few enough to stay level on phones
    years = len(index) / 12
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


def count_bars(series, hover, clip=None, height=320):
    fig = _figure(height, bargap=0.25 if len(series) < 80 else 0.12)
    fig.add_bar(x=series.index, y=series, marker=dict(color=SERIES[0], line_width=0,
                cornerradius=4 if len(series) < 80 else 0),
                customdata=[hover(v) for v in series], hovertemplate="%{x|%B %Y}<br><b>%{customdata}</b><extra></extra>")
    fig.update_xaxes(**_date_axis(series.index))
    fig.update_yaxes(tickformat="~s", rangemode="tozero", nticks=6)
    if clip:
        low = -clip if series.min() < 0 else 0
        fig.update_yaxes(range=[low, clip])
    if series.min() < 0:
        fig.update_yaxes(zeroline=True, zerolinecolor=TEXT_2, zerolinewidth=1)
    return fig


def rate_lines(wide, colors, height=320):
    """`colors` maps each column to its palette color, so a series keeps its color when filtered."""
    fig = _figure(height, hovermode="x unified")
    several = wide.shape[1] > 1
    for name in wide.columns:
        fig.add_scatter(x=wide.index, y=wide[name], name=name, mode="lines+markers", connectgaps=False, cliponaxis=False,
                        marker=dict(size=_dots(wide[name]), color=colors[name], line_width=0, opacity=1),
                        line=dict(color=colors[name], width=2.5), hovertemplate="%{y:.1f}%")
    fig.update_xaxes(**_date_axis(wide.index), hoverformat="%B %Y")
    fig.update_yaxes(ticksuffix="%", nticks=6)
    if several:
        fig.update_layout(margin_r=96)
    else:
        fig.update_layout(margin_r=48)
    _end_labels(fig, wide, several, height)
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


def _end_labels(fig, wide, with_names, height):
    ends = sorted((wide[c].dropna().iloc[-1], c) for c in wide.columns if wide[c].notna().any())
    low, high = wide.min().min(), wide.max().max()
    texts = [("<br>".join(textwrap.wrap(c, 12)) + f"<br><b>{v:.1f}%</b>") if with_names else f"<b>{v:.1f}%</b>" for v, c in ends]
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


def top10_bars(values, label):
    """`values` comes sorted, biggest first."""
    fig = _figure(50 * max(len(values), 3) + 20, bargap=0.4)
    names = ["<br>".join(textwrap.wrap(n, 20)) for n in values.index]
    text = [label(v) for v in values]
    fig.add_bar(y=names, x=values.abs(), orientation="h", marker=dict(color=SERIES[0], cornerradius=4, line_width=0),
                text=text, textposition="outside", textfont=dict(color=TEXT, size=14), cliponaxis=False,
                hovertemplate="%{y}<br><b>%{text}</b><extra></extra>")
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=TEXT, size=13), ticks="outside", ticklen=6, tickcolor=PAGE)
    fig.update_layout(margin=dict(l=140, r=0, t=4, b=4))
    fig.update_xaxes(visible=False, range=[0, values.abs().max() * 1.5 if len(values) else 1])
    return fig
