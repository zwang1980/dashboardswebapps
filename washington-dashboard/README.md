# Washington metro area labor market dashboard

The whole metro area, its DC, Maryland and Virginia parts, and its 23 counties and cities, built with Streamlit on the same
design as [`virginia-dashboard/`](../virginia-dashboard). Nothing is seasonally adjusted, so places can be compared.

    pip install -r requirements.txt
    streamlit run streamlit_app.py
    python -m unittest

| Figures | Levels | Source |
|---|---|---|
| Unemployment, unemployment rate, labor force, employment | All | BLS Local Area Unemployment Statistics |
| Average weekly hours | Metro area, parts | BLS Current Employment Statistics |
| Jobs by industry | Metro area, parts | BLS Current Employment Statistics, monthly |
| Jobs by industry | Counties | BLS Quarterly Census of Employment and Wages, about five months behind |
| Sales tax collections (the local 1% share) | Virginia only: Northern Virginia and its counties | Virginia Department of Taxation, from data.virginia.gov |
| House price index (all transactions, quarterly) | Parts and USA | Federal Housing Finance Agency |
| Map outlines | Counties | Census Bureau 2023 boundary file, 1:500,000 |

`BLS_API_KEY=... python -m refresh.washington` downloads everything, checks it and rewrites `data/`. The key is free from
[BLS](https://data.bls.gov/registrationEngine/). On GitHub it is the repository secret `BLS_API_KEY`; never put it in a file.

- **Area:** the Washington-Arlington-Alexandria metro area, July 2023 definition. `data/localities.csv` lists its places.
- **Northern Virginia** is the Arlington-Alexandria-Reston division. BLS includes Jefferson County, West Virginia, in it.
- **Suburban Maryland** has no BLS figures of its own, because BLS groups Charles and Prince George's counties with DC. Its labor
  force is the four counties added up, and its jobs are the metro area minus the other two parts. Hours and house prices are for the
  Frederick-Gaithersburg-Bethesda division (Montgomery and Frederick counties).
- **State and local government** are one industry. BLS counts most of DC's government as state government in the metro figures
  and does not show it for DC, so apart they would give wrong figures for Maryland.
- **Sales tax:** Maryland no longer publishes monthly figures by county, and DC's are only pictures in PDF reports.
- **House prices:** FHFA publishes no index for the metro area as a whole.
