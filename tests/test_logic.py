"""Unit tests for the pure business logic (no data files, no tkinter)."""

import pytest

from rdc_quote_checker.logic import (
    ATTRIBUTION,
    DISCLAIMER,
    DOI,
    VERDICT_ABOVE,
    VERDICT_BELOW,
    VERDICT_IN,
    VERDICT_UNKNOWN,
    Band,
    QuoteError,
    QuoteLine,
    cash_vs_medicaid_ratio,
    classify_price,
    evaluate_line,
    format_money,
    format_pct,
    is_newer_edition,
    medicaid_state_summary,
    normalize_cdt_code,
    normalize_state_code,
    parse_price,
    parse_quantity,
    pct_difference,
    quote_to_csv,
    quote_to_report,
    summarize_quote,
)

BAND_TX_IMPLANT = Band(
    state_code="TX",
    low_usd=3680,
    avg_usd=4410,
    high_usd=5610,
    confidence=72,
    basis="observed",
    source="https://doi.org/10.5281/zenodo.20531728",
    period="2025-2026",
    label="Single dental implant (complete)",
)


def line(price, qty=1, procedure="dental-implant"):
    return QuoteLine(procedure=procedure, state_code="TX", quantity=qty, unit_price_usd=price)


def test_classify_inside_band():
    assert classify_price(4200, 3680, 4410, 5610) == VERDICT_IN


def test_classify_on_low_bound_is_in_range():
    assert classify_price(3680, 3680, 4410, 5610) == VERDICT_IN


def test_classify_on_high_bound_is_in_range():
    assert classify_price(5610, 3680, 4410, 5610) == VERDICT_IN


def test_classify_just_below_bound():
    assert classify_price(3679.99, 3680, 4410, 5610) == VERDICT_BELOW


def test_classify_just_above_bound():
    assert classify_price(5610.01, 3680, 4410, 5610) == VERDICT_ABOVE


def test_classify_without_band_is_unknown():
    assert classify_price(1000, None, None, None) == VERDICT_UNKNOWN


def test_pct_difference_signed_and_rounded():
    assert pct_difference(4410, 4410) == 0.0
    assert pct_difference(5610, 4410) == 27.2
    assert pct_difference(3680, 4410) == -16.6


def test_pct_difference_guards_zero_reference():
    assert pct_difference(100, 0) is None
    assert pct_difference(100, None) is None


def test_normalize_state_code():
    assert normalize_state_code(" tx ") == "TX"
    with pytest.raises(QuoteError):
        normalize_state_code("TEX")


def test_normalize_cdt_code():
    assert normalize_cdt_code("d2740") == "D2740"
    for bad in ("2740", "D274", "DD740"):
        with pytest.raises(QuoteError):
            normalize_cdt_code(bad)


def test_parse_price_accepts_currency_formatting():
    assert parse_price("$4,200.00") == 4200.0
    assert parse_price(1500) == 1500.0


def test_parse_price_rejects_garbage_and_negatives():
    with pytest.raises(QuoteError):
        parse_price("abc")
    with pytest.raises(QuoteError):
        parse_price("")
    with pytest.raises(QuoteError):
        parse_price(-1)


def test_parse_quantity_rules():
    assert parse_quantity("3") == 3
    with pytest.raises(QuoteError):
        parse_quantity("0")
    with pytest.raises(QuoteError):
        parse_quantity("two")


def test_evaluate_line_in_range():
    result = evaluate_line(line(4200), BAND_TX_IMPLANT)
    assert result.verdict == VERDICT_IN
    assert result.line_total_usd == 4200.0
    assert result.reference_total_usd == 4410.0
    assert result.diff_vs_avg_usd == -210.0
    assert result.pct_vs_avg == -4.8


def test_evaluate_line_quantity_multiplies_totals():
    result = evaluate_line(line(4200, qty=2), BAND_TX_IMPLANT)
    assert result.verdict == VERDICT_IN  # verdict is per unit
    assert result.line_total_usd == 8400.0
    assert result.reference_total_usd == 8820.0
    assert result.diff_vs_avg_usd == -420.0


def test_evaluate_line_above_range():
    result = evaluate_line(line(9000), BAND_TX_IMPLANT)
    assert result.verdict == VERDICT_ABOVE
    assert result.pct_vs_avg == 104.1


def test_evaluate_line_without_band_is_safe():
    result = evaluate_line(line(1000), None)
    assert result.verdict == VERDICT_UNKNOWN
    assert result.reference_total_usd is None
    assert result.notes


def test_evaluate_line_flags_estimated_basis_and_low_confidence():
    band = Band(state_code="CA", low_usd=635, avg_usd=1395, high_usd=1905,
                confidence=59, basis="estimated")
    result = evaluate_line(
        QuoteLine("root-canal", "CA", 1, 1100), band
    )
    assert result.verdict == VERDICT_IN
    assert any("estimated" in n for n in result.notes)
    assert any("confidence" in n for n in result.notes)


