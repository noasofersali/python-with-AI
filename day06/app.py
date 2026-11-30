import math
import numbers
import re
from pathlib import Path
from uuid import uuid4

from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename

from logic import ALPHA, analyze_csv

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")

app = Flask(__name__)
UPLOAD_FOLDER = BASE_DIR / "uploads"
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER


# ---------------------------------------------------------------------------
# Template filters: how numbers are shown on the page.
# ---------------------------------------------------------------------------
def _is_missing(value):
    return value is None or (isinstance(value, float) and math.isnan(value))


@app.template_filter("num")
def format_number(value, digits=3):
    """Whole numbers without decimals, other numbers rounded, missing values as a dash."""
    if _is_missing(value):
        return "—"
    if not isinstance(value, numbers.Number):
        return value
    if float(value).is_integer():
        return f"{int(value)}"
    return f"{value:.{digits}f}"


@app.template_filter("pval")
def format_p_value(value):
    if _is_missing(value):
        return "—"
    return "< 0.001" if value < 0.001 else f"{value:.3f}"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def page_sections(analysis, alpha, baseline=None, notes=None):
    """Data the result templates need.

    baseline: the analysis with nothing excluded. notes: {(unit, day): note} for excluded points.
    """
    notes = notes or {}
    group_table = analysis["group_table"]
    anova_table = analysis["anova_table"]
    # p-value with all measurements, only for days that have excluded points
    baseline_p = {}
    if baseline is not None:
        days_with_exclusions = {day for _, day in analysis["excluded_points"]}
        baseline_p = {
            row["Day"]: row["p"]
            for row in baseline["anova_table"].to_dict("records")
            if row["Day"] in days_with_exclusions
        }
    return {
        "alpha": alpha,
        "group_columns": list(group_table.columns),
        "group_rows": group_table.to_dict("records"),
        "anova_columns": list(anova_table.columns),
        "anova_rows": anova_table.to_dict("records"),
        "baseline_p": baseline_p,
        "excluded_points": [
            {"unit": unit, "day": day, "note": notes.get((unit, day), "")}
            for unit, day in analysis["excluded_points"]
        ],
    }


MAX_NOTE_LENGTH = 300


def valid_points(points):
    """Check the excluded points sent by the browser.

    Each point is [unit ID, day] or [unit ID, day, note]. The note is optional and may be empty.
    """
    def valid(point):
        if not isinstance(point, list) or len(point) not in (2, 3):
            return False
        unit, day, *rest = point
        note = rest[0] if rest else ""
        return (
            isinstance(unit, str)
            and isinstance(day, (int, float)) and not isinstance(day, bool)
            and (note is None or (isinstance(note, str) and len(note) <= MAX_NOTE_LENGTH))
        )
    return isinstance(points, list) and all(valid(point) for point in points)


def find_upload(upload_id):
    if not isinstance(upload_id, str) or not UPLOAD_ID_PATTERN.fullmatch(upload_id):
        return None
    matches = [path for path in Path(app.config["UPLOAD_FOLDER"]).glob(f"{upload_id}_*.csv") if path.is_file()]
    return matches[0] if len(matches) == 1 else None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    results = None
    alpha_value = request.form.get("alpha", str(ALPHA))

    if request.method == "POST":
        uploaded_file = request.files.get("file")
        if uploaded_file is None or not uploaded_file.filename:
            error = "Please choose a CSV file to upload."
        elif Path(uploaded_file.filename).suffix.lower() != ".csv":
            error = "Only .csv files are accepted."
        else:
            try:
                alpha = float(alpha_value)
            except ValueError:
                error = "Significance level (alpha) must be a number between 0 and 1."
            if error is None:
                try:
                    app.config["UPLOAD_FOLDER"].mkdir(parents=True, exist_ok=True)
                    upload_id = uuid4().hex
                    filename = f"{upload_id}_{secure_filename(uploaded_file.filename)}"
                    saved_path = app.config["UPLOAD_FOLDER"] / filename
                    uploaded_file.save(saved_path)
                    analysis = analyze_csv(saved_path, alpha=alpha)

                    results = {
                        **page_sections(analysis, alpha),
                        "upload_id": upload_id,
                        "file_name": uploaded_file.filename,
                        "detected_columns": analysis["detected_columns"],
                        "plot_data": analysis["plot_data"],
                    }
                except ValueError as exc:
                    error = str(exc)
                except (OSError, UnicodeDecodeError) as exc:
                    error = f"Could not read or process that CSV file: {exc}"

    return render_template("index.html", error=error, results=results, alpha_value=alpha_value)


@app.post("/recalculate")
def recalculate():
    """Rerun the analysis without the points the user clicked on.

    Expects JSON:
        {"upload_id": "...", "alpha": 0.05,
         "excluded_points": [["118", 2, "hemolyzed sample"], ["122", 0, ""], ["101", 1]]}
    Each point is [unit ID, day] with an optional note explaining why it was excluded.
    Notes are only shown on the page; they don't affect the statistics.
    Returns the updated page sections (rendered from the templates) and the new plot data.
    """
    payload = request.get_json(silent=True) or {}
    path = find_upload(payload.get("upload_id"))
    if path is None:
        return jsonify(error="The uploaded CSV could not be found. Please upload it again."), 404

    excluded_points = payload.get("excluded_points", [])
    if not valid_points(excluded_points):
        return jsonify(
            error=f"excluded_points must be a list of [unit ID, day] or [unit ID, day, note] "
                  f"(notes up to {MAX_NOTE_LENGTH} characters)."
        ), 400
    alpha = payload.get("alpha", ALPHA)
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)):
        return jsonify(error="Alpha must be a number between 0 and 1."), 400

    notes = {
        (point[0], float(point[1])): (point[2] or "").strip()
        for point in excluded_points if len(point) == 3
    }
    points = [point[:2] for point in excluded_points]

    try:
        analysis = analyze_csv(path, alpha=alpha, excluded_points=points)
        baseline = analyze_csv(path, alpha=alpha) if analysis["excluded_points"] else None
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return jsonify(error=str(exc)), 400

    sections = page_sections(analysis, alpha, baseline, notes)
    return jsonify({
        "summary_html": render_template("_summary.html", results=sections),
        "excluded_html": render_template("_excluded.html", results=sections),
        "tables_html": render_template("_tables.html", results=sections),
        "plot_data": analysis["plot_data"],
    })


if __name__ == "__main__":
    app.run()
