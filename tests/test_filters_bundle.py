"""Bundled SVO curves on disk. These do not need PostgreSQL."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml

FILTERS_DIR = Path(__file__).resolve().parents[1] / "data" / "filters"

EUCLID = ("euclid.vis", "euclid.y", "euclid.j", "euclid.h")
ROMAN = (
    "roman.f062",
    "roman.f087",
    "roman.f106",
    "roman.f129",
    "roman.f146",
    "roman.f158",
    "roman.f184",
    "roman.f213",
)


def _load(name: str) -> tuple[np.ndarray, np.ndarray]:
    table = np.loadtxt(FILTERS_DIR / f"{name}.csv", delimiter=",", skiprows=1)
    return table[:, 0], table[:, 1]


def test_euclid_and_roman_metadata_matches_the_curves():
    meta = yaml.safe_load((FILTERS_DIR / "filters.yaml").read_text())
    assert isinstance(meta, dict)
    for name in EUCLID:
        info = meta[name]
        assert info["group"] == "Euclid"
        assert info["detector_type"] == "photon"
        assert str(info["svo_id"]).startswith("Euclid/")
    for name in ROMAN:
        info = meta[name]
        assert info["group"] == "Roman"
        assert info["facility"] == "Roman/WFI"
        assert info["detector_type"] == "photon"
        assert str(info["svo_id"]).startswith("Roman/WFI.F")
    for name in (*EUCLID, *ROMAN):
        wl, tr = _load(name)
        assert wl.size == meta[name]["n_points"]
        assert wl.size >= 4
        assert np.all(np.diff(wl) > 0)
        assert tr.min() >= 0.0
        assert tr.max() == pytest.approx(1.0, abs=1e-6)
        assert float(wl[0]) > 1000.0
        assert float(wl[-1]) < 100_000.0