def test_evaluate_line_rejects_bad_quantity():
    with pytest.raises(QuoteError):
        evaluate_line(line(1000, qty=0), BAND_TX_IMPLANT)


def test_summarize_quote_counts_and_totals():
    results = [
        evaluate_line(line(4200), BAND_TX_IMPLANT),
        evaluate_line(line(9000), BAND_TX_IMPLANT),
        evaluate_line(line(100), BAND_TX_IMPLANT),
        evaluate_line(line(500), None),
    ]
    summary = summarize_quote(results)
    assert summary.n_lines == 4
    assert summary.n_in == 1 and summary.n_above == 1
    assert summary.n_below == 1 and summary.n_unknown == 1
    assert summary.quote_total_usd == 13800.0
    assert summary.reference_total_usd == 13230.0
    assert summary.diff_vs_avg_usd == 570.0


def test_summarize_empty_quote():
    summary = summarize_quote([])
    assert summary.n_lines == 0
    assert summary.quote_total_usd == 0
    assert summary.pct_vs_avg is None


def test_format_helpers():
    assert format_money(4410) == "$4,410"
    assert format_money(4410.5) == "$4,410.50"
    assert format_money(None) == ""
    assert format_pct(-4.8) == "-4.8%"
    assert format_pct(4.8) == "+4.8%"
    assert format_pct(None) == ""


def test_csv_export_carries_attribution_and_doi():
    csv_text = quote_to_csv([evaluate_line(line(4200), BAND_TX_IMPLANT)], edition="2026.1")
    assert DOI in csv_text
    assert ATTRIBUTION in csv_text
    assert "CC BY 4.0" in csv_text
    assert DISCLAIMER in csv_text
    assert "2026.1" in csv_text


def test_csv_export_rows_and_total():
    csv_text = quote_to_csv(
        [evaluate_line(line(4200), BAND_TX_IMPLANT), evaluate_line(line(1500), None)]
    )
    body = [r for r in csv_text.splitlines() if not r.startswith("#")]
    assert body[0].startswith("procedure,state,quantity")
    assert "in range" in body[1]
    assert "no reference data" in body[2]
    assert body[-1].startswith("TOTAL")
    assert "5700.00" in body[-1]


def test_report_export_is_printable_text():
    report = quote_to_report([evaluate_line(line(4200), BAND_TX_IMPLANT)], edition="2026.1")
    assert "QUOTE REVIEW" in report
    assert "IN RANGE" in report
    assert DISCLAIMER in report
    assert DOI in report


def test_medicaid_state_summary_flattens_entry():
    entry = {
        "state": "Florida",
        "code": "FL",
        "quality_flag": "nominal_amounts_suspected",
        "quality_evidence": "nominal paid amounts",
        "confidence": 77,
        "latest": {"period": "2023-2024", "paid_per_line_wavg": 397, "median_cell": 256.83,
                   "lines": 2025, "n_providers": 21},
        "official_fee": None,
    }
    summary = medicaid_state_summary(entry)
    assert summary["paid_per_line_usd"] == 397
    assert summary["nominal_suspected"] is True
    assert summary["official_fee_usd"] is None


def test_medicaid_state_summary_ok_state():
    entry = {
        "state": "Alaska", "code": "AK", "quality_flag": "ok", "confidence": 76,
        "latest": {"period": "2023-2024", "paid_per_line_wavg": 385.53},
        "official_fee": {"fee_usd": 826.62, "effective_date": "2026-01-01",
                         "source_url": "https://example.org/x.pdf"},
    }
    summary = medicaid_state_summary(entry)
    assert summary["nominal_suspected"] is False
    assert summary["official_fee_usd"] == 826.62


def test_cash_vs_medicaid_ratio():
    assert cash_vs_medicaid_ratio(1369, 546.48) == 2.51
    assert cash_vs_medicaid_ratio(1369, None) is None
    assert cash_vs_medicaid_ratio(None, 546.48) is None
    assert cash_vs_medicaid_ratio(1369, 0) is None


def test_is_newer_edition_detects_new_edition():
    assert is_newer_edition({"edition": "2026.1"}, {"edition": "2026.2"}) is True
    assert is_newer_edition({"edition": "2026.2"}, {"edition": "2026.1"}) is False


def test_is_newer_edition_uses_generated_at_as_tiebreak():
    local = {"edition": "2026.1", "generated_at": "2026-09-15T10:45:13.208Z"}
    remote = {"edition": "2026.1", "generated_at": "2026-10-01T00:00:00.000Z"}
    assert is_newer_edition(local, remote) is True
    assert is_newer_edition(remote, local) is False


def test_is_newer_edition_ignores_garbage():
    assert is_newer_edition({"edition": "2026.1"}, {}) is False
    assert is_newer_edition({"edition": "2026.1"}, "nope") is False
