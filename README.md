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

## Layout: BUILD · EXPLORE · ANALYZE

A top bar shows the tool, the current instance (project) and a **▶ Run** button. The left menu is grouped
into three sections:

| Section | Page | What you do there |
|---|---|---|
| **MODELS** | Model library (home page) | Each instance is a **model**: **cards** or **list** view (checkboxes), search, sort (recent, name, oldest), data status (✅ / ⚠️ / ⛔), path, last update, runs, linked data (coordinates, BIM, routes). Actions on the selection: **New** (copy of a model or empty tables), **Rename** (+ description), **Duplicate**, **Download** (.xlsx), **Delete** (with confirmation), **Import** (.xlsx or .zip), **Export** (re-importable .zip with coordinates, BIM models and routes), **Validate data**. **Open** loads the model into BUILD, EXPLORE and ANALYZE. **Run status queue** panel on the right. |
| **BUILD** | Input tables | List of the instance sheets by domain with row counts and a filter; table editor with **Add row, Duplicate, Delete, Import (CSV/Excel), Export (CSV), Validate** (empty cells, duplicates, negative values, unknown sites/modules/vehicles); save the instance under a new name (the original is never overwritten). |
| | Network (coordinates) | Latitude and longitude of each node with a map preview and **Geocode** (OpenStreetMap Nominatim, Internet needed). |
| | BIM models (IFC) | One IFC model per site: **import an .ifc** (IFC2x3, IFC4, IFC4x3) or **generate sample models** from the instance; editable **IFC element ↔ activity link** table. |
| | Design changes | Adapt the design to **module availability**: maximum available quantity per module, estimated production time; **rules** (substitute a share of a module with one or two others, e.g. Bedroom_std → Bedroom_fam or volumetric → 4 wall panels + 1 floor panel; change a quantity; factor on assembly duration) by site and activity; **automatic proposal**; impact (quantities, steel/concrete, warnings); **creation of a variant** of the input file (`design_changes` sheet for traceability). |
| | Disruption scenarios | Supplier delay, unreliable supplier, partial delivery, buffer stock, capacity or crew loss, longer trips, unavailable vehicle, site storage, deadline shift; sensitivity series in one go. |
| **EXPLORE** | Run the model (**Launch Pad**) | New run: model (4 GA-SSGS variants) with **Options** (quick / standard / thorough preset, population, generations, seeds, assembly modes), optional **existing base plan** to replan from without re-optimising it, **model horizon**, **scenario checklist** with Select all and Search, summary with estimated time, **Run** button. |
| | Run monitor | Progress of the current run and the list of all runs. |
| **ANALYZE** | Output tables | Indicators, scenario comparison, value of replanning, **interactive Gantt** (expandable overview, then one Gantt per level: factory, transport by vehicle, assembly by site or by activity; zoom, pan, tooltips, deadlines, base plan as ghost), completion by site, full tables, Excel export, comparison between runs. |
| | Network map | 3D view with icons (buildings rise with assembly progress, trucks on the road) or 2D view; **flows drawn on roads** (simplified offline highway network, or exact OSRM routes with Internet), width = delivered volume, direction arrows, moving dots = flows in progress, **▶ Play** button to animate periods, link table (km, time, volumes, trips). |
| | Dashboard | **Power BI / Tableau-style** layout: header band, plans A / B in a collapsible pane, **slicers** (sites, period window), **KPI tiles** with B-vs-A deltas (red ▲ / green ▼) and sparklines, card visuals with one palette (A blue, B orange). **Cross-filtering**: click a site (or box-select several) in "Assembly end by site" to filter every visual. Tabs: overview, costs, production, transport, assembly, critical resources, duration–cost space, insights, detailed indicators (CSV export). |
| | Comparison and resilience | Compares one or more runs (e.g. a model and its **design variant**, with the same scenarios): for each disruption, **loss without re-planning** (absorption), **loss with re-planning** (adaptation), **recovery**, retained performance, late sites; Absorbed / Adapted / Partially adapted / Vulnerable classification (adjustable thresholds); charts (losses, duration × cost map, **resilience curve** of assembly progress, exposed sites, cost items, run comparison); downloadable **generated conclusions** (.md, .xlsx). |
| | BIM model (IFC) | **3D viewer** of the site model, coloured by **assembly progress** of a computed plan (period slider), by module or by activity; click an element for its details; quantities by storey, type and activity compared with the required modules. With a disrupted plan: elements **behind** the base plan in red, **Delay by activity** mode, **deadline / planned finish / project delay / penalty**, progress at t, gap to planned progress and **SPI**, slippage by activity, S-curve with the deadline, “Delays by activity” tab. |

## Folder layout

