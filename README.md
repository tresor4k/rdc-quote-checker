# Real Dental Costs — Quote Checker (v0.1.0)

Offline Windows desktop app that reviews a dental treatment plan **line by line**
against published per-state price ranges, Medicaid paid amounts (HHS T-MSIS) and
published state Medicaid fee-for-service schedules.

> **Independent pricing research. Not medical, dental or insurance advice.**
> Medicaid *paid per claim line* is not an allowed amount, not a fee-schedule rate
> and not a patient price.

No account, no telemetry, no tracking, no internet needed. All data ships with the app.

## What it does

| Tab | What you get |
|---|---|
| **Quote** | Add lines (procedure, state, quantity, quoted price). Each line gets a verdict — `below range` / `in range` / `above range` — against the state `[low, avg, high]` band, the `$` and `%` gap vs the state average, and a quote total vs the state-average reference total. |
| **Medicaid** | For one CDT code and one state: Medicaid paid per claim line, median cell, claim lines, provider count, confidence, state quality flag (AZ/FL/MI/OR/VA nominal amounts suspected), published state FFS fee, Fee Index 2026 row, cash benchmark and the full caveat list. |
| **State** | Restorative Cost Index, Medicaid acceptance, and the 12 procedure ranges for one state. |
| **About** | Version, licences, DOI, data edition, and the single network feature: *Check for data update*. |

**Export**: annotated quote as CSV, or a printable plain-text report (open it and press
Ctrl+P). Every export carries the CC BY 4.0 attribution, the DOI and the disclaimer.

## Coverage

51 jurisdictions (50 states + DC) × 12 procedures = 612 reference bands,
61 Medicaid CDT codes, 204 Medicaid Fee Index 2026 rows (4 codes × state FFS schedules).
Data edition **2026.1**.

## Install

1. Download `RDC-Quote-Checker-Setup-0.1.0.exe` from the GitHub release (or the portable zip).
2. Run it. Installation is **per user**, no administrator rights required. Uninstall from
   *Settings → Apps* or the Start-menu shortcut.

### SmartScreen warning — read this

The executable is **not code-signed** (a certificate costs ~$200/year and is not worth it
at this stage). Windows SmartScreen will show *"Windows protected your PC"* on first run.
Click **More info → Run anyway** if, and only if, you downloaded the file from the official
GitHub release page. This is expected behaviour for unsigned independent software.

## Run from source (Python 3.12, stdlib only)

```
python -m rdc_quote_checker             # open the app
python -m rdc_quote_checker --selftest  # load and validate every data file, exit 0
python -m pytest tests -q               # test suite (pytest is a dev dependency only)
```

The app itself has **zero runtime dependencies** beyond the Python standard library
(tkinter/ttk, json, csv, urllib, pathlib).

## Build

```
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

which runs the tests, then:

```
python -m PyInstaller --onefile --windowed --name RDC-Quote-Checker --add-data "data;data" rdc_quote_checker/__main__.py
```

PyInstaller is a build-time dependency (`pip install pyinstaller`) and is **not** required
to run the app from source. Installer: Inno Setup 6, `iscc installer.iss` → `dist\RDC-Quote-Checker-Setup-0.1.0.exe`.

## Data updates

*About → Check for data update* performs exactly **one** HTTPS request, to
`https://realdentalcosts.com/api/v1/index/meta.json` (10 s timeout, payload validated,
20 MB ceiling). It compares `edition`/`generated_at` with the embedded copy and tells you
whether a newer edition exists. On any failure the embedded data is kept and the app keeps
working offline. No other request is ever made; nothing is sent about you or your quote.
Updated data files, when present, are read from `%LOCALAPPDATA%\RealDentalCosts\data\`.

## Limits — please read

- Ranges for **exam/cleaning, fillings, extractions, root canal, deep cleaning, whitening,
  all-on-4** are `estimated` or `modeled`: the national range scaled by the state's
  Restorative Cost Index. Only implant (and crown/veneer/braces/denture from the published
  per-state source) are `observed`. Each line shows its `basis` and `confidence`.
- The Restorative Cost Index is valid inside the restorative regime only. It does **not**
  predict orthodontic or cosmetic prices.
- Medicaid figures are **paid per claim line, 2018-2024**, from HHS T-MSIS; HHS suppresses
  cells under 12 claim lines or 12 patients, so small states are incomplete and absence is
  **not** a statement of non-coverage. Managed-care encounters may carry nominal amounts in
  AZ/FL/MI/OR/VA (flagged in the app).
- A verdict is a **market comparison**, never a judgement on the dentist, the materials or
  the clinical necessity of a treatment.

## Licence

- Code: **MIT** (see `LICENSE`).
- Data in `data/`: **CC BY 4.0** — Real Dental Costs, https://realdentalcosts.com,
  DOI https://doi.org/10.5281/zenodo.20531728. Third-party sources keep their own terms and
  are cited in the `provenance` block of every file.

## Project layout

```
rdc_quote_checker/__main__.py   entry point, --selftest
rdc_quote_checker/data.py       loading, minimal schema validation, update check
rdc_quote_checker/logic.py      verdicts, totals, exports (pure, no tkinter)
rdc_quote_checker/ui.py         tkinter/ttk interface
data/                           embedded Real Dental Costs API v1 copy (~9 MB)
tests/                          pytest suite
```
