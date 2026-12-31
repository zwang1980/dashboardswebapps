"""Run from this folder:  python -m unittest

Uses made-up figures in a temporary folder, so it works without the BLS files."""
import contextlib
import io
import json
import random
import tempfile
import unittest
import zipfile
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from streamlit.testing.v1 import AppTest

from dashboard import charts, data
from refresh import occupations

CODES = {f"{major}-{n}011": (major + n) % 4 for major in range(11, 54, 2) for n in range(1, 8)}
STATES = [s for s in json.loads((data.DATA / "states_map.json").read_text()) if s != "US"]


def save(rows):
    book, out = Workbook(), io.BytesIO()
    for row in rows:
        book.active.append(row)
    book.save(out)
    return out.getvalue()


def make_downloads(folder):
    """Workbooks laid out like the ones from BLS."""
    rnd = random.Random(1)
    rows = [["Table 1"], ["Occupation title", "Occupation code", "Employment, 2025", "Employment, 2035", "Employment change, numeric, 2025-35",
                          "Employment change, percent, 2025-35", "Median annual wage, dollars, 2025", "AI exposure category"]]
    for i, (code, level) in enumerate(CODES.items()):
        now, change = rnd.randint(10, 3000), rnd.uniform(-20, 20)
        rows.append([f"Sample occupation with a fairly long name {code}", code, now, now * (1 + change / 100), 0, change,
                     ">=239,200" if i == 5 else rnd.randint(30_000, 200_000), occupations.LEVELS[level]])
    (folder / "ai-exposure-categories.xlsx").write_bytes(save(rows))
    head = ["AREA", "AREA_TITLE", "AREA_TYPE", "PRIM_STATE", "I_GROUP", "OCC_CODE", "OCC_TITLE", "O_GROUP", "TOT_EMP", "A_MEAN"]
    metros = [("47900", "Washington-Arlington-Alexandria, DC-VA-MD-WV"), ("40060", "Richmond, VA")]
    metros += [(str(10000 + i), f"Sample City {i}-Another Long City Name, {STATES[i]}") for i in range(12)]
    for name, areas in {"nat": [("99", "U.S.", "1", "US")],
                        "st": [(str(i), f"Sample State {s}", "2", s) for i, s in enumerate(STATES)] + [("72", "Puerto Rico", "3", "PR")],
                        "ma": [(a, t, "4", "XX") for a, t in metros] + [("99999", "Sample nonmetropolitan area", "6", "VA")]}.items():
        rows = [head]
        for area in areas:
            sizes = {c: rnd.randint(100, 90_000) for c in CODES}
            rows.append([*area, "cross-industry", "00-0000", "All Occupations", "total", sum(sizes.values()), 1])
            for i, (code, size) in enumerate(sizes.items()):
                hidden = name != "nat" and i % 23 == 0
                rows.append([*area, "cross-industry", code, "Sample", "detailed", "**" if hidden else size, "*" if i == 3 else rnd.randint(30_000, 200_000)])
        with zipfile.ZipFile(folder / f"oesm25{name}.zip", "w") as z:
            z.writestr(f"oesm25{name}/data_dl.xlsx", save(rows))


def setUpModule():
    global saved, temporary
    temporary = tempfile.TemporaryDirectory()
    folder = Path(temporary.name)
    make_downloads(folder)
    with contextlib.redirect_stdout(io.StringIO()):
        occupations.main(folder, folder / "data")
    (folder / "data" / "states_map.json").write_text((data.DATA / "states_map.json").read_text())
    saved, data.DATA = data.DATA, folder / "data"


def tearDownModule():
    data.DATA = saved
    temporary.cleanup()


class Refresh(unittest.TestCase):
    def test_reads_every_area_and_leaves_out_the_rest(self):
        about, areas, jobs, rated = data.load()
        self.assertEqual(about, {"period": "May 2025", "years": [2025, 2035]})
        self.assertEqual(areas["kind"].value_counts().to_dict(), {"state": 51, "metro": 14, "us": 1})
        self.assertEqual(len(rated), len(CODES))
        self.assertEqual(rated.loc[rated["top"], "pay"].tolist(), [239_200])

    def test_groups_get_a_rating_only_when_their_members_agree(self):
        exposure = {c: {"level": n} for c, n in {"13-1021": 3, "13-1022": 3, "11-1011": 1, "11-1012": 2, "29-2010": 1}.items()}
        self.assertEqual(occupations.rate("13-1020", exposure), 3)
        self.assertIsNone(occupations.rate("11-1010", exposure))
        self.assertEqual(occupations.rate("29-2011", exposure), 1)
        self.assertIsNone(occupations.rate("99-9999", exposure))


class Figures(unittest.TestCase):
    ROWS = pd.DataFrame({"title": ["A", "B", "C"], "level": [3, 3, 0], "jobs": [100.0, 300.0, 600.0], "pay": [100_000, None, 40_000]})

    def test_shares_and_pay(self):
        table = data.by_level(self.ROWS)
        self.assertEqual(table["share"].tolist(), [60, 0, 0, 40])
        self.assertEqual(table["pay"]["Very high"], 100_000)  # B has no yearly pay
        self.assertAlmostEqual(data.average_pay(self.ROWS), (100 * 100_000 + 600 * 40_000) / 700)

    def test_ties_share_a_place(self):
        values = pd.Series({"A": 30.04, "B": 30.01, "C": 35.0})
        self.assertEqual([data.rank(values, a) for a in "ABC"], [(2, True), (2, True), (1, False)])

    def test_losses_only_in_the_lost_rankings(self):
        t = pd.DataFrame({"title": ["Up", "Down"], "jobs": [100, 100], "future": [150, 90], "change": [50.0, -10.0]})
        self.assertEqual([list(data.top_outlook(t, r).index) for r in data.OUTLOOKS], [["Up"], ["Down"], ["Up"], ["Down"]])

    def test_map_has_every_state(self):
        shapes = data.load_map()
        self.assertEqual(len(shapes), 51)
        fig = charts.state_map(shapes, pd.Series(0, index=list(shapes)), dict.fromkeys(shapes, ""), "VA")
        self.assertEqual(len(fig.data), 53)  # and the two lines of the outline


class App(unittest.TestCase):
    def run_app(self, level):
        app = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
        next(w for w in app.button_group if w.label == "Level").set_value(level).run()
        self.assertFalse(app.exception)
        return app

    def every_filter(self, level):
        app = self.run_app(level)
        for kind in ("button_group", "selectbox"):
            for i, widget in enumerate(getattr(app, kind)):
                if widget.label != "Level":
                    for option in widget.options:
                        getattr(app, kind)[i].set_value(option).run()
                        self.assertFalse(app.exception, f"{widget.label}: {option}")
        return app

    def test_every_us_filter(self):
        self.every_filter("US")

    def test_every_state_filter(self):
        self.every_filter("State")

    def test_every_metro_filter(self):
        self.every_filter("MSA")

    def test_search(self):
        app = self.run_app("US")
        app.text_input[0].set_value("sample 11-1011").run()
        self.assertTrue(any(c.value.startswith("1 occupation.") for c in app.caption))
        app.text_input[0].set_value("nothing like this").run()
        self.assertFalse(app.exception)

    def test_waits_for_the_data_files(self):
        folder, data.DATA = data.DATA, Path("/nowhere")
        try:
            app = AppTest.from_file("../streamlit_app.py").run()
        finally:
            data.DATA = folder
        self.assertFalse(app.exception)
        self.assertIn("waiting", app.info[0].value)


if __name__ == "__main__":
    unittest.main()
