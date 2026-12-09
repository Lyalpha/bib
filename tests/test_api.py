"""API contract tests against a demo-seeded database (skipped when no DB)."""

from __future__ import annotations

import io
import math

import numpy as np
import pytest

pytestmark = pytest.mark.usefixtures("seeded_db")


@pytest.fixture(scope="module")
def meta(api_client):
    response = api_client.get("/api/v1/meta")
    assert response.status_code == 200
    return response.json()


@pytest.fixture(scope="module")
def demo_population(meta):
    """A v2.2-style binary z020 population from the demo seed."""
    pops = [
        p
        for p in meta["populations"]
        if p["z_label"] == "z020" and p["pop_type"] == "bin" and p["alpha_label"] is None
    ]
    assert pops, "demo seed should provide a z020 binary population"
    return pops[0]


def test_health(api_client):
    assert api_client.get("/api/v1/health").json()["status"] == "ok"


def test_meta_shape(meta):
    assert meta["releases"], "at least one release"
    assert len(meta["log_ages"]) == 51
    assert {law["key"] for law in meta["dust_laws"]} == {"ccm89", "f99", "calzetti00", "smc"}
    assert meta["has_synthetic"] is True
    assert meta["imfs"]
    assert all("form_label" in imf and "dndm" in imf for imf in meta["imfs"])
    sample = meta["populations"][0]
    assert sample["imf_info"]["code"] == sample["imf"]
    assert "form_label" in sample["imf_info"]


def test_population_list_filters(api_client, demo_population):
    response = api_client.get("/api/v1/populations", params={"z_label": "z020", "pop_type": "bin"})
    assert response.status_code == 200
    rows = response.json()
    assert all(r["z_label"] == "z020" and r["pop_type"] == "bin" for r in rows)
    assert any(r["id"] == demo_population["id"] for r in rows)


def test_population_detail_provenance(api_client, demo_population):
    detail = api_client.get(f"/api/v1/populations/{demo_population['id']}").json()
    assert len(detail["ages"]) == 51
    assert detail["is_synthetic"] is True
    assert "source_file" in detail


def test_population_404(api_client):
    assert api_client.get("/api/v1/populations/999999").status_code == 404


def test_sed_display_and_native(api_client, demo_population):
    pid = demo_population["id"]
    display = api_client.get(
        f"/api/v1/populations/{pid}/sed", params={"age_index": 20, "resolution": "display"}
    ).json()
    native = api_client.get(f"/api/v1/populations/{pid}/sed", params={"log_age": 8.0}).json()
    assert native["resolution"] == "native"
    assert len(display["wavelength"]) == len(display["flux"])
    assert len(native["wavelength"]) == len(native["flux"])
    assert len(native["wavelength"]) >= len(display["wavelength"])
    assert native["log_age"] == pytest.approx(8.0)
    assert native["age_index"] == 20


def test_sed_log_age_preferred(api_client, demo_population):
    pid = demo_population["id"]
    by_log = api_client.get(f"/api/v1/populations/{pid}/sed", params={"log_age": 9.0}).json()
    by_index = api_client.get(f"/api/v1/populations/{pid}/sed", params={"age_index": 30}).json()
    assert by_log["age_index"] == 30
    assert by_log["log_age"] == pytest.approx(by_index["log_age"])
    missing = api_client.get(f"/api/v1/populations/{pid}/sed")
    assert missing.status_code == 422
    clash = api_client.get(
        f"/api/v1/populations/{pid}/sed", params={"log_age": 9.0, "age_index": 0}
    )
    assert clash.status_code == 422


def test_sed_mass_scaling(api_client, demo_population):
    pid = demo_population["id"]
    base = api_client.get(f"/api/v1/populations/{pid}/sed", params={"age_index": 0}).json()
    double = api_client.get(
        f"/api/v1/populations/{pid}/sed", params={"age_index": 0, "mass": 2e6}
    ).json()
    ratio = np.asarray(double["flux"]) / np.maximum(np.asarray(base["flux"]), 1e-300)
    positive = np.asarray(base["flux"]) > 0
    np.testing.assert_allclose(ratio[positive], 2.0, rtol=1e-3)


