"""Tests against the embedded data set, the update check and the UI bootstrap."""

import json

import pytest

from rdc_quote_checker.data import (
    EXPECTED_MEDICAID_CODES,
    EXPECTED_PROCEDURES,
    EXPECTED_STATES,
    DataError,
    DataStore,
    check_for_update,
    fetch_remote_meta,
    validate_medicaid,
    validate_meta,
    validate_procedure,
    validate_state,
)
from rdc_quote_checker.logic import (
    VERDICT_IN,
    QuoteError,
    QuoteLine,
    evaluate_line,
    summarize_quote,
)


@pytest.fixture(scope="module")
def store():
    return DataStore()


def test_store_counts(store):
    assert len(store.state_codes()) == EXPECTED_STATES
    assert len(store.procedure_slugs()) == EXPECTED_PROCEDURES
    assert len(store.medicaid_codes()) == EXPECTED_MEDICAID_CODES


def test_selftest_loads_everything(store):
    counts = store.selftest()
    assert counts["bands"] == EXPECTED_STATES * EXPECTED_PROCEDURES
    assert counts["medicaid_files"] == EXPECTED_MEDICAID_CODES + 1
    assert counts["fee_index_rows"] > 0


def test_meta_is_v1_and_cc_by(store):
    meta = store.meta()
    assert meta["api_version"] == "v1"
    assert meta["license"] == "CC-BY-4.0"
    assert "zenodo.20531728" in meta["doi"]


def test_band_matches_published_json(store):
    band = store.band("dental-implant", "TX")
    assert (band.low_usd, band.avg_usd, band.high_usd) == (3680.0, 4410.0, 5610.0)
    assert band.basis == "observed"


def test_unknown_procedure_and_state_raise(store):
    with pytest.raises(QuoteError):
        store.procedure("tooth-fairy")
    with pytest.raises(QuoteError):
        store.state("ZZ")
    with pytest.raises(QuoteError):
        store.medicaid("D9999")


def test_state_document_shape(store):
    doc = store.state("TX")
    assert doc["state"] == "Texas"
    assert doc["restorative_cost_index"]["value"] == 98
    assert len(doc["procedures"]) == EXPECTED_PROCEDURES


def test_medicaid_state_lookup(store):
    entry = store.medicaid_state("D2740", "FL")
    assert entry["state"] == "Florida"
    assert entry["quality_flag"] == "nominal_amounts_suspected"
    assert entry["latest"]["paid_per_line_wavg"] > 0


def test_medicaid_state_absent_returns_none(store):
    doc = store.medicaid("D2740")
    published = {s["code"] for s in doc["states"]}
    missing = [c for c in store.state_codes() if c not in published]
    assert missing, "expected at least one unpublished state for D2740"
    assert store.medicaid_state("D2740", missing[0]) is None


def test_medicaid_cash_benchmark_and_caveats(store):
    doc = store.medicaid("D2740")
    assert doc["cash_benchmark"]["procedure_slug"] == "dental-crown"
    assert any("not a consumer price" in c or "not an allowed amount" in c
               for c in doc["caveats"])


def test_fee_index_row(store):
    row = store.fee_index_row("D2740", "FL")
    assert row["status"] == "children_only"
    assert row["fee_usd"] is None
    assert row["fee_children_usd"] == 340.37
    assert store.fee_index_row("D2740", "AK")["fee_usd"] == 826.62


def test_fee_index_covers_four_codes(store):
    index = store.fee_index()
    assert set(index["codes"]) == {"D2740", "D3330", "D5110", "D2950"}
    assert index["rate_basis"] == "state_ffs"


def test_five_line_reference_quote(store):
    """The acceptance quote: values must match the published JSON."""
    plan = [
        ("dental-implant", "TX", 4200),
        ("dental-crown", "TX", 1500),
        ("root-canal", "CA", 1100),
        ("dentures", "NY", 2000),
    ]
    results = []
    for slug, state_code, price in plan:
        band = store.band(slug, state_code)
        results.append(
            evaluate_line(
                QuoteLine(slug, state_code, 1, price, store.procedure_label(slug)), band
            )
        )
    assert [r.verdict for r in results] == [VERDICT_IN] * 4
    summary = summarize_quote(results)
    assert summary.quote_total_usd == 8800.0
    assert summary.reference_total_usd == 4410 + 1250 + 1395 + 2158
    # fifth line: FL Medicaid lookup for D2740
    entry = store.medicaid_state("D2740", "FL")
    assert entry["latest"]["paid_per_line_wavg"] < store.medicaid("D2740")[
        "cash_benchmark"
    ]["national_avg_usd"]


