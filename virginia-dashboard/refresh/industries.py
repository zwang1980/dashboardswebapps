"""Jobs by industry from the Quarterly Census of Employment and Wages (QCEW), a count of nearly all jobs.

It is the only source with industries for counties. It comes out about five months after each quarter, and BLS hides an
industry where the figure would give away a single employer. Hidden figures stay empty here; they are never estimated.

    Sector              every month since 2006, for counties and for the metro areas with no monthly survey of industries
    Detailed industry   the newest quarter's last month, and the same month one and five years earlier
"""
import csv
import io
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from refresh import bls
from refresh.web import fetch

FILE = "https://data.bls.gov/cew/data/api/{}/{}/area/{}.csv"
TOTAL, PRIVATE = "10010", "10510"
SECTORS = {
    "1051011": "Natural resources and mining", "1051012": "Construction", "1051013": "Manufacturing",
    "1051021": "Trade, transportation and utilities", "1051022": "Information", "1051023": "Financial activities",
    "1051024": "Professional and business services", "1051025": "Private education and health services",
    "1051026": "Leisure and hospitality", "1051027": "Other services",
}
GOVERNMENT = {"1": "Federal government", "2": "State government", "3": "Local government"}
# Private industries by three-digit NAICS code
DETAILED = {
    "111": "Crop farming", "112": "Livestock farming", "113": "Forestry and logging", "114": "Fishing and hunting",
    "115": "Support activities for farming", "211": "Oil and gas extraction", "212": "Mining, except oil and gas",
    "213": "Support activities for mining", "221": "Utilities", "236": "Construction of buildings",
    "237": "Heavy and civil engineering construction", "238": "Specialty trade contractors", "311": "Food manufacturing",
    "312": "Beverage and tobacco products", "313": "Textile mills", "314": "Textile product mills",
    "315": "Apparel manufacturing", "316": "Leather products", "321": "Wood products", "322": "Paper products",
    "323": "Printing", "324": "Petroleum and coal products", "325": "Chemicals", "326": "Plastics and rubber products",
    "327": "Nonmetallic mineral products", "331": "Primary metals", "332": "Fabricated metal products", "333": "Machinery",
    "334": "Computer and electronic products", "335": "Electrical equipment and appliances",
    "336": "Transportation equipment", "337": "Furniture manufacturing", "339": "Miscellaneous manufacturing",
    "423": "Durable goods wholesalers", "424": "Nondurable goods wholesalers", "425": "Wholesale agents and brokers",
    "441": "Motor vehicle and parts dealers", "444": "Building material and garden stores",
    "445": "Food and beverage stores", "449": "Furniture, electronics and appliance stores",
    "455": "General merchandise stores", "456": "Health and personal care stores", "457": "Gas stations and fuel dealers",
    "458": "Clothing, shoe and jewelry stores", "459": "Sporting goods, hobby, book and other stores",
    "481": "Air transportation", "482": "Rail transportation", "483": "Water transportation", "484": "Truck transportation",
    "485": "Transit and ground passenger transportation", "486": "Pipeline transportation",
    "487": "Scenic and sightseeing transportation", "488": "Support activities for transportation", "491": "Postal contractors",
    "492": "Couriers and messengers", "493": "Warehousing and storage", "512": "Motion pictures and sound recording",
    "513": "Publishing", "516": "Broadcasting and content providers", "517": "Telecommunications",
    "518": "Data processing and web hosting", "519": "Web search, libraries and archives", "521": "Central bank",
    "522": "Banks and other lenders", "523": "Securities, funds and investments", "524": "Insurance",
    "525": "Funds and trusts", "531": "Real estate", "532": "Rental and leasing", "533": "Lessors of intangible assets",
    "541": "Professional, scientific and technical services", "551": "Company management",
    "561": "Administrative and support services", "562": "Waste management", "611": "Private education",
    "621": "Doctors, clinics and home health care", "622": "Private hospitals", "623": "Nursing and residential care",
    "624": "Social assistance", "711": "Performing arts and spectator sports", "712": "Museums and historical sites",
    "713": "Amusement, gambling and recreation", "721": "Hotels and accommodation", "722": "Restaurants and bars",
    "811": "Repair and maintenance", "812": "Personal and laundry services",
    "813": "Religious, civic and professional groups", "814": "Private households",
}
UNCLASSIFIED = {"999"}


def sector_rows(places, first_year, last_year, split_government=()):
    """`places`: {area: [FIPS codes to add up]} -> [(area, group, item, month, jobs)]

    A sum is left empty in months when any of its parts is hidden. For the areas in `split_government` the detailed
    industries are the sectors too, with federal, state and local government apart.
    """
    codes = [TOTAL, PRIVATE, *SECTORS, *(f"10{k}10" for k in GOVERNMENT)]
    counties = sorted({c for parts in places.values() for c in parts})
    data = bls.fetch([f"ENU{c}{code}" for c in counties for code in codes], first_year, last_year, may_be_missing=True)
    table = pd.DataFrame({i: pd.Series(months, dtype=float) for i, months in data.items()}).sort_index()
    rows = []
    for area, parts in places.items():
        def add_up(code):
            return table[[f"ENU{c}{code}" for c in parts]].sum(axis=1, min_count=len(parts))
        total = add_up(TOTAL)
        items = [("Total", "All industries", total)] + [("Sector", name, add_up(code)) for code, name in SECTORS.items()]
        items.append(("Sector", "Government", total - add_up(PRIVATE)))
        if area in split_government:
            items += [("Detailed industry", name, series) for group, name, series in items[1:-1]]
            items += [("Detailed industry", name, add_up(f"10{k}10")) for k, name in GOVERNMENT.items()]
        rows += [(area, group, item, month, jobs) for group, item, series in items for month, jobs in series.items()]
    return rows


def parse_detail(text):
    """-> {industry: jobs in the quarter's last month, or None where hidden}"""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        level, owner, code = int(row["agglvl_code"]) % 10, row["own_code"], row["industry_code"]
        if level == 5 and owner == "5" and code not in UNCLASSIFIED:
            # Codes that were retired in 2022 have no name here. They are only in older files.
            name = DETAILED.get(code)
        elif level == 1 and owner in GOVERNMENT:
            name = GOVERNMENT[owner]
        else:
            continue
        if name:
            out[name] = None if row["disclosure_code"] == "N" else float(row["month3_emplvl"])
    return out


def detail_rows(places, year, quarter):
    """`places`: {area: FIPS code}"""
    wanted = [(area, code, y) for area, code in places.items() for y in (year, year - 1, year - 5)]
    with ThreadPoolExecutor(6) as pool:
        files = pool.map(lambda w: parse_detail(fetch(FILE.format(w[2], quarter, w[1])).decode("utf-8")), wanted)
        return [(area, "Detailed industry", item, f"{y}-{quarter * 3:02d}", jobs)
                for (area, _, y), found in zip(wanted, files) for item, jobs in found.items()]
