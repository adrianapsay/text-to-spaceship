"""Total ionizing dose over the mission (conceptual), from the orbit and the mission's length. Sources and checks:
docs/agent/live/OPEN-CHECKS-RESEARCH.md, section 1.

- Trapped electrons and protons: AE8 MAX and AP8 MIN (the conservative pair ECSS-E-ST-10-04C names), through `aep8`
  (IRBEM's AE8/AP8 with the geomagnetic field models ECSS Table 9-1 prescribes), averaged over one day of a circular
  orbit with J2 nodal drift at 60 s steps. aep8 converts positions with a 6378.1 km Earth radius where IRBEM's frame
  uses 6371.2 km; the position is scaled by their ratio, which reproduces SpacePy's direct IRBEM call.
- Solar protons: the ESP model (ECSS-E-ST-10-04C Annex B.6, Tables B-7 and B-8, equations B-10 to B-12) at the chosen
  confidence for the number of solar-active years, times the geomagnetic transmission from the storm-time Stormer
  cutoff (equations B-14 and B-15) along the same orbit.
- Dose: SHIELDOSE-2 v2.10 (IRBEM, through SpacePy), silicon detector, at the centre of an aluminium sphere. Its sphere
  column is half that dose ("1/2 DOSE AT CENTER OF ALUMINUM SPHERES", shieldose2.f), so it is doubled.
Checked against SPENVIS output for a 500 km sun-synchronous orbit (1 year, centre of Al spheres): 4954 / 1773 / 781
rad at 1 / 2 / 3 mm against 5307 / 1830 / 792. ECSS gives the models' own uncertainty as a factor of 2 or more.
"""
from __future__ import annotations

import numpy as np

FORMAT = "t2s-radiation/1"
DEPTHS_MM = np.geomspace(0.1, 20.0, 60)
SHOW_MM = (1.0, 2.0, 3.0, 5.0)
CONFIDENCE = 0.95          # JPL's recommended confidence for a 2-3 year mission (SPENVIS flare help, Table 4)
# ECSS-E-ST-10-04C Table B-7: threshold (MeV), mean 1-year fluence (cm^-2), relative variance; Table B-8: >100 MeV
# fluence scaled to higher thresholds.
B7 = [(1, 8.877e10, 0.940), (3, 3.297e10, 3.038), (5, 1.973e10, 5.250), (7, 1.371e10, 7.575), (10, 9.089e9, 11.239),
      (15, 5.476e9, 17.675), (20, 3.707e9, 24.351), (25, 2.687e9, 31.126), (30, 2.034e9, 37.889),
      (35, 1.589e9, 44.572), (40, 1.273e9, 51.130), (45, 1.038e9, 57.504), (50, 8.602e8, 63.674),
      (55, 7.215e8, 69.642), (60, 6.117e8, 75.368), (70, 4.518e8, 86.122), (80, 3.431e8, 95.852),
      (90, 2.665e8, 104.635), (100, 2.109e8, 112.465)]
B8 = [(125, 0.603), (150, 0.390), (175, 0.267), (200, 0.191), (225, 0.141), (250, 0.107), (275, 0.0823),
      (300, 0.0647)]
PROTON_GEV = 0.938272      # proton rest energy (CODATA)


def _orbit(alt_km: float, inc_deg: float, days: float = 1.0, dt: float = 60.0):
    """Earth-fixed positions (km) of a circular orbit with J2 nodal drift, and their times (s)."""
    MU, RE, WE, J2 = 398600.4418, 6378.137, 7.2921159e-5, 1.08262668e-3
    a = RE + alt_km
    n = np.sqrt(MU / a ** 3)
    inc = np.radians(inc_deg)
    rd = -1.5 * n * J2 * (RE / a) ** 2 * np.cos(inc)
    t = np.arange(0, days * 86400, dt)
    u_, om = n * t, rd * t
    x = a * (np.cos(om) * np.cos(u_) - np.sin(om) * np.sin(u_) * np.cos(inc))
    y = a * (np.sin(om) * np.cos(u_) + np.cos(om) * np.sin(u_) * np.cos(inc))
    z = a * np.sin(u_) * np.sin(inc)
    th = WE * t
    return np.cos(th) * x + np.sin(th) * y, -np.sin(th) * x + np.cos(th) * y, z, t


