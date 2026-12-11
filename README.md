# Decision-support tool for Yassine's GA-SSGS model

Bilingual (**English / French**) Streamlit web app around Yassine Hamouda's GA-SSGS model, which plans
off-site construction as one integrated chain: **factory production → transport → on-site assembly**
across several sites. The app lets you **edit the input data**, **build disruption scenarios**, **run the
four model variants** and **explore the results** (indicators, scenario comparison, Gantt charts, a 3D network
map and a dashboard based on the analyses in Yassine's thesis). Yassine's code is not modified: it is imported
as is from `modeles/`.

Choose the language with the **"Langue · Language"** selector at the top of the sidebar. French is the
reference language (see `LISEZMOI.md` for the French documentation).

## Run locally

Requirements: Python 3.8 or later (tested with Streamlit 1.40, the last version available for Python 3.8,
and with the current Streamlit release).

```
pip install -r requirements.txt
streamlit run app.py
```

or double-click `lancer_windows.bat` (Windows) / run `./lancer_mac_linux.sh` (macOS, Linux).
The app opens at http://localhost:8501.

## Deploy on Streamlit Community Cloud

Main file: `app.py`; dependencies: `requirements.txt`. The `resultats/` folder is not in the repository,
so the deployed app starts with no results: run a "Quick test" in step 3 first. Files saved on the Cloud
(instances, scenarios, results) are lost when the app restarts or goes to sleep, so download anything you
want to keep. A long run can also be interrupted when the app sleeps; run "Standard" or "Thorough" efforts
locally.

## The six steps

| Step | What you do there |
|---|---|
| **1. Input data** | Choose or import an Excel instance and edit its sheets by domain: sites and deadlines, suppliers and materials (delivery schedule with chart), factory, transport (fleet, travel times), assembly (modes, resources), **network (latitude and longitude of each node, with a map preview, saved in the `coordonnees_noeuds` sheet that the model ignores)**. Save under a new name: the original is never overwritten. |
| **2. Disruption scenarios** | Build a library of disruptions: supplier delay, unreliable supplier, partial delivery, buffer stock, factory capacity loss, crew loss, longer trips, unavailable vehicle, site storage capacity, deadline shift. Sensitivity series in one go (e.g. delays 10; 20; 40; 80, optionally crossed with buffer stocks). |
| **3. Run the model** | Choose the objective (min duration, min cost, or one under a constraint on the other), the computing effort, seeds, free or fastest assembly modes, and replanning. The run continues in the background. |
| **4. Results** | Indicators, base plan vs disrupted plan without replanning (absorption) vs with replanning (adaptation), value of replanning, Gantt chart, completion by site, comparison between runs, Excel export. |
| **5. Network map** | Suppliers → factory → sites in a **3D view with icons** (buildings rise with assembly progress, trucks on the road) or a 2D view, with a period slider. Works without results ("network only"). |
| **6. Dashboard** | Indicators and analyses from the thesis (tables 6.4, 6.5, 7.4; figures 6.9 to 6.14, 7.11, 7.12): cost items, production batches, trips, assembly modes, critical resources, material stocks, duration–cost space and non-dominated plans, with plan A / plan B comparison. |

## Folder layout

```
app.py               main file (interface)
i18n.py              French / English translation (dictionary of displayed texts)
carte.py, carte3d.py network map (2D and 3D) and coordinate editor
tableau_bord.py      dashboard page
moteur.py            runs a computation in a separate process
run_scenarios.py     disruptions and indicators
modeles/             Yassine's 4 scripts, unmodified
donnees/             Excel instances
scenarios/           scenario libraries
icones/              node icons (PNG) and their SVG sources
```

## Notes

* Default map coordinates are **assumptions** (Montreal–Quebec City region); the instance only contains
  travel times. Replace them in step 1, domain "Network (coordinates)".
* The base map needs an Internet connection; "No background map (offline)" works without it.
* Translations live in the `EN` dictionary of `i18n.py` (key = French text, value = English text); a missing
  entry is shown in French.
