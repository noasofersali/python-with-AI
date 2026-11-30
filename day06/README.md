# Day 06 – Hemolysis Web App: New Design and Interactive Plot

## Overview

This website analyzes **blood hemolysis results** and compares them between treatment groups over time.
You upload a CSV file, and the app runs the statistics for each day and shows the results as summary cards,
tables and an interactive plot. 

Today's version adds a new design, an interactive chart where you can
exclude single measurements and see the statistics update right away, and notes that record why each
measurement was excluded.

## What the website does

1. You upload a **CSV file** with a unit/subject ID, a group, a time/day and a hemolysis value,
   and choose the significance level (α, 0.05 by default).
2. The app **detects the columns automatically**, even if they have different names
   (for example "Haemolysis", "Day", "Bag"), including Hebrew column names. It also works with
   "wide" files that have one hemolysis column per day.
3. For **each day** it runs a **one-way ANOVA** to test whether the groups differ. It also reports
   Levene's test (equal variances) and, when the result is significant, a **Tukey HSD** test that
   shows which pairs of groups differ.
4. It shows the results as **summary cards** and **tables**, and draws an **interactive plot**
   of every unit over time with the group means.
5. You can **click points on the plot to exclude single measurements** and see right away
   how the statistics change.

## Added features (new in day06)

- **A completely new design**: card layout, summary cards with a "Significant / Not significant"
  badge, cleaner tables and automatic **dark mode**.
- **Design separated from the Python code**: all the HTML is in templates and all the styling in
  one CSS file.
- **Interactive Plotly chart** instead of a static Matplotlib image, with details on hover.
- **Click to exclude or include a measurement**, with the ANOVA, the tables and the
  group means recalculated instantly.
- **Notes on excluded points**, explaining why each one was excluded.
- **Before/after comparison**: each affected day shows the p-value with all measurements,
  and is highlighted if exclusions change whether the result is significant.
- **Automated tests** for both the analysis and the website.

More details on each change are below.

## Main tools used

| Tool | What it was used for |
|---|---|
| **Python** | The main programming language. |
| **Flask** | The web framework: the upload page and the `/recalculate` route that runs after each click. |
| **Jinja2 templates** (part of Flask) | Building the HTML pages, split into reusable pieces. |
| **pandas** | Reading the CSV, detecting the columns and organizing the data. |
| **SciPy** | The statistics: one-way ANOVA, Levene's test and Tukey HSD. |
| **Plotly.js** | The interactive chart in the browser (loaded from the internet). |
| **HTML, CSS and JavaScript** | The page layout, the design (CSS variables, dark mode) and the chart interactions (`plot.js`). |
| **pytest** | The automated tests in `test_logic.py` and `test_app.py`. |

## What changed from day04

- **Design moved out of Python.** `app.py` no longer builds HTML tables (`to_html`). It sends plain data
  (lists of rows) to the templates, and the templates decide how it looks.
- **Templates split into pieces:**
  - `base.html`: the shared layout (head, header, footer)
  - `index.html`: the page content (upload form, error message)
  - `_results.html`: the results section
  - `_table.html`: one reusable table template for both result tables
- **All styling in one CSS file:** `static/css/style.css`. The colors, fonts and spacing are
  **CSS variables** at the top of the file, so changing ~10 lines changes the whole site.
- **New look:** card layout, Inter font, summary cards per day with F, p and a
  "Significant / Not significant" badge, column chips, tables with sticky headers, zebra rows and right-aligned numbers.
- **Dark mode**, automatic from the computer's settings.
- **Interactive plot** (Plotly, drawn in the browser instead of a Matplotlib image):
  - **Hover** over a point to see the unit, the day and the exact hemolysis value.
    Hover over a group mean to see the mean ± SEM and n.
  - **Click** a point to exclude that one measurement (that unit on that day): it turns into a gray ×,
    and the ANOVA, the summary cards, the tables and the group means are recalculated without it.
    The unit's other days stay in. Click it again (or "Include" in the "Excluded measurements" list)
    to bring it back. "Include all" restores everything.
  - **Notes:** when you click a point, a small box opens next to it where you can type why it was
    excluded (e.g. "hemolyzed sample") and press Enter or "Save note". The note is optional:
    click "Skip", press Esc or click anywhere else to continue without one. You can also add or change
    a note later in the "Excluded measurements" list. The note appears when you hover over the
    excluded point and is kept if you include the point and exclude it again.
    Notes don't change the statistics.
  - When measurements are excluded, each day with excluded measurements also shows the p-value **with all measurements**, and is highlighted
    if the result changed (significant ↔ not significant).
  - The chart takes its colors from `style.css`, so it follows the theme and dark mode.

## Project structure

| File / folder | What it is |
|---|---|
| `logic.py` | The business logic: reads the CSV, detects the columns, runs the ANOVA (optionally without excluded measurements) and prepares the plot data. |
| `app.py` | The Flask app: the upload page, the `/recalculate` route used when a point is clicked, and two filters that format numbers. |
| `templates/` | The HTML templates: `base.html`, `index.html`, `_results.html`, and the parts that are refreshed after a click (`_summary.html`, `_excluded.html`, `_tables.html`, `_table.html`). |
| `static/css/style.css` | All the website styling, including the chart's colors. The theme variables are at the top. |
| `static/js/plot.js` | The interactive chart: hover, click to exclude/include, and asking the server to recalculate. |
| `example_data/haemolysis_example.csv` | A **made-up example file** you can upload to try the app (see "Try it with the example file" below). |
| `uploads/` | Where the app saves uploaded CSV files. It is created automatically when the app starts, so it is not included in the repository. |
| `test_logic.py` | Tests for `logic.py`, including checks that the recalculated ANOVA matches scipy. |
| `test_app.py` | Tests for the web routes: the page after a click, notes, and bad requests. |
| `requirements.txt` | Required Python packages. |

## How to run

```
pip install -r requirements.txt
python app.py
```

Then open <http://127.0.0.1:5000> and upload a CSV.

> The chart library (Plotly) is loaded from the internet, so the browser needs internet access to show the plot.

### Try it with the example file

You don't need your own data to try the app. Upload **`example_data/haemolysis_example.csv`**,
leave α at 0.05 and click **Analyze**.

This file is **made up for demonstration**: it is not real research data. It has the same format
as a real hemolysis file:

| Column | Meaning |
|---|---|
| `ID` | The unit (blood bag) number: 24 units, 501–524 |
| `variable` | What was measured ("Hemolysis %") |
| `time` | The day of the measurement: 0, 1 or 2 |
| `value` | The hemolysis value (%) |
| `group` | The treatment group: group 1, group 2 or group 3 (8 units each) |

What you should see: on **day 0** there is no difference between the groups, on **day 1** a small
significant difference appears, and on **day 2** the groups are clearly different (group 3 has the
highest hemolysis). Try clicking a few points on the plot to exclude them and watch the p-values change.

To use your own data, upload any CSV with an ID, a group, a time/day and a hemolysis column.
The column names don't have to match exactly; the app detects them.

To run the tests:

```
python -m pytest -q test_logic.py test_app.py
```

## How to change the design

- **Colors, font, corner roundness:** edit the `:root { ... }` variables at the top of `static/css/style.css`
  (and the dark-mode block below it).
- **Plot colors:** edit `--group-1` … `--group-6` (and `--excluded` for excluded points) in `static/css/style.css`.
- **Page layout or wording:** edit the files in `templates/`. No Python changes needed.
