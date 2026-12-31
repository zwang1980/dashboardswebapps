"""Run from this folder:  python -m unittest"""
import unittest

import pandas as pd
from streamlit.testing.v1 import AppTest

from dashboard import data
from refresh import ipeds


def app():
    return AppTest.from_file("../streamlit_app.py", default_timeout=60).run()


def pick(at, label, value):
    widget = next(w for w in [*at.button_group, *at.selectbox] if w.label == label)
    widget.set_value(value).run()
    return at


class Degrees(unittest.TestCase):
    def test_counts_first_majors_and_degrees_only(self):
        rows = [("1", "11.0102", "1", "7", "5"), ("1", "11.0102", "2", "7", "9"), ("1", "11.0102", "1", "6", "9"), ("1", "11.0103", "1", "7", "9"),
                ("1", "30.7102", "1", "5", "2"), ("1", "30.7001", "1", "5", "3"), ("1", "99", "1", "17", "8"), ("1", "99", "1", "18", "4")]
        table = ipeds.degrees(pd.DataFrame(rows, columns=["UNITID", "CIPCODE", "MAJORNUM", "AWLEVEL", "CTOTALT"]))
        self.assertEqual(dict(zip(table["field"] + ", " + table["level"], table["degrees"])),
                         {"All, Doctorate": 12, "Artificial intelligence, Master's": 5, "Data science and analytics, Bachelor's": 5})

    def test_saved_data_passes_the_checks_and_missing_colleges_do_not(self):
        states, colleges = data.load()
        ipeds.check(states, colleges)
        with self.assertRaisesRegex(ValueError, "do not add up"):
            ipeds.check(states, colleges.iloc[1:])
        with self.assertRaisesRegex(ValueError, "no degrees"):
            ipeds.check(states[(states["state"] != "VA") | (states["year"] != 2020)], colleges)

    def test_a_field_is_empty_before_it_had_a_code(self):
        states, _ = data.load()
        us = data.by_state(states, "Data science and analytics")[data.US]
        self.assertTrue(us.loc[:2019].isna().all() and us.loc[2020:].notna().all())

    def test_notes_cover_every_state(self):
        notes, shapes = data.load_notes()
        self.assertEqual(set(notes["courses"]["access"]), set(data.STATES))
        self.assertEqual({f["id"] for f in shapes["features"]}, set(data.STATES))
        self.assertEqual((len(notes["guidance"]["states"]), len(notes["guidance"]["task_force"])), (35, 34))


class Page(unittest.TestCase):
    def test_every_filter(self):
        at = app()
        self.assertFalse(at.exception)
        for level in (data.US, "State"):
            pick(at, "Level", level)
            for field in data.FIELDS:  # Virginia has no AI degrees, so this covers the empty charts too
                pick(at, "Field of Study", field)
                self.assertFalse(at.exception, (level, field))
        for label, options in {"Shade States By": ["Number of degrees", "High schools offering", "Students taking", "AI guidance"],
                               "Show Counts As": ["Yearly change"], "Compare Rate With US": ["Off"], "Rank By": ["Most degrees added"],
                               "Change Over": ["5 years"], "Rank States By": ["Number of degrees"], "Compare": ["Over 5 Years"],
                               "Time Range": ["Last 5 years", "Since 2010"], "Field of Study": ["Data science and analytics"],
                               "State": ["Alaska", "Wyoming", "District of Columbia", "California"]}.items():
            for option in options:
                pick(at, label, option)
                self.assertFalse(at.exception, (label, option))

    def test_key_figures(self):
        at = app()
        states, _ = data.load()
        end = states["year"].max()
        shown = {m.label: m.value for m in at.metric}
        self.assertEqual(shown["AI Degrees"], f"{data.by_state(states, 'Artificial intelligence').loc[end, data.US]:,.0f}")
        pick(at, "Level", "State")
        self.assertEqual({m.label: m.value for m in at.metric}["High Schools Offering a Course, 2026"], "69%")


if __name__ == "__main__":
    unittest.main()
