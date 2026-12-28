"""Run from the project folder:  python -m unittest"""
import unittest
from unittest import mock

import pandas as pd
from streamlit.proto.Metric_pb2 import Metric
from streamlit.testing.v1 import AppTest

from dashboard import charts, data
from refresh import fred, national


def monthly(values, start="2025-01-01", name="A"):
    return pd.DataFrame({name: values}, index=pd.date_range(start, periods=len(values), freq="MS"))


def rows(area, measure, group, item, adjusted, values):
    return pd.DataFrame({"area": area, "measure": measure, "group": group, "item": item, "adjusted": adjusted,
                         "month": pd.date_range("2024-01-01", periods=len(values), freq="MS"), "value": values})


class Calculations(unittest.TestCase):
    def test_parse_keeps_missing_months_and_rejects_error_pages(self):
        self.assertEqual(fred.parse("observation_date,UNRATE\n2025-09-01,4.4\n2025-10-01,\n"),
                         {"UNRATE": {"2025-09": 4.4, "2025-10": None}})
        with self.assertRaises(ValueError):
            fred.parse("<html>Busy</html>")

    def test_missing_month_gives_no_change(self):
        out = data.change(monthly([100, None, 103, 105]), 1)["A"]
        self.assertTrue(out.iloc[:3].isna().all())
        self.assertEqual(out.iloc[3], 2)

    def test_top10_loss_ranking_keeps_only_losses(self):
        jobs = pd.concat([monthly([100, 90], name="Down"), monthly([100, 120], name="Up"),
                          monthly([50, 30], name="Further down")], axis=1)
        month, values = data.top10(jobs, "Most jobs lost", 1, jobs.index[-1])
        self.assertEqual(dict(values), {"Further down": -20, "Down": -10})

    def test_falls_back_when_only_one_kind_is_published(self):
        area = data.Area(rows("X", "unemployment_rate", "Everyone", "Everyone", False, [4.0, 4.1]), "X", adjusted=True)
        self.assertFalse(area.get("unemployment_rate", "Everyone").attrs["adjusted"])

    def test_clips_only_extreme_months(self):
        usual = pd.Series([100, -120, 150] * 12)
        self.assertIsNone(charts.clip_limit(usual))
        self.assertEqual(charts.clip_limit(pd.concat([usual, pd.Series([-20000])])), 200)


# Options whose label on screen differs from the value behind it.
OPTIONS = {"Industry Detail": ["Detailed industry", "Sector"]}


class Refresh(unittest.TestCase):
    def test_waits_until_every_release_has_a_new_month(self):
        saved = pd.concat([rows("Test Area", m, "Total", "a", False, [1.0, 2.0, 3.0]) for m in national.FIRST_LOOK])
        old = {i: {"2024-03": 3.0, "2024-04": None} for i in national.FIRST_LOOK.values()}
        new = {i: {"2024-03": 3.0, "2024-04": 4.0} for i in old}
        self.assertEqual(national.still_waiting_for(saved, old), list(national.FIRST_LOOK))
        self.assertEqual(national.still_waiting_for(saved, new | {"CPIAUCNS": old["CPIAUCNS"]}), ["cpi"])
        self.assertEqual(national.still_waiting_for(saved, new), [])

    def test_rejects_a_release_that_is_only_partly_there(self):
        saved = pd.read_parquet(national.OUT)
        national.check(saved)
        late = (saved.measure == "unemployment_rate") & (saved.item == "Men") & (saved.month == saved.month.max())
        with self.assertRaisesRegex(ValueError, "unemployment_rate"):
            national.check(saved[~late])


class RefreshNote(unittest.TestCase):
    def test_next_refresh_follows_the_data_and_the_calendar(self):
        def due(newest, today):
            return data.refresh_note("National", pd.Timestamp(newest), pd.Timestamp(today)).split("Next refresh: ")[1]

        self.assertEqual(due("2026-11-01", "2027-01-13"), "Jan 13, 2027.")
        self.assertEqual(due("2026-11-01", "2027-01-14"), "as soon as all the new data is out.")
        self.assertEqual(due("2026-12-01", "2027-01-14"), "Feb 11, 2027.")
        self.assertEqual(due("2027-11-01", "2027-12-11"), "mid-January 2028.")