def _field(alt_km: float, inc_deg: float):
    """(locations, times, L) along one day of orbit, for aep8."""
    import aep8
    from astropy import units as u
    from astropy.coordinates import EarthLocation
    from astropy.time import Time
    xe, ye, z, t = _orbit(alt_km, inc_deg)
    s = 6378.1 / 6371.2                     # aep8's Earth radius to IRBEM's (see the module note)
    loc = EarthLocation.from_geocentric(xe * s, ye * s, z * s, unit=u.km)
    tm = Time("2027-06-01") + t * u.s       # AE8/AP8's fields have fixed epochs: the date does not change the flux
    L, _ = aep8.model("p", "min").geomagnetic_coordinates(loc, tm)
    return loc, tm, np.asarray(L, float)


def _trapped_spectra(loc, tm):
    import aep8
    from astropy import units as u
    Ep, Ee = np.geomspace(0.1, 300, 60), np.geomspace(0.05, 7, 45)
    out = {}
    for part, sol, E in (("p", "min", Ep), ("e", "max", Ee)):
        m = aep8.model(part, sol)
        L, B = m.geomagnetic_coordinates(loc, tm)
        J = m.integral_flux_for_geomagnetic_coordinates(L[:, None], B[:, None], E[None, :] * u.MeV).value
        out[part] = (E, np.nan_to_num(J).mean(0))           # orbit-mean integral flux, cm^-2 s^-1
    return out


def esp(years_active: float, confidence: float) -> tuple[np.ndarray, np.ndarray]:
    """ESP mission fluence (cm^-2) above each threshold, not exceeded with probability `confidence` (ECSS B-10..B-12)."""
    from scipy.stats import norm
    E, F = [], []
    for e, mean, rv in B7:
        s2 = np.log(1 + rv / years_active)
        mu = np.log(mean * years_active) - s2 / 2
        E.append(e)
        F.append(np.exp(mu + np.sqrt(s2) * norm.ppf(confidence)))
    f100 = F[-1]
    for e, k in B8:
        E.append(e)
        F.append(k * f100)
    return np.asarray(E, float), np.asarray(F)


def _transmission(L: np.ndarray, E_MeV: np.ndarray) -> np.ndarray:
    """Fraction of the orbit where a proton of each energy gets past the storm-time Stormer cutoff (ECSS B-14, B-15)."""
    Lc = np.where(np.isfinite(L) & (L > 0), L, 1e3)        # open field lines: no geomagnetic shielding
    pq = 16.0 / Lc ** 2
    ps = pq * (1 - 0.54 * np.exp(-pq / 2.9))
    P = np.sqrt((E_MeV / 1e3 + PROTON_GEV) ** 2 - PROTON_GEV ** 2)
    return np.array([(p > ps).mean() for p in P])


def _shieldose(p_tr=None, e=None, p_un=None, seconds: float = 1.0) -> dict[str, np.ndarray]:
    """Full centre-of-sphere dose (rad(Si)) on DEPTHS_MM for differential spectra (E, j) of each kind."""
    import spacepy.irbempy as ib
    # trapped and solar protons share one energy grid in SHIELDOSE-2: an empty one takes the other's grid
    tiny_p = (p_tr or p_un or (np.geomspace(0.1, 300, 30), None))[0]
    tiny_e = np.geomspace(0.05, 7, 30)
    d = ib.Shieldose2()
    d.set_shielding(depths=DEPTHS_MM, units="mm")
    for kind, spec, grid in (("p_tr", p_tr, tiny_p), ("e", e, tiny_e), ("p_un", p_un, tiny_p)):
        E, j = spec if spec is not None else (grid, np.full(grid.shape, 1e-30))
        d.set_flux(np.maximum(j, 1e-30), E, kind, tau=seconds)
    d.get_dose(detector=3, nucmeth=2)
    r = d.results
    return {"total": 2 * r["dose_total"][:, 2], "electron": 2 * (r["dose_electron"][:, 2] + r["dose_bremsstrahlung"][:, 2]),
            "proton_trapped": 2 * r["dose_proton_trapped"][:, 2], "proton_solar": 2 * r["dose_proton_untrapped"][:, 2]}


