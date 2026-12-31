"""The look of the page: buttons, dropdowns, key figures and title, the same as on the national dashboard."""
import streamlit as st

from dashboard.theme import BRAND, ON_BRAND, TEXT, TEXT_2, TITLE_FONT, TITLE_FONT_CSS


def apply():
    st.html(f"<style>{TITLE_FONT_CSS}</style>")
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
            ".st-key-key_figures>:last-child:nth-child(odd){grid-column:1/-1}} "
            # The comparison button lines up with the month beside it, or sits just below it on phones
            ".st-key-figures_header{row-gap:0} .st-key-figures_header [data-testid=stButtonGroup]{position:relative;top:8px} "
            "@media(max-width:640px){.st-key-figures_header{row-gap:10px} .st-key-figures_header [data-testid=stButtonGroup]{top:0}} "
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
    st.html("<style>.st-key-key_figures [data-testid=stMetricValue]{font-size:1.75rem}</style>")
    # The map is wide and low, so on phones it would sit in the middle of a tall empty box
    st.html("<style>@media(max-width:640px){.st-key-map{margin:-105px 0;position:relative;z-index:0} "
            "[data-testid=stExpander]{position:relative;z-index:1}}</style>")
    # The title sits above the filters. Where the left menu is closed, as on phones, the page shows it instead.
    st.html("<style>.stMainBlockContainer :is([data-testid=stLayoutWrapper]:has(>.st-key-page_title),.st-key-page_title){display:none} "
            ".stApp:has([data-testid=stSidebar][data-collapsed=true]) .stMainBlockContainer "
            ":is([data-testid=stLayoutWrapper]:has(>.st-key-page_title),.st-key-page_title){display:flex} "
            "@media(max-width:640px){.stMainBlockContainer :is([data-testid=stLayoutWrapper]:has(>.st-key-page_title),.st-key-page_title){display:flex}}</style>")
    st.html("<style>.st-key-tip{margin-top:1rem} .st-key-tip [data-testid=stLinkButton] a{border-radius:5px;width:168px}</style>")


def key_figure_columns(count):
    """Key figures: all in one row up to five, otherwise four across. Two across where the page is narrower than 700px."""
    across = count if count <= 5 else 4
    wide = f"calc({100 / across}% - {12 * (across - 1) / across}px)"
    st.html("<style>.st-key-key_figures{display:grid;gap:12px;"
            f"grid-template-columns:repeat(auto-fill,minmax(clamp({wide},(700px - 100%)*999,50% - 6px),1fr))}}</style>")


def title(name, subtitle):
    return (f'<div style="white-space:nowrap">'
            f'<h1 style="margin:0;padding:0;font-size:1.5rem;font-weight:700;letter-spacing:-.02em;line-height:1.2;color:{TEXT};font-family:{TITLE_FONT}">{name}</h1>'
            f'<p style="margin:4px 0 0;font-size:.875rem;color:{TEXT_2};overflow:hidden;text-overflow:ellipsis">{subtitle}</p></div>')