class Lines(unittest.TestCase):
    def test_month_between_gaps_still_gets_a_dot(self):
        self.assertEqual(charts._dots(monthly([1, 2, None, 3, None, 4, 5])["A"]), [0, 0, 0, 8, 0, 0, 8])


class App(unittest.TestCase):
    def run_app(self):
        app = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
        self.assertFalse(app.exception)
        return app

    def widget(self, app, kind, label):
        return next(w for w in getattr(app, kind) if w.label == label)

    def try_every_option(self, *filters):
        for adjusted in (True, False):
            for kind, label in filters:
                app = self.run_app()
                self.widget(app, "button_group", "Seasonal Adjustment").set_value("Adjusted" if adjusted else "Not adjusted").run()
                for option in OPTIONS.get(label) or self.widget(app, kind, label).options:
                    self.widget(app, kind, label).set_value(option).run()
                    self.assertFalse(app.exception, f"{label}: {option}, adjusted={adjusted}")

    def test_page_and_unemployment_filters(self):
        self.try_every_option(("button_group", "Time Range"), ("button_group", "Break Down By"))

    def test_jobs_filters(self):
        self.try_every_option(("button_group", "Show"), ("selectbox", "Industry"))

    def test_top10_filters(self):
        self.try_every_option(("button_group", "Rank By"), ("button_group", "Change Over"), ("button_group", "Industry Detail"))

    def test_county_style_level_shows_only_what_it_has(self):
        """A level with several areas, unadjusted rates only, and no prices or industries."""
        table = pd.concat([rows(a, "unemployment_rate", "Everyone", "Everyone", False, [4.0 + i / 10 for i in range(30)])
                           for a in ("Adams County", "Brown County")])
        with mock.patch.object(data, "available_levels", lambda: ["National"]), \
                mock.patch.object(data, "load", lambda level: table):
            import streamlit as st
            st.cache_data.clear()
            app = self.run_app()
            st.cache_data.clear()
        self.assertEqual(self.widget(app, "selectbox", "Area").options, ["Adams County", "Brown County"])
        self.assertEqual({b.label for b in app.button_group}, {"Time Range", "Compare"})
        self.assertEqual({h.value for h in app.header}, {"Filters", "Jun 2026", "Unemployment"})

    def test_key_figures_are_green_for_good_news_and_red_for_bad(self):
        def page(unemployment, jobs, compare="Year over Year"):
            """The first value is a year before the last one."""
            table = pd.concat([rows("Test Area", "unemployment_rate", "Everyone", "Everyone", True, unemployment),
                               rows("Test Area", "jobs", "Total", "All industries", True, jobs)])
            import streamlit as st
            st.cache_data.clear()
            with mock.patch.object(data, "available_levels", lambda: ["National"]), \
                    mock.patch.object(data, "load", lambda level: table):
                app = self.run_app()
                self.widget(app, "button_group", "Compare").set_value(compare).run()
                self.assertFalse(app.exception)
            st.cache_data.clear()
            return [(m.proto.color, m.proto.direction) for m in app.metric]

        green, red, gray = Metric.GREEN, Metric.RED, Metric.GRAY
        up, down, none = Metric.UP, Metric.DOWN, Metric.NONE
        flat = [100.0] * 12
        self.assertEqual(page([5.0] * 12 + [4.0], flat + [101.0])[0], (green, down))
        self.assertEqual(page([4.0] * 12 + [5.0], flat + [101.0])[0], (red, up))
        self.assertEqual(page([4.0] * 13, flat + [101.0])[0], (gray, none))
        self.assertEqual(page([4.0] * 13, flat + [101.0])[1], (green, up))
        self.assertEqual(page([4.0] * 13, flat + [99.0])[1], (red, down))
        self.assertEqual(page([4.0] * 13, flat + [100.0])[1], (gray, none))
        # Up on the year, down on the month
        rate, jobs = [4.0] * 11 + [6.0, 5.0], [100.0] * 11 + [103.0, 102.0]
        self.assertEqual(page(rate, jobs), [(red, up), (green, up)])
        self.assertEqual(page(rate, jobs, "Month over Month"), [(green, down), (red, down)])


if __name__ == "__main__":
    unittest.main()
