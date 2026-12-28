"""Run from this folder:  python -m unittest"""
import unittest
from unittest import mock

import pandas as pd
from streamlit.testing.v1 import AppTest

from dashboard import charts, data
from refresh import bls, house_prices, industries, sales_tax, virginia


class Downloads(unittest.TestCase):
    def test_bls_keeps_missing_months_and_rejects_refusals(self):
        answer = {"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"seriesID": "A", "data": [
            {"year": "2025", "period": "M11", "value": "1,204.5"}, {"year": "2025", "period": "M10", "value": "-"},
            {"year": "2025", "period": "M13", "value": "9"}]}]}}
        self.assertEqual(bls.parse(answer), {"A": {"2025-11": 1204.5, "2025-10": None}})
        with self.assertRaisesRegex(ValueError, "daily limit"):
            bls.parse({"status": "REQUEST_NOT_PROCESSED", "message": ["daily limit"]})

    def test_sales_tax_reads_both_layouts(self):
        names = {"bedford county": "019", "bland county": "021"}
        year = "Locality,Month,Year,Tax\nBedford County,1,2010,10\nBedford city,1,2010,5\nBland County,2,2010,\n"
        self.assertEqual(sales_tax.parse(year, names), [("019", "2010-01", 10), ("019", "2010-01", 5), ("021", "2010-02", None)])
        month = ('\ufeffVIRGINIA DEPARTMENT OF TAXATION,\nSALES OF,MONTH-OCT 2026\n,\n019   BEDFORD,"1,000.50"\n'
                 '021   BLAND,"2.00"\nTotal,"$1,002.50"\n')
        self.assertEqual(sales_tax.parse(month, names), [("019", "2026-10", 1000.5), ("021", "2026-10", 2)])
        with self.assertRaisesRegex(ValueError, "do not add up"):
            sales_tax.parse(month.replace("$1,002.50", "$2,002.50"), names)

    def test_house_prices_use_one_version_filed_by_quarter(self):
        text = ("hpi_type,hpi_flavor,frequency,level,place_name,place_id,yr,period,index_nsa,index_sa,rstderr,note\n"
                "traditional,all-transactions,quarterly,MSA,x,1,2026,3,250.5,,,\n"
                "traditional,purchase-only,quarterly,MSA,x,1,2026,3,300,,,\n")
        self.assertEqual(house_prices.parse(text, ["1"]), {"1": {"2026-07": 250.5}})
        with self.assertRaises(ValueError):
            house_prices.parse(text, ["1", "2"])


    def test_hidden_industries_stay_empty(self):
        text = ("own_code,industry_code,agglvl_code,disclosure_code,month3_emplvl\n5,722,75,,40\n5,336,75,N,0\n5,999,75,,3\n"
                "5,7221,76,,40\n2,722,75,,8\n2,10,71,,90\n5,10,71,,500\n")
        self.assertEqual(industries.parse_detail(text),
                         {"Restaurants and bars": 40, "Transportation equipment": None, "State government": 90})

    def test_a_metro_sum_is_empty_when_one_county_is_hidden(self):
        def fetch(ids, *args, **kwargs):
            return {i: {"2026-05": 10.0, "2026-06": None if i == "ENU511051012" else 10.0} for i in ids}
        with mock.patch.object(industries.bls, "fetch", fetch):
            rows = {(item, month): jobs for _, _, item, month, jobs in industries.sector_rows({"M": ["51", "52"]}, 2026, 2026)}
        self.assertEqual(rows["Construction", "2026-05"], 20)
        self.assertTrue(pd.isna(rows["Construction", "2026-06"]))
        self.assertEqual(rows["Manufacturing", "2026-06"], 20)


class SavedData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tables = {level.removesuffix(".parquet"): pd.read_parquet(data.DATA / level) for level in data.LEVELS.values()}

    def test_passes_the_checks_and_a_partial_month_does_not(self):
        virginia.check(self.tables)
        virginia.check_industries(data.load_industries())
        t = self.tables["county"]
        late = (t.area == "Bath County") & (t.measure == "unemployed") & (t.month >= t.month.max())
        with self.assertRaisesRegex(ValueError, "county unemployed"):
            virginia.check(self.tables | {"county": t[~late]})

    def test_counties_add_up_to_the_state(self):
        """The state's newest labor force figure is revised before the counties' are, so that month can be a little apart."""
        for measure, allowed in (("sales_tax", 1), ("labor_force", 4_500)):
            totals = {}
            for level in ("county", "state"):
                t = self.tables[level]
                t = t[(t["measure"] == measure) & ~t["adjusted"]]
                totals[level] = t.groupby("month")["value"].sum(min_count=1).dropna()
            county, state = totals["county"], totals["state"]
            self.assertLess((county - state).abs().max(), allowed, measure)

    def test_waits_until_every_level_has_a_new_month(self):
        old = {i: {"2020-01": 3.0} for i in virginia.FIRST_LOOK.values()}
        new = {i: {"2099-01": 3.0} for i in old}
        self.assertEqual(virginia.waiting_for(self.tables, old, {"001": {"2020-01": 1}}), ["state", "metro", "county", "sales tax"])
        self.assertEqual(virginia.waiting_for(self.tables, new, {"001": {"2020-01": 1}}), ["sales tax"])
        self.assertEqual(virginia.waiting_for(self.tables, new, {"001": {"2099-01": 1}}), [])