def dose(alt_km: float, inc_deg: float, years: float, solar_years: float | None = None,
         confidence: float = CONFIDENCE) -> dict:
    """The mission's dose-depth curve: trapped electrons and protons over `years`, solar protons over `solar_years`
    active years (all of them when None) at `confidence`."""
    loc, tm, L = _field(alt_km, inc_deg)
    sp = _trapped_spectra(loc, tm)
    sec = years * 365.25 * 86400
    diff = lambda E, J: (E, np.clip(-np.gradient(J, E), 0, None))      # noqa: E731 - integral to differential
    trapped = _shieldose(p_tr=diff(*sp["p"]), e=diff(*sp["e"]), seconds=sec)
    sy = years if solar_years is None else solar_years
    if sy > 0:
        Eg = np.geomspace(1.0, 300.0, 120)
        E, F = esp(sy, confidence)
        Fi = np.exp(np.interp(np.log(Eg), np.log(E), np.log(F)))
        jf = np.clip(-np.gradient(Fi, Eg), 0, None) * _transmission(L, Eg)
        solar = _shieldose(p_un=(Eg, jf), seconds=1.0)["proton_solar"]
    else:
        solar = np.zeros_like(DEPTHS_MM)
    at = lambda arr, mm: float(np.interp(mm, DEPTHS_MM, arr))           # noqa: E731
    rows = [{"mm": mm, "electrons_rad": round(at(trapped["electron"], mm), 1),
             "trapped_protons_rad": round(at(trapped["proton_trapped"], mm), 1),
             "solar_protons_rad": round(at(solar, mm), 1),
             "total_rad": round(at(trapped["total"], mm) + at(solar, mm), 1)} for mm in SHOW_MM]
    return {"format": FORMAT, "alt_km": alt_km, "inc_deg": round(inc_deg, 3), "years": years, "solar_years": sy,
            "confidence": confidence, "frac_time_L_over_5": round(float((L > 5).mean()), 3),
            "depths_mm": [round(float(x), 3) for x in DEPTHS_MM],
            "total_rad": [round(float(a + b), 1) for a, b in zip(trapped["total"], solar)], "rows": rows}


# Makers' stated total-dose ratings (krad), with where each is stated (OPEN-CHECKS-RESEARCH.md, 1.6). None of the AAC
# or Simera values says "(Si)" or how it was obtained: "maker's stated value, test basis not given".
RATINGS = {
    "simera-sense-multiscape100": (15.0, "https://simera-sense.com/products/multiscape100/ (\"Fully functional to "
                                         "15 kRad\")"),
    "aac-clyde-space-starbuck-nano": (10.0, "https://www.aac-clyde.space/wp-content/uploads/2021/11/"
                                            "AAC_DataSheet_Starbuck-Nano.pdf (\"Radiation Tolerance 10 KRad\")"),
    "aac-clyde-space-kryten-m3": (20.0, "https://www.aac-clyde.space/wp-content/uploads/2021/10/"
                                        "AAC_DataSheet_Kryten.pdf (\"Radiation (TiD) 20 kRAD\")"),
    "satlab-srx-8": (10.0, "https://www.satlab.com/resources/SL-PRO-DS-SRX-8-1.0.pdf (Table 8, \"TID 10 kRad(Si) "
                           "board level\")"),
}
MARGIN = 2.0                # NASA PD-ED-1260's radiation design margin
WALL_MM = 2.0               # the frame model's walls (V3's optimiser frame: 2 mm walls)