def test_sed_dust_dims_the_uv(api_client, demo_population):
    pid = demo_population["id"]
    params = {"age_index": 0}
    clean = api_client.get(f"/api/v1/populations/{pid}/sed", params=params).json()
    dusty = api_client.get(
        f"/api/v1/populations/{pid}/sed",
        params={**params, "dust_law": "ccm89", "ebv": 0.3},
    ).json()
    wl = np.asarray(clean["wavelength"])
    sel = (wl > 1500) & (wl < 3000)
    f_clean = np.asarray(clean["flux"])[sel]
    f_dusty = np.asarray(dusty["flux"])[sel]
    assert np.all(f_dusty <= f_clean + 1e-12)
    assert dusty["dust"]["a_v"] == pytest.approx(3.1 * 0.3, rel=1e-6)


def test_sed_unknown_dust_law(api_client, demo_population):
    response = api_client.get(
        f"/api/v1/populations/{demo_population['id']}/sed",
        params={"age_index": 0, "dust_law": "bogus", "ebv": 0.1},
    )
    assert response.status_code == 422


def test_sed_csv_download(api_client, demo_population):
    response = api_client.get(
        f"/api/v1/populations/{demo_population['id']}/sed",
        params={"age_index": 10, "format": "csv", "resolution": "native"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    lines = response.text.strip().splitlines()
    comments = [ln for ln in lines if ln.startswith("#")]
    assert any(ln.startswith("# igm: none") for ln in comments)
    assert any("pipeline: mass -> dust (rest frame) -> redshift -> igm" in ln for ln in comments)
    header = next(ln for ln in lines if not ln.startswith("#"))
    assert header == "wavelength_angstrom,flux_lsun_per_angstrom"
    assert len(lines) > 1000


def test_sed_frames_for_playback(api_client, demo_population):
    frames = api_client.get(f"/api/v1/populations/{demo_population['id']}/sed_frames").json()
    assert len(frames["frames"]) == 51
    n_wl = len(frames["wavelength"])
    assert all(len(f["flux"]) == n_wl for f in frames["frames"])


def test_timeseries_and_validation(api_client, demo_population):
    pid = demo_population["id"]
    colours = api_client.get(
        f"/api/v1/populations/{pid}/timeseries", params={"table": "colours"}
    ).json()
    assert len(colours["log_age"]) == 51
    assert "sdss_g" in colours["columns"]
    counts = api_client.get(
        f"/api/v1/populations/{pid}/timeseries", params={"table": "star_counts"}
    ).json()
    assert len(counts["log_age"]) == 51
    assert "n_o_hi" in counts["columns"]
    assert (
        api_client.get(f"/api/v1/populations/{pid}/timeseries", params={"table": "nope"})
    ).status_code == 422


def test_colours_cross_validate_photometry(api_client, demo_population):
    """The seeded colours table must agree with a direct boxcar AB computation
    on the native SED served by the API (same convention as the generator)."""
    from bib.ingest.synthetic import _BOXCAR_BANDS, _boxcar_ab_mag

    pid = demo_population["id"]
    colours = api_client.get(
        f"/api/v1/populations/{pid}/timeseries", params={"table": "colours"}
    ).json()
    for age_index in (0, 20, 45):
        sed = api_client.get(
            f"/api/v1/populations/{pid}/sed",
            params={"age_index": age_index, "resolution": "native"},
        ).json()
        wl = np.asarray(sed["wavelength"])
        flux = np.asarray(sed["flux"])
        centre, half = _BOXCAR_BANDS["sdss_g"]
        expected = _boxcar_ab_mag(wl, flux, centre, half)
        stored = colours["columns"]["sdss_g"][age_index]
        assert stored == pytest.approx(expected, abs=0.02)


def test_filters_bundled(api_client):
    filters = api_client.get("/api/v1/filters").json()
    names = {f["name"] for f in filters}
    assert {
        "sdss.g",
        "sdss.r",
        "2mass.j",
        "euclid.vis",
        "euclid.h",
        "roman.f062",
        "roman.f213",
    } <= names
    groups = [f["group"] for f in filters]
    first_jwst = groups.index("JWST")
    first_galex = groups.index("GALEX")
    assert (
        first_jwst
        < groups.index("Roman")
        < groups.index("Euclid")
        < groups.index("HST")
        < groups.index("LSST")
        < first_galex
    )
    roman = [f["name"] for f in filters if f["group"] == "Roman"]
    assert roman.index("roman.f062") < roman.index("roman.f213")
    curve = api_client.get("/api/v1/filters/sdss.g/curve").json()
    assert len(curve["wavelength"]) == len(curve["transmission"])
    assert max(curve["transmission"]) == pytest.approx(1.0, abs=1e-3)
    galex = api_client.get("/api/v1/filters/galex.fuv/curve").json()
    assert max(galex["transmission"]) == pytest.approx(1.0, abs=1e-3)
    assert api_client.get("/api/v1/filters/nosuch/curve").status_code == 404


def test_euclid_and_roman_photometry(api_client, demo_population):
    """New imaging sets sit on the SED and return finite absolute AB magnitudes."""
    names = ["euclid.vis", "euclid.y", "euclid.j", "euclid.h", "roman.f062", "roman.f213"]
    body = api_client.get(
        "/api/v1/photometry",
        params={
            "population_id": demo_population["id"],
            "log_age": 9.0,
            "filters": ",".join(names),
        },
    ).json()
    rows = {row["filter"]: row for row in body["photometry"]}
    assert set(rows) == set(names)
    ordered = list(rows)
    assert ordered.index("roman.f062") < ordered.index("roman.f213") < ordered.index("euclid.vis")
    assert ordered.index("euclid.vis") < ordered.index("euclid.h")
    for name, row in rows.items():
        assert row["group"] == ("Euclid" if name.startswith("euclid.") else "Roman")
        assert row["ab_mag"] is not None
        assert row["coverage"] == pytest.approx(1.0, abs=1e-6)
        assert 4000.0 < row["lambda_eff"] < 25000.0


def test_sed_redshift_observer_frame(api_client, demo_population):
    pid = demo_population["id"]
    rest = api_client.get(f"/api/v1/populations/{pid}/sed", params={"age_index": 20}).json()
    obs = api_client.get(
        f"/api/v1/populations/{pid}/sed", params={"age_index": 20, "redshift": 2.0}
    ).json()
    assert obs["redshift"] == 2.0
    assert "erg/s/cm2" in obs["flux_unit"]
    assert obs["luminosity_distance_mpc"] > 10000  # D_L(2) ≈ 15.5 Gpc
    assert obs["wavelength"][0] == pytest.approx(rest["wavelength"][0] * 3.0, rel=1e-4)
    assert obs["wavelength"][-1] == pytest.approx(rest["wavelength"][-1] * 3.0, rel=1e-4)


def test_photometry_redshift_distance_modulus(api_client, demo_population):
    """At tiny z the apparent mag is M + μ − 2.5log10(1+z) ± a tiny K-term."""
    pid = demo_population["id"]
    params = {"population_id": pid, "age_index": 20, "filters": "sdss.i"}
    absolute = api_client.get("/api/v1/photometry", params=params).json()
    assert absolute["frame"] == "absolute (10 pc)"

    z = 0.001
    apparent = api_client.get("/api/v1/photometry", params={**params, "redshift": z}).json()
    assert apparent["frame"] == "apparent"
    d_l_pc = apparent["luminosity_distance_mpc"] * 1e6
    mu = 5.0 * math.log10(d_l_pc / 10.0)
    shift = apparent["photometry"][0]["ab_mag"] - absolute["photometry"][0]["ab_mag"]
    assert shift == pytest.approx(mu - 2.5 * math.log10(1 + z), abs=0.05)


def test_photometry_plot_level_hugs_sed(api_client, demo_population):
    """The marker level should sit on the plotted curve (smooth SED region)."""
    pid = demo_population["id"]
    z = 1.5
    phot = api_client.get(
        "/api/v1/photometry",
        params={"population_id": pid, "age_index": 20, "filters": "sdss.i", "redshift": z},
    ).json()["photometry"][0]
    sed = api_client.get(
        f"/api/v1/populations/{pid}/sed",
        params={"age_index": 20, "resolution": "native"},
    ).json()
    wl_obs = [w * (1 + z) for w in sed["wavelength"]]
    plot_flux = [f / (1 + z) for f in sed["flux"]]
    # curve value nearest the filter's effective wavelength
    idx = min(range(len(wl_obs)), key=lambda i: abs(wl_obs[i] - phot["lambda_eff"]))
    assert phot["plot_level"] == pytest.approx(plot_flux[idx], rel=0.2)


def test_photometry_bundled_and_mass_shift(api_client, demo_population):
    pid = demo_population["id"]
    base = api_client.get(
        "/api/v1/photometry",
        params={"population_id": pid, "age_index": 20, "filters": "sdss.g,sdss.r"},
    ).json()
    mags = {r["filter"]: r["ab_mag"] for r in base["photometry"]}
    assert set(mags) == {"sdss.g", "sdss.r"}
    assert all(math.isfinite(v) for v in mags.values())

    heavier = api_client.get(
        "/api/v1/photometry",
        params={"population_id": pid, "age_index": 20, "filters": "sdss.g", "mass": 2e6},
    ).json()
    shift = heavier["photometry"][0]["ab_mag"] - mags["sdss.g"]
    # ab_mag is rounded to 4 decimals in the payload
    assert shift == pytest.approx(-2.5 * math.log10(2.0), abs=2e-4)


def test_photometry_accepts_log_age(api_client, demo_population):
    pid = demo_population["id"]
    by_log = api_client.get(
        "/api/v1/photometry",
        params={"population_id": pid, "log_age": 8.0, "filters": "sdss.g"},
    ).json()
    by_index = api_client.get(
        "/api/v1/photometry",
        params={"population_id": pid, "age_index": 20, "filters": "sdss.g"},
    ).json()
    assert by_log["log_age"] == pytest.approx(8.0)
    assert by_log["photometry"][0]["ab_mag"] == by_index["photometry"][0]["ab_mag"]


def test_photometry_unknown_filter(api_client, demo_population):
    response = api_client.get(
        "/api/v1/photometry",
        params={"population_id": demo_population["id"], "age_index": 0, "filters": "nope"},
    )
    assert response.status_code == 404


def test_custom_filter_upload_matches_local_computation(api_client, demo_population):
    from bib.science.photometry import FilterCurve, ab_magnitude

    pid = demo_population["id"]
    wl = np.linspace(4000.0, 6000.0, 60)
    tr = np.exp(-0.5 * ((wl - 5000.0) / 400.0) ** 2)
    body = "\n".join(f"{w:.2f} {t:.6f}" for w, t in zip(wl, tr, strict=True))

    response = api_client.post(
        "/api/v1/photometry/custom",
        data={"population_id": str(pid), "age_index": "20"},
        files={"file": ("myfilter.txt", io.BytesIO(body.encode()), "text/plain")},
    )
    assert response.status_code == 200
    uploaded_mag = response.json()["result"]["ab_mag"]

    sed = api_client.get(
        f"/api/v1/populations/{pid}/sed",
        params={"age_index": 20, "resolution": "native"},
    ).json()
    curve = FilterCurve(name="local", display_name="local", wavelength=wl, transmission=tr)
    local = ab_magnitude(np.asarray(sed["wavelength"]), np.asarray(sed["flux"]), curve)
    assert uploaded_mag == pytest.approx(local.ab_mag, abs=0.01)


def test_custom_filter_upload_rejects_garbage(api_client, demo_population):
    response = api_client.post(
        "/api/v1/photometry/custom",
        data={"population_id": str(demo_population["id"]), "age_index": "0"},
        files={"file": ("bad.txt", io.BytesIO(b"not a filter"), "text/plain")},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# attenuation pipeline: dust validity window, IGM, per-filter status flags
# ---------------------------------------------------------------------------


def test_meta_lists_igm_models_and_dust_windows(meta):
    assert {m["key"] for m in meta["igm_models"]} == {"inoue14", "madau95"}
    assert meta["igm_default"] == "inoue14"
    ccm = next(law for law in meta["dust_laws"] if law["key"] == "ccm89")
    assert ccm["rv_range"] == [2.0, 6.0]
    assert ccm["extrapolated"] is False
    assert ccm["valid_range_a"][0] == pytest.approx(1000.0)


def test_sed_dust_is_not_extrapolated_outside_window(api_client, demo_population):
    pid = demo_population["id"]
    clean = api_client.get(f"/api/v1/populations/{pid}/sed", params={"age_index": 5}).json()
    dusty = api_client.get(
        f"/api/v1/populations/{pid}/sed",
        params={"age_index": 5, "dust_law": "calzetti00", "ebv": 0.3},
    ).json()
    wl = np.asarray(clean["wavelength"])
    lo, hi = dusty["dust"]["applied_range_a"]
    outside = (wl < lo * 0.95) | (wl > hi * 1.05)
    inside = (wl > lo * 1.05) & (wl < hi * 0.95)
    f_clean, f_dusty = np.asarray(clean["flux"]), np.asarray(dusty["flux"])
    np.testing.assert_array_equal(f_dusty[outside], f_clean[outside])
    positive = inside & (f_clean > 0)
    assert np.all(f_dusty[positive] < f_clean[positive])
    assert dusty["dust"]["extrapolated"] is False
    assert dusty["dust"]["frame"] == "rest"
    assert dusty["pipeline"][0] == "mass"


def test_rv_outside_supported_range_is_422(api_client, demo_population):
    pid = demo_population["id"]
    for rv in (1.5, 6.5):
        response = api_client.get(
            f"/api/v1/populations/{pid}/sed",
            params={"age_index": 5, "dust_law": "ccm89", "ebv": 0.1, "rv": rv},
        )
        assert response.status_code == 422, rv
        response = api_client.get(
            "/api/v1/photometry",
            params={"population_id": pid, "age_index": 5, "dust_law": "f99", "ebv": 0.1, "rv": rv},
        )
        assert response.status_code == 422, rv


def test_photometry_dust_status_follows_validity_window(api_client, demo_population):
    pid = demo_population["id"]
    rows = api_client.get(
        "/api/v1/photometry",
        params={
            "population_id": pid,
            "age_index": 5,
            "filters": "sdss.g,jwst.f356w,jwst.f444w",
            "dust_law": "ccm89",
            "ebv": 0.2,
        },
    ).json()["photometry"]
    status = {r["filter"]: r for r in rows}
    assert status["sdss.g"]["dust_status"] == "applied"
    assert status["sdss.g"]["attenuation_label"] == "dust-extinguished"
    assert status["jwst.f356w"]["dust_status"] == "partial"  # straddles 3.33 µm edge
    assert status["jwst.f444w"]["dust_status"] == "not_applied"
    assert status["jwst.f444w"]["attenuation_label"] == "unattenuated"
    assert all(r["igm_status"] == "none" for r in rows)  # z = 0

    clean = api_client.get(
        "/api/v1/photometry",
        params={"population_id": pid, "age_index": 5, "filters": "jwst.f444w"},
    ).json()["photometry"][0]
    assert clean["dust_status"] == "none"
    assert clean["ab_mag"] == status["jwst.f444w"]["ab_mag"]  # untouched, not extrapolated


def test_photometry_igm_status_and_attenuation(api_client, demo_population):
    pid = demo_population["id"]
    base = {
        "population_id": pid,
        "age_index": 5,
        "filters": "jwst.f070w,jwst.f444w",
        "redshift": 10.0,
    }
    without = api_client.get("/api/v1/photometry", params=base).json()
    assert without["igm"] is None
    rows = {r["filter"]: r for r in without["photometry"]}
    assert rows["jwst.f070w"]["igm_status"] == "not_applied"  # blueward of Lyα(1+z) = 13372 Å
    assert rows["jwst.f070w"]["attenuation_label"] == "unattenuated"
    assert rows["jwst.f444w"]["igm_status"] == "none"  # redward of Lyα(1+z)

    with_igm = api_client.get("/api/v1/photometry", params={**base, "igm": "inoue14"}).json()
    assert with_igm["igm"]["model"] == "inoue14"
    assert with_igm["igm"]["lyman_alpha_obs_a"] == pytest.approx(1215.67 * 11.0)
    rows_igm = {r["filter"]: r for r in with_igm["photometry"]}
    assert rows_igm["jwst.f070w"]["igm_status"] == "applied"
    assert rows_igm["jwst.f070w"]["attenuation_label"] == "IGM-attenuated"
    # F070W at z=10 is entirely below Lyα(1+z): essentially no flux gets through
    assert rows_igm["jwst.f070w"]["ab_mag"] is None or (
        rows_igm["jwst.f070w"]["ab_mag"] > rows["jwst.f070w"]["ab_mag"] + 1.0
    )
    assert rows_igm["jwst.f444w"]["ab_mag"] == rows["jwst.f444w"]["ab_mag"]

    # F070W at z=10 is rest-frame 545–727 Å: below every dust law's window, so
    # dust is (correctly) not applied there even though it was requested.
    dusty = api_client.get(
        "/api/v1/photometry",
        params={**base, "igm": "madau95", "dust_law": "smc", "ebv": 0.1},
    ).json()["photometry"]
    f070 = next(r for r in dusty if r["filter"] == "jwst.f070w")
    assert f070["dust_status"] == "not_applied"
    assert f070["igm_status"] == "applied"
    assert f070["attenuation_label"] == "IGM-attenuated"

    # sdss.g at z=2.5 straddles Lyα(1+z) = 4255 Å and sits inside the CCM89 window
    both = api_client.get(
        "/api/v1/photometry",
        params={
            "population_id": pid,
            "age_index": 5,
            "filters": "sdss.g",
            "redshift": 2.5,
            "igm": "inoue14",
            "dust_law": "ccm89",
            "ebv": 0.1,
        },
    ).json()["photometry"][0]
    assert both["dust_status"] == "applied"
    assert both["igm_status"] == "applied"
    assert both["attenuation_label"] == "dust-extinguished, IGM-attenuated"


def test_sed_igm_only_touches_blueward_of_lyman_alpha(api_client, demo_population):
    pid = demo_population["id"]
    params = {"age_index": 5, "redshift": 3.0}
    plain = api_client.get(f"/api/v1/populations/{pid}/sed", params=params).json()
    igm = api_client.get(
        f"/api/v1/populations/{pid}/sed", params={**params, "igm": "inoue14"}
    ).json()
    wl = np.asarray(plain["wavelength"])
    lya = igm["igm"]["lyman_alpha_obs_a"]
    f_plain, f_igm = np.asarray(plain["flux"]), np.asarray(igm["flux"])
    red = wl > lya * 1.001
    np.testing.assert_array_equal(f_igm[red], f_plain[red])
    # (τ_eff → 0 again at very short wavelengths, so test the forest + LyC region)
    blue = (wl > lya * 0.5) & (wl < lya * 0.98) & (f_plain > 0)
    assert blue.any()
    assert np.all(f_igm[blue] < f_plain[blue])
    assert igm["pipeline"][-1].startswith("igm")
    # IGM is ignored at z = 0 (payload says so)
    rest = api_client.get(
        f"/api/v1/populations/{pid}/sed", params={"age_index": 5, "igm": "inoue14"}
    ).json()
    assert rest["igm"] is None


def test_igm_transmission_endpoint_matches_display_grid(api_client, demo_population):
    pid = demo_population["id"]
    frames = api_client.get(f"/api/v1/populations/{pid}/sed_frames").json()
    trans = api_client.get(
        "/api/v1/igm_transmission", params={"population_id": pid, "redshift": 4.0}
    ).json()
    assert len(trans["transmission"]) == len(frames["wavelength"])
    assert trans["igm"]["model"] == "inoue14"
    t = np.asarray(trans["transmission"])
    wl_obs = np.asarray(frames["wavelength"]) * 5.0
    assert np.all(t[wl_obs > trans["igm"]["lyman_alpha_obs_a"]] == 1.0)
    lya = trans["igm"]["lyman_alpha_obs_a"]
    assert np.all(t[(wl_obs > 0.5 * lya) & (wl_obs < 0.9 * lya)] < 1.0)
    assert (
        api_client.get(
            "/api/v1/igm_transmission", params={"population_id": pid, "redshift": 0.0}
        ).status_code
        == 422
    )
    assert (
        api_client.get(
            "/api/v1/igm_transmission", params={"population_id": pid, "redshift": 2.0, "model": "x"}
        ).status_code
        == 422
    )
