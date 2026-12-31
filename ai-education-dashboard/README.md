# AI and education dashboard

AI-related degrees by state and college, AI in schools and national surveys, built with Streamlit on the same design as
[`virginia-dashboard/`](../virginia-dashboard).

    pip install -r requirements.txt
    streamlit run streamlit_app.py
    python -m unittest

| Figures | Source | How it gets here |
|---|---|---|
| Degrees by college, field, level and year | IPEDS Completions survey, National Center for Education Statistics | `python -m refresh.ipeds`, about 150 MB of downloads |
| State AI guidance and task forces | Education Commission of the States, April 2026 | By hand, in `data/notes.json` |
| High school courses | CodeAI (formerly Code.org), The State of Digital Fluency, 2026 | By hand, in `data/notes.json` |
| Surveys | RAND, Pew Research Center, School Pulse Panel | By hand, in `data/notes.json` |
| Map outlines | Census Bureau 2023 boundary file, 1:20,000,000 | `data/map.json` |

- **Fields** are federal program codes: artificial intelligence 11.0102, data science and analytics 30.70 and 30.71, computer science
  11.0101 and 11.0701. They are in `FIELD_CODES` in `dashboard/data.py`; run the refresh again after changing them.
- The data science and analytics codes were new in 2019–20, so that field is empty before then.
- Degrees are associate, bachelor's, master's and doctoral, by first major, in the 50 states and DC. Certificates are left out.
- NCES publishes a new school year each fall. The newest year is provisional and is replaced at the next refresh.
