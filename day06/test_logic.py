"""
Tests for logic.py - CSV loading only.
"""
import pandas as pd
import pytest

from logic import analyze_csv

# =====================================================================
# Test is valid for up to 12 timepoints.
# =====================================================================
@pytest.fixture
def data():
    """Fake data: 3 groups x 4 units x 2 days = 24 rows."""
    rows = []
    for g, base in zip("ABC", (0.20, 0.30, 0.40)):
        for unit in range(1, 5):
            for day in (0, 7):
                rows.append({"Unit ID": f"{g}{unit}", "Group": g, "Day": day,
                             "Hemolysis %": round(base + 0.01 * unit + 0.1 * (day == 7), 3)})
    return pd.DataFrame(rows)


# =====================================================================
# PART 1 - IS THE FILE FOUND AND READ?
# =====================================================================
def test_part1_file_is_found_and_read(data, tmp_path):
    path = tmp_path / "data.csv"
    data.to_csv(path, index=False)

    result = analyze_csv(path)

    assert result["group_table"]["N"].sum() == 24


def test_part1_missing_file_gives_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        analyze_csv(tmp_path / "does_not_exist.csv")


# =====================================================================
# PART 2 - ARE THE COLUMNS RECOGNISED?
# =====================================================================
def test_part2_columns_are_recognised(data, tmp_path):
    path = tmp_path / "data.csv"
    data.to_csv(path, index=False)

    result = analyze_csv(path)

    assert result["detected_columns"] == {
        "ID": "Unit ID",
        "Group": "Group",
        "Time": "Day",
        "Hemolysis": "Hemolysis %",
    }

if __name__ == "__main__":
    pytest.main([__file__, "-v"])

  # =====================================================================
# PART 3 - IS THE ANOVA CALCULATED CORRECTLY?  (golden values)
# =====================================================================
def make_two_day_csv(groups, tmp_path):
    """Write a CSV from {"A": [values...], ...}. Day 1 = the values given.
    Day 2 = the same values + a small shift. (analyze_csv needs at least 2 days.)"""
    rows = []
    for group, values in groups.items():
        for i, value in enumerate(values, start=1):
            rows.append({"Unit ID": f"{group}{i}", "Group": group, "Day": 1, "Hemolysis %": value})
            rows.append({"Unit ID": f"{group}{i}", "Group": group, "Day": 2, "Hemolysis %": value + 0.05 * i})
    path = tmp_path / "golden.csv"
    pd.DataFrame(rows).to_csv(path, index=False)
    return path


def test_part3_anova_matches_independent_calculation(tmp_path):
    # Right answer for these numbers, worked out by hand and with statsmodels:
    #     F = 16.2126,  df = (2, 9),  p = 0.0010385
    path = make_two_day_csv({
        "A": [0.21, 0.25, 0.30, 0.27],
        "B": [0.35, 0.41, 0.38, 0.44],
        "C": [0.22, 0.28, 0.26, 0.31],
    }, tmp_path)

    anova = analyze_csv(path)["anova_table"]
    day1 = anova[anova["Day"] == 1].iloc[0]          # check day 1 only

    assert day1["F"] == pytest.approx(16.2126, rel=1e-4)
    assert day1["df between"] == 2
    assert day1["df within"] == 9
    assert day1["p"] == pytest.approx(0.0010385, rel=1e-3)
    assert day1["Decision"].startswith("SIGNIFICANT")   # p < 0.05


def test_part3_identical_groups_are_not_significant(tmp_path):
    # Two groups with exactly the same values -> no difference at all: F = 0, p = 1
    same = [0.21, 0.25, 0.30, 0.27]
    path = make_two_day_csv({"A": same, "B": same}, tmp_path)

    anova = analyze_csv(path)["anova_table"]
    day1 = anova[anova["Day"] == 1].iloc[0]

    assert day1["F"] == pytest.approx(0, abs=1e-9)
    assert day1["p"] == pytest.approx(1, abs=1e-9)
    assert day1["Decision"].startswith("NOT significant")  

# =====================================================================
# PART 4 - EXCLUDING SINGLE MEASUREMENTS (unit + day)
# =====================================================================
def test_part4_excluded_point_is_left_out_only_on_its_day(data, tmp_path):
    path = tmp_path / "data.csv"
    data.to_csv(path, index=False)

    result = analyze_csv(path, excluded_points=[("A1", 7)])

    groups = result["group_table"]
    n = groups.set_index(["Day", "Group"])["N"]
    assert n[(7, "A")] == 3          # A1 removed on day 7
    assert n[(0, "A")] == 4          # ...but still counted on day 0
    assert groups["N"].sum() == 23
    assert result["excluded_points"] == [("A1", 7.0)]
    anova = result["anova_table"].set_index("Day")
    assert anova.loc[0, "df within"] == 12 - 3
    assert anova.loc[7, "df within"] == 11 - 3


def test_part4_excluded_point_stays_in_the_plot_but_is_marked(data, tmp_path):
    path = tmp_path / "data.csv"
    data.to_csv(path, index=False)

    plot = analyze_csv(path, excluded_points=[("A1", 7)])["plot_data"]

    units = {unit["id"]: unit for unit in plot["units"]}
    assert len(units) == 12
    assert units["A1"]["x"] == [0.0, 7.0]
    assert units["A1"]["excluded"] == [False, True]
    assert units["A2"]["excluded"] == [False, False]
    group_a = next(group for group in plot["groups"] if group["name"] == "A")
    assert (group_a["n_units"], group_a["n_excluded_points"]) == (4, 1)


