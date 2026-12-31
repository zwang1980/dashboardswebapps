"""The house chart rules, one function each:

    count_bars     vertical bars for counts
    rate_lines     lines for rates
    ranking_bars   horizontal bars for ranked lists and survey answers
    state_map      states shaded in groups
"""
import html
import math
import textwrap

import plotly.graph_objects as go

from dashboard.theme import GRID, PAGE, SERIES, SHADES, TEXT, TEXT_2

CONFIG = {"displayModeBar": False, "scrollZoom": False}
DC_SPOT = (-71.5, 36.3)  # in the ocean beside Washington, which is too small to see on the map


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


def _names_axis(fig, names, most=5):
    """A tick for every name, or for some of them when there are many, always with the last one."""
    step = math.ceil(len(names) / most)
    fig.update_xaxes(type="category", tickvals=list(names)[::-1][::step][::-1], range=[-0.6, len(names) - 0.4], tickangle=0)


def count_bars(series, hover, height=320, labels=False):
    """`labels` writes each figure above its bar, for charts with only a few."""
    fig = _figure(height, bargap=0.45 if labels else 0.25)
    text = [hover(v) for v in series]
    fig.add_bar(x=list(series.index), y=series, marker=dict(color=SERIES[0], line_width=0, cornerradius=4), customdata=text,
                hovertemplate="%{x}<br><b>%{customdata}</b><extra></extra>", cliponaxis=False,
                **(dict(text=text, textposition="outside", textfont=dict(color=TEXT, size=14)) if labels else {}))
    if labels:
        fig.update_xaxes(type="category")
        fig.update_layout(margin_t=24)
    else:
        _names_axis(fig, series.index)
    top = max(series.max(), 0)
    fig.update_yaxes(tickformat=",d" if top < 1000 else "~s", rangemode="tozero", nticks=6)
    if top < 5 and series.min() >= 0:
        fig.update_yaxes(dtick=1, range=[0, max(top, 1) * 1.1])
    if series.min() < 0:
        fig.update_yaxes(zeroline=True, zerolinecolor=TEXT_2, zerolinewidth=1)
    return fig


def rate_lines(wide, colors, text, height=320):
    """`colors` maps each column to its palette color, so a series keeps its color when filtered."""
    fig = _figure(height, hovermode="x unified")
    several = wide.shape[1] > 1
    for name in wide.columns:
        fig.add_scatter(x=list(wide.index), y=wide[name], name=name, mode="lines+markers", cliponaxis=False,
                        marker=dict(size=[0] * (len(wide) - 1) + [8], color=colors[name], line_width=0, opacity=1),
                        line=dict(color=colors[name], width=2.5), customdata=[text(v) for v in wide[name]],
                        hovertemplate="%{customdata}")
    _names_axis(fig, wide.index, 3 if several else 4)
    fig.update_yaxes(nticks=6)
    fig.update_layout(margin_r=96 if several else 48)
    _end_labels(fig, wide, several, height, text)
    return fig


def legend(colors):
    """A legend as HTML, so it wraps on phones without squeezing the chart."""
    return _keys(colors.items(), "width:18px;height:3px")


def _keys(items, shape):
    key = "".join(f'<span style="display:inline-flex;align-items:center;gap:6px"><i style="{shape};background:{color}"></i>'
                  f'{html.escape(name)}</span>' for name, color in items)
    return f'<div style="display:flex;flex-wrap:wrap;gap:4px 18px;font-size:14px;color:{TEXT}">{key}</div>'


