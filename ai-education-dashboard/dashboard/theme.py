"""The project palette. Checked for light backgrounds only, so the app stays in light mode."""
from base64 import b64encode
from pathlib import Path

BRAND, ON_BRAND = "#1F689D", "#FFFFFF"  # selected buttons, and the text on them
# Every chart uses the first color. A second line or group takes the next one, always in this order.
# The teal is a lighter step of the palette's #088871, which is too close to the blue on the same chart.
SERIES = ["#1F689D", "#2BA58C", "#CF9A35", "#8E479D", "#E15A54"]  # blue, teal, gold, plum, coral
SHADES = ["#DDEAF4", "#A9CAE2", "#6CA3CB", "#2F77AC", "#123F63"]  # the blue in five steps, for maps
NO_FIGURE = "#DAD3D1"  # states with nothing to show on a map
KOFI = "https://ko-fi.com/ayrhills"  # where the tip button goes
PAGE, PANEL, GRID = "#FFFFFF", "#FAF7F6", "#E8E1DF"
TEXT, TEXT_2 = "#2B1D1B", "#6B5E5B"
TITLE_FONT = "'Dashboard Title', 'Source Sans', sans-serif"
# Montserrat Bold comes with the app, so the title looks the same on every device.
TITLE_FONT_FILE = Path(__file__).parent / "fonts" / "montserrat-bold.woff2"
TITLE_FONT_CSS = ("@font-face{font-family:'Dashboard Title';font-weight:700;src:url(data:font/woff2;base64,"
                  + b64encode(TITLE_FONT_FILE.read_bytes()).decode() + ") format('woff2')}")