def test_part4_excluding_matches_deleting_the_row(data, tmp_path):
    path = tmp_path / "data.csv"
    data.to_csv(path, index=False)
    smaller = tmp_path / "smaller.csv"
    data[~((data["Unit ID"] == "B2") & (data["Day"] == 0))].to_csv(smaller, index=False)

    excluded = analyze_csv(path, excluded_points=[("B2", 0)])["anova_table"]
    deleted = analyze_csv(smaller)["anova_table"]

    assert excluded["F"].tolist() == pytest.approx(deleted["F"].tolist())
    assert excluded["p"].tolist() == pytest.approx(deleted["p"].tolist())


def test_part4_excluding_a_whole_group_on_one_day_gives_no_result_instead_of_crashing(data, tmp_path):
    path = tmp_path / "data.csv"
    data.to_csv(path, index=False)

    anova = analyze_csv(path, excluded_points=[(f"C{i}", 0) for i in range(1, 5)])["anova_table"]
    anova = anova.set_index("Day")

    assert pd.isna(anova.loc[0, "p"])
    assert anova.loc[0, "Decision"].startswith("Not available")
    assert not pd.isna(anova.loc[7, "p"])   # day 7 is not affected


# =====================================================================
# PART 5 - IS THE RECALCULATED ANOVA CORRECT?  (checked against scipy directly)
# =====================================================================
def uneven_data():
    """3 groups x 5 units x 3 days with uneven values, so every exclusion changes the result."""
    values = {
        "A": [[0.21, 0.30, 0.41], [0.25, 0.28, 0.35], [0.30, 0.36, 0.52], [0.27, 0.31, 0.38], [0.22, 0.40, 0.47]],
        "B": [[0.35, 0.50, 0.61], [0.41, 0.46, 0.66], [0.38, 0.55, 0.59], [0.44, 0.49, 0.71], [0.90, 1.40, 2.10]],
        "C": [[0.22, 0.27, 0.33], [0.28, 0.25, 0.39], [0.26, 0.33, 0.30], [0.31, 0.29, 0.44], [0.24, 0.30, 0.36]],
    }
    rows = []
    for group, units in values.items():
        for number, per_day in enumerate(units, start=1):
            for day, value in zip((0, 3, 7), per_day):
                rows.append({"Unit ID": f"{group}{number}", "Group": group, "Day": day, "Hemolysis %": value})
    return pd.DataFrame(rows)


def scipy_anova(data, day, excluded):
    """Independent calculation: filter the rows by hand and call scipy.stats.f_oneway."""
    from scipy import stats
    keep = data[(data["Day"] == day) & ~data.apply(lambda r: (r["Unit ID"], r["Day"]) in excluded, axis=1)]
    samples = [keep[keep["Group"] == g]["Hemolysis %"] for g in sorted(keep["Group"].unique())]
    return stats.f_oneway(*samples)


@pytest.mark.parametrize("excluded", [
    [("B5", 7)],                             # the outlier on its worst day
    [("B5", 0), ("B5", 3), ("B5", 7)],       # the same unit on every day
    [("A1", 0), ("C3", 3), ("B2", 7)],       # one point on each day, different groups
])
def test_part5_recalculated_anova_matches_scipy(tmp_path, excluded):
    data = uneven_data()
    path = tmp_path / "uneven.csv"
    data.to_csv(path, index=False)

    anova = analyze_csv(path, excluded_points=excluded)["anova_table"].set_index("Day")

    for day in (0, 3, 7):
        expected = scipy_anova(data, day, set(excluded))
        assert anova.loc[day, "F"] == pytest.approx(expected.statistic, rel=1e-9)
        assert anova.loc[day, "p"] == pytest.approx(expected.pvalue, rel=1e-9)
        n_left = 15 - sum(1 for _, d in excluded if d == day)
        assert anova.loc[day, "df within"] == n_left - 3


def test_part5_only_the_day_with_the_excluded_point_changes(tmp_path):
    data = uneven_data()
    path = tmp_path / "uneven.csv"
    data.to_csv(path, index=False)

    before = analyze_csv(path)["anova_table"].set_index("Day")
    after = analyze_csv(path, excluded_points=[("B5", 7)])["anova_table"].set_index("Day")

    assert after.loc[7, "p"] != pytest.approx(before.loc[7, "p"])
    for day in (0, 3):
        assert after.loc[day, "F"] == pytest.approx(before.loc[day, "F"])
        assert after.loc[day, "p"] == pytest.approx(before.loc[day, "p"])


def test_part5_group_table_and_plot_means_use_the_remaining_points(tmp_path):
    data = uneven_data()
    path = tmp_path / "uneven.csv"
    data.to_csv(path, index=False)

    result = analyze_csv(path, excluded_points=[("B5", 7)])

    remaining_b_day7 = [0.61, 0.66, 0.59, 0.71]
    expected_mean = sum(remaining_b_day7) / 4
    row = result["group_table"].set_index(["Day", "Group"]).loc[(7, "B")]
    assert row["N"] == 4
    assert row["Mean"] == pytest.approx(expected_mean)
    plot_mean = next(m for m in result["plot_data"]["means"] if m["group"] == "B")
    assert plot_mean["mean"][plot_mean["x"].index(7.0)] == pytest.approx(expected_mean)


def test_part5_including_the_point_again_gives_the_original_result(tmp_path):
    data = uneven_data()
    path = tmp_path / "uneven.csv"
    data.to_csv(path, index=False)

    original = analyze_csv(path)["anova_table"]
    restored = analyze_csv(path, excluded_points=[])["anova_table"]

    pd.testing.assert_frame_equal(original, restored)