```
app.py               main file (interface)
.streamlit/config.toml  colour theme
i18n.py              French / English translation (dictionary of displayed texts)
carte.py, carte3d.py network map (2D and 3D) and coordinate editor
tableau_bord.py      dashboard page
resilience.py        "Comparison and resilience" page (indicators, charts, conclusions)
bibliotheque.py      home page: model library, actions, run status queue
app_valid.py         table validation (BUILD and model library)
routes.py            road routes (embedded simplified highway network, optional OSRM, cache in donnees/routes/)
design.py            "Design changes" page (availability, rules, variants)
gantt.py             interactive Gantt charts (vis-timeline component in composants/gantt)
bim.py               BIM pages: IFC reader (pure Python), sample models, link with activities
composants/ifc_viewer/ IFC 3D viewer (web-ifc + three.js, prebuilt: nothing to install)
moteur.py            runs a computation in a separate process
run_scenarios.py     disruptions and indicators
modeles/             Yassine's 4 scripts, unmodified
donnees/             Excel instances
scenarios/           scenario libraries
icones/              node icons (PNG) and their SVG sources
```

## Design changes

Rules and availability are saved in `donnees/design/<model>.json` and follow the model in the library. A
variant is a new file with modified `req_modules` and `assembly_params` plus a `design_changes` log sheet
(ignored by Yassine's models, which read sheets by name); the original is never modified. **Assumptions**:
prod_capacity is read as units per period; conversion ratios (e.g. 1 volumetric module = 4 wall panels + 1
floor panel) and the assembly-duration factor are user inputs; module availability is declared by the user
(the file has no module availability calendar).

## BIM / IFC module

There are no ifcopenshell wheels for Python 3.8, so the geometry is computed **in the browser** by web-ifc
(WebAssembly) inside a static Streamlit component, and the semantics (storeys, elements, Psets, quantities)
by a small pure-Python STEP reader in `bim.py`. No extra dependency; works on Streamlit Community Cloud.
Elements are linked to activities by the saved link table, else an `Activite` / `Activity` Pset property,
else an automatic split (elements sorted by storey, spread over activities in proportion to required
modules). Sample models are plausible modular complexes generated from req_modules, inspired by a Revit model:
three wings of different heights (curtain walls with mullions and an entrance canopy, ribbon windows,
punched windows with louvres and balconies), hip roofs with overhangs. Floor panels → slabs, wall panels →
façades, volumetric modules inside; windows follow their wall's activity and roofs the last activity. They
are not the real designs.

## Notes

* Default map coordinates are **assumptions** (Montreal–Quebec City region); the instance only contains
  travel times. Replace them in step 1, domain "Network (coordinates)".
* The base map needs an Internet connection; "No background map (offline)" works without it.
* Translations live in the `EN` dictionary of `i18n.py` (key = French text, value = English text); a missing
  entry is shown in French.

## December 12 additions

1. **Guided workflow** (5 steps, ⓘ help on every parameter).
2. **GA presets** (Quick, Standard, Thesis = Hamouda table 6.1: pop. 100 × 300 gen., elite 15, 5 seeds),
   progress bar with ETA, **95 % confidence intervals** across seeds.
3. **Mid-project rescheduling at period t**: assembly activities started before t keep their start and
   mode; others cannot start before t. Yassine's scripts are untouched (the decoder is wrapped).
4. Delivery-schedule generator and optional `module_availability` sheet.
5. **Disruption library** from the literature corpus + **Monte-Carlo** draws (MC_ scenarios, extra tab).
6. **One-click report** (Word .docx or printable HTML/PDF).
7. UX: selections kept on language switch, explained error messages, per-session **dark mode**.

Assumptions to validate: only assembly is frozen at t; library probabilities/magnitudes are placeholders;
`module_availability` is not read by the GA model; the Thesis preset follows table 6.1.

## Earned value (EVM)

ANALYZE › Result tables › Gantt › **💰 Earned value (EVM)** tab (scenario vs. the baseline plan of the same seed): status date t,
PV, EV, AC, BAC, CV = EV − AC, SV = EV − PV, CPI = EV / AC, SPI = EV / PV, percent complete, earned schedule (ES), time-based SPI,
EAC = BAC / CPI; S-curves, per-site table, CSV exports. Costed work packages: assembly activities and transport trips. Optional:
storage costs (only known as totals) spread over a reconstructed inventory profile (assumption). Module: `evm.py`.

## Baseline plan results

ANALYZE › **🧭 Baseline plan results** (`base_resultats.py`, also a tile on the home page) gathers everything the model produces
without disruption, by run and seed: summary, sites and deadlines, schedule (Gantt), factory and transport, resources, budget
S-curve (PV), comparison of baseline plans across runs and Excel export.

## Importing scenarios from Excel

BUILD › Disruption scenarios › **📥 Import scenarios from Excel** (`scen_import.py`): download the Excel template (a `scenarios`
sheet with drop-down lists and examples, instructions, disruption list, admissible targets for the open model), fill it in, drop
it back; each row is checked, previewed, then imported (replace or append) and saved to `scenarios/` without overwriting.

## P1 experiment: integrated planning and supply chain integration

EXPLORE › Launch Pad › “P1 experiment” compares the integrated multi-project plan with project-by-project
planning (each site optimised alone, then decoded together) and hierarchical planning (push production,
maximum delivery lots, assembly-only GA), on the base plan and each scenario, with disruption detection
delays Δ for the integrated plan. Results in ANALYZE › “Integration (P1)”: H1a/H1b/H1c verdicts,
cumulative flow curves, visibility, mediation and a mechanism test. Code in `integration_p1.py` and
`p1_integration_page.py`; outputs in the `P1_*` sheets and `plans_p1.pkl`.
