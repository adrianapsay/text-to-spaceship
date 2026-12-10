"""The radiation engine against published values: ECSS-E-ST-10-04C's own worked ESP fluences (Table I-3) and SPENVIS
output for a 500 km sun-synchronous orbit (docs/agent/live/OPEN-CHECKS-RESEARCH.md, 1.3)."""
import pytest

pytest.importorskip("aep8")
pytest.importorskip("spacepy")

from t2s_v4.engine import radiation as R  # noqa: E402


def test_esp_fluences_match_the_ecss_worked_table():
    E, F = R.esp(2, 0.95)
    assert F[list(E).index(10)] == pytest.approx(6.78e10, rel=0.01)        # >10 MeV, 2 years, 95 %
    E, F = R.esp(1, 0.5)
    assert F[list(E).index(100)] == pytest.approx(1.98e7, rel=0.01)        # >100 MeV, 1 year, 50 %


def test_trapped_dose_agrees_with_spenvis_for_a_500_km_sun_synchronous_orbit():
    r = R.dose(500.0, 97.4, 1.0, solar_years=0)
    by = {x["mm"]: x["total_rad"] for x in r["rows"]}
    # SPENVIS (AP8 MAX, AE8 MAX, centre of Al spheres): 5307 / 1830 / 792 rad at 1 / 2 / 3 mm; this uses AP8 MIN
    assert by[1.0] == pytest.approx(5307, rel=0.10)
    assert by[2.0] == pytest.approx(1830, rel=0.10)
    assert by[3.0] == pytest.approx(792, rel=0.10)
    assert r["rows"][1]["solar_protons_rad"] == 0


def test_solar_protons_add_dose_and_the_curve_falls_with_thickness():
    r = R.dose(560.0, 97.63, 2.0)
    rows = r["rows"]
    assert all(x["solar_protons_rad"] > 0 for x in rows)
    assert [x["total_rad"] for x in rows] == sorted((x["total_rad"] for x in rows), reverse=True)
    assert 0.2 < r["frac_time_L_over_5"] < 0.4                          # a polar orbit spends a quarter above L = 5