def test_missing_data_dir_raises(tmp_path):
    with pytest.raises(DataError):
        DataStore(tmp_path)


def test_read_json_failure_is_dataerror(tmp_path):
    (tmp_path / "index").mkdir()
    (tmp_path / "index" / "meta.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(DataError):
        DataStore(tmp_path).meta()


def test_validate_meta_rejects_bad_payloads():
    with pytest.raises(DataError):
        validate_meta(["nope"])
    with pytest.raises(DataError):
        validate_meta({"api_version": "v2", "edition": "x", "generated_at": "x",
                       "license": "x"})
    with pytest.raises(DataError):
        validate_meta({"edition": "2026.1"})


def test_validate_procedure_rejects_broken_band():
    payload = {
        "slug": "x", "label": "X", "basis": "observed",
        "by_state": [{"code": "TX", "low_usd": 100, "avg_usd": 50, "high_usd": 200}]
        * EXPECTED_STATES,
    }
    with pytest.raises(DataError):
        validate_procedure(payload)


def test_validate_state_and_medicaid_reject_incomplete():
    with pytest.raises(DataError):
        validate_state({"code": "TX", "restorative_cost_index": {"value": 98},
                        "procedures": []})
    with pytest.raises(DataError):
        validate_medicaid({"code": "D2740", "national": {}, "states": []})


def test_check_for_update_survives_network_failure(store, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("no network")

    monkeypatch.setattr("rdc_quote_checker.data.fetch_remote_meta", boom)
    result = check_for_update(store)
    assert result["ok"] is False
    assert result["update_available"] is False
    assert "no network" in result["error"]
    assert result["local_edition"] == store.edition()


def test_check_for_update_detects_newer_edition(store, monkeypatch):
    monkeypatch.setattr(
        "rdc_quote_checker.data.fetch_remote_meta",
        lambda *a, **k: {"api_version": "v1", "edition": "2026.2",
                         "generated_at": "2026-12-01T00:00:00.000Z",
                         "license": "CC-BY-4.0"},
    )
    result = check_for_update(store)
    assert result["ok"] is True
    assert result["update_available"] is True
    assert result["remote_edition"] == "2026.2"


def test_check_for_update_same_edition(store, monkeypatch):
    monkeypatch.setattr(
        "rdc_quote_checker.data.fetch_remote_meta", lambda *a, **k: dict(store.meta())
    )
    result = check_for_update(store)
    assert result["ok"] is True
    assert result["update_available"] is False


def test_fetch_remote_meta_refuses_plain_http():
    with pytest.raises(DataError):
        fetch_remote_meta("http://realdentalcosts.com/api/v1/index/meta.json")


def test_fetch_remote_meta_validates_payload(monkeypatch):
    class FakeResponse:
        def __init__(self, payload):
            self.payload = payload

        def read(self, *_):
            return self.payload

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *a, **k: FakeResponse(json.dumps({"api_version": "v1"}).encode("utf-8")),
    )
    with pytest.raises(DataError):
        fetch_remote_meta()


def test_selftest_entry_point_returns_zero(capsys):
    from rdc_quote_checker.__main__ import main

    assert main(["--selftest"]) == 0
    out = capsys.readouterr().out
    assert "selftest OK" in out
    assert "51 states x 12 procedures" in out


def test_ui_window_builds_and_closes(store):
    tk = pytest.importorskip("tkinter")
    try:
        root = tk.Tk()
    except tk.TclError:  # headless machine
        pytest.skip("no display available")
    root.withdraw()
    try:
        from rdc_quote_checker.ui import create_app

        app = create_app(root, store=store)
        app.proc_var.set("Single dental implant (complete) (dental-implant)")
        app.state_var.set("Texas (TX)")
        app.price_var.set("4200")
        app.add_line()
        assert len(app.results) == 1
        assert app.results[0].verdict == VERDICT_IN
        assert "Quote total" in app.totals_var.get()
        app.cdt_var.set("D2740 - Porcelain/ceramic crown")
        app.medicaid_state_var.set("Florida (FL)")
        app.lookup_medicaid()
        assert "D2740" in app.medicaid_text.get("1.0", "end")
        app.state_tab_var.set("Texas (TX)")
        app.show_state()
        assert "Restorative Cost Index 98" in app.state_summary_var.get()
        root.update_idletasks()
    finally:
        root.destroy()
