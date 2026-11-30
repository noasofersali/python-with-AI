"""
Tests for app.py - the web pages and the /recalculate route used when a point is clicked.
"""
import io
import re

import pytest
from scipy import stats

from app import app
from test_logic import uneven_data


@pytest.fixture
def client(tmp_path):
    app.config.update(TESTING=True, UPLOAD_FOLDER=tmp_path)
    return app.test_client()


@pytest.fixture
def upload_id(client):
    """Upload the test CSV through the form, the way a user would, and return its upload ID."""
    csv = uneven_data().to_csv(index=False).encode()
    response = client.post(
        "/",
        data={"alpha": "0.05", "file": (io.BytesIO(csv), "uneven.csv")},
        content_type="multipart/form-data",
    )
    assert response.status_code == 200
    return re.search(r'data-upload-id="([a-f0-9]{32})"', response.get_data(as_text=True)).group(1)


def recalculate(client, upload_id, points):
    return client.post("/recalculate", json={"upload_id": upload_id, "alpha": 0.05, "excluded_points": points})


def card_values(summary_html):
    """Read F and p from the day cards, e.g. {0: ("1.23", "0.456"), ...}."""
    cards = re.findall(r'Day (\d+)</span>.*?<dd>([^<]+)</dd>.*?<dd>([^<]+)</dd>', summary_html, re.S)
    return {int(day): (f.strip(), p.strip()) for day, f, p in cards}


def expected_card(day, excluded):
    """F and p as the page should show them, calculated directly with scipy."""
    data = uneven_data()
    keep = data[(data["Day"] == day) & ~data.apply(lambda r: (r["Unit ID"], r["Day"]) in excluded, axis=1)]
    result = stats.f_oneway(*[keep[keep["Group"] == g]["Hemolysis %"] for g in "ABC"])
    p_text = "&lt; 0.001" if result.pvalue < 0.001 else f"{result.pvalue:.3f}"
    return f"{result.statistic:.2f}", p_text


# =====================================================================
# THE PAGE AFTER A CLICK SHOWS THE RIGHT ANOVA
# =====================================================================
def test_clicking_a_point_updates_the_cards_with_the_correct_anova(client, upload_id):
    response = recalculate(client, upload_id, [["B5", 7]])

    assert response.status_code == 200
    cards = card_values(response.get_json()["summary_html"])
    excluded = {("B5", 7)}
    for day in (0, 3, 7):
        assert cards[day] == expected_card(day, excluded)


def test_clicking_a_point_changes_only_its_day(client, upload_id):
    before = card_values(recalculate(client, upload_id, []).get_json()["summary_html"])
    after = card_values(recalculate(client, upload_id, [["B5", 7]]).get_json()["summary_html"])

    assert after[7] != before[7]
    assert after[0] == before[0]
    assert after[3] == before[3]


def test_card_shows_the_p_value_with_all_measurements(client, upload_id):
    summary = recalculate(client, upload_id, [["B5", 7]]).get_json()["summary_html"]

    _, p_all = expected_card(7, set())
    assert summary.count("With all measurements") == 1   # only on day 7
    assert f"With all measurements: p {p_all}" in summary


def test_excluded_point_is_listed_and_marked_in_the_plot(client, upload_id):
    result = recalculate(client, upload_id, [["B5", 7]]).get_json()

    assert 'data-restore-unit="B5"' in result["excluded_html"]
    assert 'data-note-unit="B5"' in result["excluded_html"]
    unit = next(u for u in result["plot_data"]["units"] if u["id"] == "B5")
    assert unit["excluded"] == [False, False, True]


def test_including_the_point_again_restores_the_original_page(client, upload_id):
    original = card_values(recalculate(client, upload_id, []).get_json()["summary_html"])
    recalculate(client, upload_id, [["B5", 7]])
    restored = recalculate(client, upload_id, []).get_json()

    assert card_values(restored["summary_html"]) == original
    assert restored["excluded_html"].strip() == ""
    assert "With all measurements" not in restored["summary_html"]


def test_day_sent_as_text_or_decimal_still_matches(client, upload_id):
    # The browser may send the day as 7 or 7.0; both must exclude the same point.
    as_int = recalculate(client, upload_id, [["B5", 7]]).get_json()["summary_html"]
    as_float = recalculate(client, upload_id, [["B5", 7.0]]).get_json()["summary_html"]
    assert card_values(as_int) == card_values(as_float)


# =====================================================================
# NOTES ON EXCLUDED MEASUREMENTS
# =====================================================================
def test_note_is_shown_next_to_its_excluded_point(client, upload_id):
    html = recalculate(client, upload_id, [["B5", 7, "hemolyzed sample"], ["A1", 0, ""]]).get_json()["excluded_html"]

    rows = re.findall(r'<li class="excluded-row">(.*?)</li>', html, re.S)
    assert len(rows) == 2
    a1 = next(row for row in rows if 'data-note-unit="A1"' in row)
    b5 = next(row for row in rows if 'data-note-unit="B5"' in row)
    assert 'value="hemolyzed sample"' in b5
    assert 'value=""' in a1


def test_note_is_optional(client, upload_id):
    # No note at all, an empty note and null are all fine.
    for point in (["B5", 7], ["B5", 7, ""], ["B5", 7, None]):
        response = recalculate(client, upload_id, [point])
        assert response.status_code == 200
        assert 'value=""' in response.get_json()["excluded_html"]


def test_note_does_not_change_the_statistics(client, upload_id):
    without_note = recalculate(client, upload_id, [["B5", 7]]).get_json()
    with_note = recalculate(client, upload_id, [["B5", 7, "pipetting error"]]).get_json()

    assert card_values(with_note["summary_html"]) == card_values(without_note["summary_html"])
    assert with_note["tables_html"] == without_note["tables_html"]


def test_note_with_html_is_shown_as_text(client, upload_id):
    html = recalculate(client, upload_id, [["B5", 7, '<b>x</b> "quoted"']]).get_json()["excluded_html"]

    assert "<b>x</b>" not in html
    assert "&lt;b&gt;x&lt;/b&gt; &#34;quoted&#34;" in html


def test_too_long_note_gives_400(client, upload_id):
    assert recalculate(client, upload_id, [["B5", 7, "x" * 301]]).status_code == 400
    assert recalculate(client, upload_id, [["B5", 7, "x" * 300]]).status_code == 200


# =====================================================================
# BAD REQUESTS ARE REJECTED
# =====================================================================
def test_unknown_upload_gives_404(client):
    assert recalculate(client, "0" * 32, []).status_code == 404
    assert recalculate(client, "../secret", []).status_code == 404


@pytest.mark.parametrize("points", [
    "B5", [["B5"]], [[5, 7]], [["B5", "7"]], [["B5", True]], [["B5", 7, 123]], [["B5", 7, "note", "extra"]],
])
def test_badly_formed_points_give_400(client, upload_id, points):
    assert recalculate(client, upload_id, points).status_code == 400
