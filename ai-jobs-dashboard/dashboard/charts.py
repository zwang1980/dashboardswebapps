"""The house chart rules, one function each:

    level_bars     vertical bars, one for each exposure level
    ranking_bars   horizontal bars for ranked lists
    state_map      states shaded in groups
"""
import html
import textwrap

import plotly.graph_objects as go

from dashboard.theme import GRID, PAGE, SERIES, SHADES, TEXT, TEXT_2

CONFIG = {"displayModeBar": False, "scrollZoom": False}
DC = [(886, 306), (912, 306), (912, 332), (886, 332), (886, 306)]  # too small to see on the map, so it gets a square off the coast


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


def level_bars(values, label, axis="", prefix="", reference=None, inside=False, height=320):
    """`reference` is a (name, value) to compare the bars with, drawn as a dashed line. `inside` puts the figures in
    the middle of the bars, away from that line, where every bar is tall."""
    fig = _figure(height, bargap=0.45)
    text = [label(v) for v in values]
    fig.add_bar(x=list(values.index), y=values, marker=dict(color=SERIES[0], line_width=0, cornerradius=4), text=text,
                textposition="inside" if inside else "outside", insidetextanchor="middle", textangle=0,
                textfont=dict(color=PAGE if inside else TEXT, size=14), cliponaxis=False,
                hovertemplate="%{x} exposure<br><b>%{text}</b><extra></extra>")
    known = list(values.dropna()) + ([reference[1]] if reference else [])
    low, high = min(0, *known), max(0, *known)
    room = (high - low or 1) * 0.14  # for the figures above the bars
    fig.update_yaxes(tickformat="~s" if not axis else None, ticksuffix=axis, tickprefix=prefix, nticks=6,
                     range=[low - room if low < 0 else 0, high + room])
    fig.update_xaxes(tickfont=dict(color=TEXT, size=13))
    if low < 0:
        fig.update_yaxes(zeroline=True, zerolinecolor=TEXT_2, zerolinewidth=1)
    if reference:
        fig.add_hline(y=reference[1], line=dict(color=TEXT_2, width=1.5, dash="6px,4px"))
    return fig


def ranking_bars(values, label):
    """`values` comes sorted, biggest first. Losses go to the left of the zero line."""
    fig = _figure(48 * len(values) + 20, bargap=0.35)
    names = ["<br>".join(textwrap.wrap(n, 22, max_lines=3, placeholder="…")) for n in values.index]
    text = [label(v) for v in values]
    fig.add_bar(y=names, x=values, orientation="h", marker=dict(color=SERIES[0], cornerradius=4, line_width=0),
                text=text, textposition="outside", textfont=dict(color=TEXT, size=14), cliponaxis=False,
                customdata=list(values.index), hovertemplate="%{customdata}<br><b>%{text}</b><extra></extra>")
    low, high = min(values.min(), 0), max(values.max(), 0)
    room = (high - low or 1) * 0.6  # for the figures at the ends of the bars, also on phones
    fig.update_xaxes(visible=False, range=[low - room if low < 0 else 0, high + room])
    if low < 0:
        fig.add_vline(x=0, line=dict(color=TEXT_2, width=1))
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=TEXT, size=13), ticks="outside", ticklen=6, tickcolor=PAGE)
    fig.update_layout(margin=dict(l=158, r=0, t=4, b=4))
    return fig


def shades(count):
    """`count` steps of blue. With fewer than five groups they still run from the lightest to the darkest."""
    return [SHADES[round(i * (len(SHADES) - 1) / max(count - 1, 1))] for i in range(count)]


def state_map(shapes, groups, hover, outlined=None, height=460):
    """`groups` is each state's group number, `hover` its text, and `outlined` the state to draw a line around."""
    fig = _figure(height)
    colors = shades(groups.max() + 1)

    def add(rings, **style):
        x, y = [], []
        for ring in rings:
            x += [p[0] for p in ring] + [None]
            y += [p[1] for p in ring] + [None]
        fig.add_scatter(x=x, y=y, mode="lines", **style)

    outlines = {code: shapes[code] + ([DC] if code == "DC" else []) for code in groups.index}
    for code, rings in outlines.items():
        add(rings, fill="toself", fillcolor=colors[groups[code]], line=dict(color=PAGE, width=0.8), hoveron="fills",
            text=hover[code], hoverinfo="text")
    if outlined in outlines:
        for color, width in ((PAGE, 6), (TEXT, 2)):  # the white edge keeps the line visible on the darkest shade
            add(outlines[outlined], line=dict(color=color, width=width), hoverinfo="skip")
    fig.add_annotation(x=918, y=319, text="DC", showarrow=False, xanchor="left", font=dict(color=TEXT, size=13))
    fig.update_xaxes(visible=False, range=[0, 975])
    fig.update_yaxes(visible=False, range=[610, 0], scaleanchor="x")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), hoverlabel_align="left",
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")  # see-through, as it overlaps its neighbors on phones
    return fig


def map_legend(labels):
    key = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px"><i style="width:18px;height:14px;border-radius:3px;'
                  f'background:{color}"></i>{html.escape(label)}</span>' for color, label in zip(shades(len(labels)), labels))
    return f'<div style="display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px;color:{TEXT}">{key}</div>'
