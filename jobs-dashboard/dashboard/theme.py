"""The project palette. Checked for light backgrounds only, so the app stays in light mode."""
BRAND, ON_BRAND = "#1F689D", "#FFFFFF"  # title and selected buttons, and the text on those buttons
# Every chart uses the first color. A second line or group takes the next one, always in this order.
# The teal is a lighter step of the palette's #088871, which is too close to the blue on the same chart.
SERIES = ["#1F689D", "#2BA58C", "#CF9A35", "#8E479D", "#E15A54"]  # blue, teal, gold, plum, coral
PAGE, PANEL, GRID = "#FFFFFF", "#FAF7F6", "#E8E1DF"
TEXT, TEXT_2 = "#2B1D1B", "#6B5E5B"
TITLE_FONT = "'Times New Roman', Times, 'Liberation Serif', serif"  # phones without Times New Roman use their own serif