def _end_labels(fig, wide, with_names, height, text):
    ends = sorted((wide[c].iloc[-1], c) for c in wide.columns)
    low, high = 0, wide.max().max() or 1
    texts = [("<br>".join(textwrap.wrap(c, 12)) + f"<br><b>{text(v)}</b>") if with_names else f"<b>{text(v)}</b>" for v, c in ends]
    pad = (high - low) * 0.06
    bottom, top = low, high + pad
    values = [v for v, _ in ends]
    lines = [t.count("<br>") + 1 for t in texts]
    spots = values
    for _ in range(4 if with_names else 0):  # making room for labels changes the scale, so settle in a few rounds
        px = (top - bottom) / (height - 56)
        spots = values[:1]
        for value, below, own in zip(values[1:], lines, lines[1:]):
            spots.append(max(value, spots[-1] + ((below + own) / 2 * 16 + 4) * px))
        top = max(high + pad, spots[-1] + 8 * lines[-1] * px)
    for y, label in zip(spots, texts):
        fig.add_annotation(x=1, xref="paper", y=y, text=label, showarrow=False, xanchor="left", xshift=6,
                           align="left", font=dict(color=TEXT, size=12))
    fig.update_yaxes(range=[bottom, top])


def ranking_bars(values, label, top=None):
    """`values` comes in the order to show. `top` fixes the end of the scale, so charts of percentages can be compared."""
    names = ["<br>".join(textwrap.wrap(n, 20)) for n in values.index]
    row = 42 if max(n.count("<br>") for n in names) < 2 else 56  # room for names of three lines
    fig = _figure(max(row * len(values), 84) + 20, bargap=0.35)
    text = [label(v) for v in values]
    fig.add_bar(y=names, x=values, orientation="h", marker=dict(color=SERIES[0], cornerradius=4, line_width=0),
                text=text, textposition="outside", textfont=dict(color=TEXT, size=14), cliponaxis=False,
                hovertemplate="%{y}<br><b>%{text}</b><extra></extra>")
    fig.update_xaxes(visible=False, range=[0, top or values.max() * 1.45])
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(color=TEXT, size=13), ticks="outside", ticklen=6, tickcolor=PAGE)
    fig.update_layout(margin=dict(l=144, r=0, t=4, b=4))
    return fig


def shades(count):
    """`count` steps of blue. With fewer than five groups they still run from the lightest to the darkest."""
    return [SHADES[round(i * (len(SHADES) - 1) / max(count - 1, 1))] for i in range(count)]


def state_map(shapes, colors, hover, outlined, height=430):
    """`colors` is each state's color by postal code, `hover` its text, and `outlined` a code to draw a line around."""
    fig = _figure(height)
    palette = sorted(set(colors))
    steps = [(edge / len(palette), c) for i, c in enumerate(palette) for edge in (i, i + 1)]
    fig.add_choropleth(geojson=shapes, locations=colors.index, z=[palette.index(c) for c in colors], zmin=-0.5, zmax=len(palette) - 0.5,
                       colorscale=steps, showscale=False, marker_line=dict(color=PAGE, width=0.8), customdata=hover.reindex(colors.index),
                       hovertemplate="%{customdata}<extra></extra>")
    if outlined:
        fig.add_choropleth(geojson=shapes, locations=[outlined], z=[0], colorscale=[(0, "rgba(0,0,0,0)"), (1, "rgba(0,0,0,0)")],
                           showscale=False, marker_line=dict(color=TEXT, width=2), hoverinfo="skip")
    fig.add_scattergeo(lon=[DC_SPOT[0]], lat=[DC_SPOT[1]], mode="markers+text", text=["DC"], textposition="middle right",
                       textfont=dict(color=TEXT_2, size=13), customdata=[hover["DC"]], hovertemplate="%{customdata}<extra></extra>",
                       marker=dict(symbol="square", size=14, color=colors["DC"], opacity=1,
                                   line=dict(color=TEXT if outlined == "DC" else PAGE, width=2 if outlined == "DC" else 0)))
    fig.update_geos(visible=False, projection_type="albers usa", bgcolor="rgba(0,0,0,0)")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), hoverlabel_align="left",
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")  # see-through, as it overlaps its neighbors on phones
    return fig


def map_legend(items):
    """`items` is a list of (label, color)."""
    return _keys(items, "width:18px;height:14px;border-radius:3px")
