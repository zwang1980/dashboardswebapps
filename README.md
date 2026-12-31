# dashboardswebapps

Dashboards built from public data.

| Folder | What it is |
|---|---|
| [`jobs-dashboard/`](jobs-dashboard) | US jobs, unemployment, prices and pay, built with Streamlit |
| [`virginia-dashboard/`](virginia-dashboard) | Virginia unemployment, jobs, sales tax and house prices by state, metro area and county, built with Streamlit |
| [`washington-dashboard/`](washington-dashboard) | Washington, DC metro area unemployment, jobs and house prices by part, county and city, built with Streamlit |
| [`ai-education-dashboard/`](ai-education-dashboard) | AI-related college degrees by state and college, AI in schools and student surveys, built with Streamlit |
| `.streamlit/` | Colors shared by every Streamlit dashboard. Streamlit Community Cloud reads this only from the main folder. |
| `.github/workflows/` | Scheduled data refreshes, and an hourly visit to each dashboard so that Streamlit does not put it to sleep |