class Industries(unittest.TestCase):
    def test_top10_rankings(self):
        jobs = pd.DataFrame({"Big": [1000, 990], "Up": [100, 130], "Tiny": [3, 9], "Hidden": [500, None]},
                            index=pd.to_datetime(["2025-06-01", "2026-06-01"])).asfreq("MS")
        def names(ranking):
            return list(data.top10(jobs, ranking, 12, jobs.index[-1])[1].index)
        self.assertEqual(names("Most jobs"), ["Big", "Up", "Tiny"])
        self.assertEqual(names("Most jobs added"), ["Up", "Tiny"])
        self.assertEqual(names("Most jobs lost"), ["Big"])
        self.assertEqual(names("Fastest growing (%)"), ["Up"])  # Tiny started with too few jobs

    def test_every_metro_area_has_enough_industries_for_a_top_10(self):
        table = data.load("MSA")
        for name in table["area"].unique():
            jobs = data.Jobs(data.Area(table, name), "MSA", data.load_industries())
            wide = jobs.get(jobs.groups()[0])
            self.assertGreaterEqual(wide.dropna(how="all").iloc[-1].notna().sum(), 9, name)


class Map(unittest.TestCase):
    def test_every_county_has_an_outline(self):
        shapes, places = data.load_map()
        self.assertEqual({f["id"] for f in shapes["features"]}, set(places["fips"]))
        self.assertEqual(set(places["name"]), set(data.load("County")["area"]))
        self.assertEqual(set(places["metro_name"].dropna()), set(data.load("MSA")["area"]))

    def test_equal_figures_share_a_shade(self):
        groups = data.shade_groups(pd.Series([1.0, 1.0, 1.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]))
        self.assertEqual(groups.iloc[:4].nunique(), 1)
        self.assertTrue(groups.is_monotonic_increasing)


class Charts(unittest.TestCase):
    def test_losses_go_left_of_zero(self):
        fig = charts.ranking_bars(pd.Series({"Up": 2.0, "Down": -1.0}), str)
        low, high = fig.layout.xaxis.range
        self.assertLess(low, -1)
        self.assertGreater(high, 2)

    def test_quarterly_lines_are_not_broken(self):
        area = data.Area(data.load("MSA"), "Richmond, VA")
        prices = area.get("house_prices")
        self.assertFalse(prices.isna().any().any())
        self.assertEqual(charts._dots(prices["Metro"]).count(8), 1)


DETAIL = ["Detailed industry", "Sector"]  # shown on screen as Detailed and Major sectors


class App(unittest.TestCase):
    def run_app(self, level):
        app = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
        self.widget(app, "button_group", "Level").set_value(level).run()
        self.assertFalse(app.exception)
        return app

    def widget(self, app, kind, label):
        return next(w for w in getattr(app, kind) if w.label == label)

    def try_options(self, app, kind, label, options=None):
        for option in options or self.widget(app, kind, label).options:
            self.widget(app, kind, label).set_value(option).run()
            self.assertFalse(app.exception, f"{label}: {option}")

    def titles(self, app):
        return {h.value for h in app.subheader}

    def every_filter(self, level):
        app = self.run_app(level)
        for button in ["Time Range", "Compare", "Shade Counties By", "Show Counts As", "Show", "Show Industry As", "Industry Detail"] + (
                ["Seasonal Adjustment"] if level == "State" else ["Compare Rate With Virginia"]):
            self.try_options(app, "button_group", button, DETAIL if button == "Industry Detail" else None)
        self.try_options(app, "selectbox", "Industry")
        for ranking in data.RANKINGS:
            self.widget(app, "button_group", "Rank By").set_value(ranking).run()
            for detail in DETAIL:
                self.widget(app, "button_group", "Industry Detail").set_value(detail).run()
                self.assertFalse(app.exception, f"{ranking}: {detail}")
                if ranking != data.RANKINGS[0]:  # switched off for the ranking by size
                    self.try_options(app, "button_group", "Change Over")

    def test_every_state_filter(self):
        self.every_filter("State")

    def test_every_metro_filter(self):
        self.every_filter("MSA")

    def test_every_county_filter(self):
        self.every_filter("County")

    def test_opens_on_the_last_two_years(self):
        self.assertEqual(self.widget(self.run_app("State"), "button_group", "Time Range").value, "Last 2 years")

    def test_every_metro_area(self):
        app = self.run_app("MSA")
        self.assertEqual(len(self.widget(app, "selectbox", "Metro Area").options), 10)
        self.try_options(app, "selectbox", "Metro Area")
        self.assertEqual(len(app.metric), 8)

    def test_a_range_before_the_newest_quarter_and_one_after_it(self):
        app = self.run_app("County")
        self.widget(app, "button_group", "Time Range").set_value("Custom").run()
        months = [pd.Timestamp(m) for m in ("2007-01-01", "2007-12-01", "2026-07-01", "2026-10-01")]
        for first, last in (months[:2], months[2:]):
            app.select_slider[0].set_value((first, last)).run()
            self.assertFalse(app.exception, f"{first} to {last}")

    def test_every_county(self):
        app = self.run_app("County")
        self.assertEqual(len(self.widget(app, "selectbox", "County or City").options), 133)
        self.try_options(app, "selectbox", "County or City")

    def test_metro_charts_show_only_for_metro_areas(self):
        metro_only = {"Average Weekly Hours", "House Price Index: Year over Year"}
        self.assertLessEqual(metro_only, self.titles(self.run_app("MSA")))
        for level in ("State", "County"):
            shown = self.titles(self.run_app(level))
            self.assertFalse(metro_only & shown)
            self.assertLessEqual({"Unemployment Rate", "Unemployment", "Labor Force", "Employment", "Local Sales Tax Collections",
                                  "Unemployment Rate by County and City", "Job Growth by Industry: Year over Year", "Most Jobs"}, shown)


if __name__ == "__main__":
    unittest.main()
