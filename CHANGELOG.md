# Changelog

All notable changes to bib are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.1.0] — 2026-12-09

Euclid and Roman photometry, plus the notes accumulated since 1.0.2.

### Added

- SSP Explorer and the photometry API include the Euclid imaging set
  (VIS, NISP Y, J and H) and the Roman WFI imaging set (F062, F087, F106,
  F129, F146, F158, F184, F213). Curves come from the SVO Filter Profile
  Service and are peak-normalised like the other bundled filters. Roman
  profiles are the SVO effective-area curves.
- Zenodo concept DOI (`10.5281/zenodo.24503103`) on the README and in
  `CITATION.cff`. v1.0.2 is `10.5281/zenodo.24503104`. The version DOI in
  `CITATION.cff` stays on that 1.0.2 record until 1.1.0 is archived.
- Home-page chip linking to GitHub issues for bug reports and feature
  requests. The concept DOI is cited in the licence paragraph, not the
  header.

### Changed

- Public docs no longer name internal VM hosts. `branding.yaml` points at
  the GitHub source. Tagged GitHub releases are the Zenodo deposit path.
- Unpublished paper sources and local operator runbooks stay out of git
  and off deploy rsync.
- Routine dependency refresh: GitHub Actions pins, and the Python lockfile
  (sentry-sdk stays on 2.x; runtime stays Python 3.13).

## [1.0.2] — 2026-11-11

Custom-filter upload hardening and cookieless country stats.

### Added

- Optional cookieless GoatCounter pixel (`BIB_GOATCOUNTER_URL`) for country-level
  page views, with a `/privacy` honesty notice. First-party day/path hit counts
  are unchanged.

### Changed

- Custom filter uploads: at most 6 per explorer session; dense curves are
  downsampled to ~2000 points; dedicated 40/min rate limit on
  `POST /api/v1/photometry/custom`.

### Fixed

- Custom filter uploads: a header after comment lines is accepted; a file
  that fails to parse is dropped instead of being retried on every
  photometry refresh. Uploads reject non-finite values, duplicate
  wavelengths, absurd Å ranges, and more than 20,000 samples.

## [1.0.1] — 2026-10-30

Explorer, tutorial and copy follow-up to the 1.0.0 public launch.

### Changed

- SSP explorer hover shows a legend-style line segment (plus “no IGM” on
  the unattenuated ghost) instead of repeating the population legend;
  wavelength is shown in Å, not scientific notation. Hovering a photometry
  marker (or its passband) brings that transmission curve to the front,
  fully filled, and fades the others.
- SSP explorer SED plot starts at rest-frame 50 Å. Shorter wavelengths remain
  in downloads and the API; the atmosphere models are not useful there.
- Home, docs and footer present bib as an accessible, configurable browser
  and API interface to released BPASS models. The Warwick BPASS mirror is
  `https://warwick.ac.uk/bpass`.
- Tutorial opening restored; IGM is its own section with diagnostic plots;
  IMF plot pairs M_max by dash and shows a ratio-to-fiducial panel.

### Fixed

- SSP explorer: the IGM band label no longer doubles its parentheses
  ("Inoue et al. (2014)" was wrapped in another pair).
- SSP explorer: a zoomed or panned SED view now follows the spectrum when
  the redshift or formed-mass slider moves, instead of being left behind.
- SSP explorer: Plotly's "home" button restored the ranges of the very first
  draw (z = 0), which was then recorded as a user zoom and could leave the
  SED permanently off-screen. Replaced by "Recentre axes on the current SED".
- SSP explorer: dust/IGM marks belong to each SED (ghost line without IGM,
  live-only fills over the attenuated region). Photometry *Correction
  applied* is pills only (Dust / IGM / None, amber when a requested
  correction could not be fully applied). Crossed photometry markers removed.
- SSP explorer: at most three vertical edge lines on the live SED (dust
  window + Lyα); hover labels restyled for contrast and no extra strip.
- SSP explorer: optional **sync redshifts** for pinned SEDs; passband
  colours paled so they don't clash with SED traces; photometry pill
  *No IGM* renamed *IGM ignored*.
- Tutorial IMF plot: same slope shares a colour, M_max=300 is dashed;
  legend is a single column to the right of the axes so it no longer
  sits on the curves. A lower panel shows each IMF as a ratio to the
  BPASS fiducial (`imf135_300`) on the same mass axis.
- Tutorial rewritten around the current SSP Explorer: IGM is its own
  section (not under dust); diagnostic plots for dust (each law, only
  in its published window, R_V=3.1 where adjustable) and IGM (z=3,
  both models). Footer names Auckland and Warwick BPASS mirrors and
  still prints the package version.

## [1.0.0] — 2026-10-27

First public release, served at <https://bib.warwick.ac.uk>.

### Added
- SSP Explorer: native-resolution BPASS SEDs (v2.2.1 and the v2.3
  α-enhancement extension) with age playback, mass scaling, screen dust,
  redshift and synthetic AB photometry through bundled SVO filter curves or an
  uploaded curve.
- IGM attenuation as an explorer option and `igm` API parameter
  (`inoue14` default in the UI, `madau95` alternative; API default `none`),
  applied in the observer frame after redshifting. `GET
  /api/v1/populations/{id}/igm_transmission` returns the transmission on the
  display grid.
- Per-filter attenuation flags on every photometry payload and export:
  `dust_status` (none / applied / partial / not_applied), `igm_status`
  (none / applied / not_applied) and a human-readable `attenuation_label`
  ("dust-extinguished", "IGM-attenuated", both, or "unattenuated"). Flagged
  passbands are marked in the UI table, marker symbols and filter overlays.
- Fetch-data page and `GET /api/v1/export` for CSV / ECSV / ASCII / JSON
  tables with full provenance headers (pipeline order, effective R_V, dust
  validity window, IGM model).
- Real-data validation suite (`pytest -m realdata`) against a fetched BPASS
  v2.2.1 subset: synphot agreement < 1 mmag, Vega-converted magnitudes vs the
  published `colours` table, N_ion recomputed from the SED vs the `ionizing`
  table. Residuals recorded in `docs/science-notes.md`.
- Operator console, Sentry/GlitchTip hook, in-process rate limiting, privacy
  preserving visit counts, container and bare-metal deployment recipes.
- Release metadata: `CITATION.cff`, `.zenodo.json`, `docs/references.md`,
  `CONTRIBUTING.md`.
- Production deployment on `https://bib.warwick.ac.uk`. Topology recorded in
  `docs/operations.md`.

### Changed
- Dust laws are **no longer extrapolated** outside their fitted wavelength
  window (CCM89 / F99 / Gordon03-SMC: 1000–33333 Å; Calzetti00:
  1200–21978 Å). Outside the window the SED is left unextinguished and the
  affected photometry is flagged; the explorer shades those regions.
- `R_V` outside 2.0–6.0 (CCM89 / F99) is rejected with HTTP 422 on every
  route instead of being silently clamped.
- Export responses are streamed row by row; `/api/v1/export` is rate limited
  like the other expensive routes.
- The operator session cookie stores a SHA-256 digest of the token rather than
  the token itself.
- Ingest persists the count of negative SED flux values clamped to zero as
  `n_negative_clamped` on each population.

### Removed
- The parked Star Explorer (HR diagrams, individual stellar models) and its
  `/star`, `/hr` routes. The code lives on the `star-explorer` branch; the
  database schema and migrations are unchanged.
