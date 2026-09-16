"""Pure business logic for Real Dental Costs - Quote Checker.

No tkinter, no I/O: every function here is deterministic and testable.
All money values are USD.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

ATTRIBUTION = "Real Dental Costs - https://realdentalcosts.com"
DOI = "https://doi.org/10.5281/zenodo.20531728"
LICENSE = "CC BY 4.0"
DISCLAIMER = (
    "Independent pricing research. Not medical, dental or insurance advice."
)

VERDICT_BELOW = "below range"
VERDICT_IN = "in range"
VERDICT_ABOVE = "above range"
VERDICT_UNKNOWN = "no reference data"

VERDICTS = (VERDICT_BELOW, VERDICT_IN, VERDICT_ABOVE, VERDICT_UNKNOWN)


class QuoteError(ValueError):
    """Raised when a quote line cannot be evaluated."""


@dataclass(frozen=True)
class Band:
    """A [low, avg, high] reference band for one procedure in one state."""

    state_code: str
    low_usd: float
    avg_usd: float
    high_usd: float
    confidence: Optional[int] = None
    basis: Optional[str] = None
    source: Optional[str] = None
    period: Optional[str] = None
    label: Optional[str] = None


@dataclass
class QuoteLine:
    """One line of a treatment plan as typed by the user."""

    procedure: str
    state_code: str
    quantity: int = 1
    unit_price_usd: float = 0.0
    label: str = ""


@dataclass
class LineResult:
    """Evaluation of a single quote line against its reference band."""

    line: QuoteLine
    band: Optional[Band]
    verdict: str
    line_total_usd: float
    reference_total_usd: Optional[float]
    diff_vs_avg_usd: Optional[float]
    pct_vs_avg: Optional[float]
    notes: List[str] = field(default_factory=list)


@dataclass
class QuoteSummary:
    """Totals for a whole quote."""

    n_lines: int
    quote_total_usd: float
    reference_total_usd: float
    diff_vs_avg_usd: float
    pct_vs_avg: Optional[float]
    n_below: int
    n_in: int
    n_above: int
    n_unknown: int


def normalize_state_code(value: str) -> str:
    """Return a two-letter upper-case state code."""
    if value is None:
        raise QuoteError("state code is required")
    code = str(value).strip().upper()
    if len(code) != 2 or not code.isalpha():
        raise QuoteError("invalid state code: %r" % value)
    return code


def normalize_cdt_code(value: str) -> str:
    """Return a normalized CDT code such as D2740."""
    if value is None:
        raise QuoteError("CDT code is required")
    code = str(value).strip().upper().replace(" ", "")
    if len(code) != 5 or code[0] != "D" or not code[1:].isdigit():
        raise QuoteError("invalid CDT code: %r" % value)
    return code


def parse_price(value: Any) -> float:
    """Parse a user-typed price ('$4,200.00' -> 4200.0)."""
    if isinstance(value, (int, float)):
        price = float(value)
    else:
        text = str(value).strip().replace("$", "").replace(",", "").replace(" ", "")
        if not text:
            raise QuoteError("price is required")
        try:
            price = float(text)
        except ValueError:
            raise QuoteError("invalid price: %r" % value)
    if price < 0:
        raise QuoteError("price cannot be negative")
    return price


def parse_quantity(value: Any) -> int:
    """Parse a user-typed quantity (defaults are rejected, must be >= 1)."""
    if isinstance(value, bool):
        raise QuoteError("invalid quantity: %r" % value)
    try:
        qty = int(str(value).strip())
    except (ValueError, AttributeError):
        raise QuoteError("invalid quantity: %r" % value)
    if qty < 1:
        raise QuoteError("quantity must be at least 1")
    return qty


def classify_price(
    price: float,
    low: Optional[float],
    avg: Optional[float],
    high: Optional[float],
) -> str:
    """Classify a unit price against a [low, high] band (inclusive bounds)."""
    if low is None or high is None:
        return VERDICT_UNKNOWN
    if price < float(low):
        return VERDICT_BELOW
    if price > float(high):
        return VERDICT_ABOVE
    return VERDICT_IN


def pct_difference(price: float, reference: Optional[float]) -> Optional[float]:
    """Percent difference of price vs reference, rounded to 1 decimal."""
    if reference in (None, 0):
        return None
    return round((price - float(reference)) / float(reference) * 100.0, 1)


def evaluate_line(line: QuoteLine, band: Optional[Band]) -> LineResult:
    """Evaluate one quote line against its band. Never raises on missing band."""
    quantity = parse_quantity(line.quantity)
    unit_price = parse_price(line.unit_price_usd)
    line_total = round(unit_price * quantity, 2)
    notes: List[str] = []

    if band is None:
        return LineResult(
            line=line,
            band=None,
            verdict=VERDICT_UNKNOWN,
            line_total_usd=line_total,
            reference_total_usd=None,
            diff_vs_avg_usd=None,
            pct_vs_avg=None,
            notes=["No reference band for this procedure and state."],
        )

    verdict = classify_price(unit_price, band.low_usd, band.avg_usd, band.high_usd)
    reference_total = round(float(band.avg_usd) * quantity, 2)
    diff = round(line_total - reference_total, 2)
    pct = pct_difference(unit_price, band.avg_usd)

    if band.basis and band.basis != "observed":
        notes.append("Reference is %s, not a measured per-state price." % band.basis)
    if band.confidence is not None and band.confidence < 60:
        notes.append("Low confidence (%s/100)." % band.confidence)

    return LineResult(
        line=line,
        band=band,
        verdict=verdict,
        line_total_usd=line_total,
        reference_total_usd=reference_total,
        diff_vs_avg_usd=diff,
        pct_vs_avg=pct,
        notes=notes,
    )


def summarize_quote(results: Sequence[LineResult]) -> QuoteSummary:
    """Aggregate line results into quote totals."""
    quote_total = round(sum(r.line_total_usd for r in results), 2)
    reference_total = round(
        sum(r.reference_total_usd or 0.0 for r in results), 2
    )
    diff = round(quote_total - reference_total, 2)
    return QuoteSummary(
        n_lines=len(results),
        quote_total_usd=quote_total,
        reference_total_usd=reference_total,
        diff_vs_avg_usd=diff,
        pct_vs_avg=pct_difference(quote_total, reference_total or None),
        n_below=sum(1 for r in results if r.verdict == VERDICT_BELOW),
        n_in=sum(1 for r in results if r.verdict == VERDICT_IN),
        n_above=sum(1 for r in results if r.verdict == VERDICT_ABOVE),
        n_unknown=sum(1 for r in results if r.verdict == VERDICT_UNKNOWN),
    )


def format_money(value: Optional[float]) -> str:
    """Format a USD amount for display ('' for None)."""
    if value is None:
        return ""
    return "${:,.0f}".format(value) if float(value).is_integer() else "${:,.2f}".format(value)


def format_pct(value: Optional[float]) -> str:
    """Format a signed percentage for display ('' for None)."""
    if value is None:
        return ""
    return "{:+.1f}%".format(value)


CSV_HEADER = [
    "procedure",
    "state",
    "quantity",
    "unit_price_usd",
    "line_total_usd",
    "state_low_usd",
    "state_avg_usd",
    "state_high_usd",
    "verdict",
    "diff_vs_state_avg_usd",
    "pct_vs_state_avg",
    "basis",
    "confidence",
    "source",
    "period",
]


def attribution_lines(edition: Optional[str] = None) -> List[str]:
    """Attribution block required by CC BY 4.0, used in every export."""
    lines = [
        "Real Dental Costs - Quote Checker",
        "Data: %s, licensed %s" % (ATTRIBUTION, LICENSE),
        "DOI: %s" % DOI,
        DISCLAIMER,
    ]
    if edition:
        lines.insert(2, "Data edition: %s" % edition)
    return lines


def quote_to_csv(
    results: Sequence[LineResult],
    summary: Optional[QuoteSummary] = None,
    edition: Optional[str] = None,
) -> str:
    """Render an annotated quote as CSV text (attribution comments on top)."""
    if summary is None:
        summary = summarize_quote(results)
    out = io.StringIO()
    for line in attribution_lines(edition):
        out.write("# %s\r\n" % line)
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for r in results:
        band = r.band
        writer.writerow(
            [
                r.line.label or r.line.procedure,
                r.line.state_code,
                r.line.quantity,
                "%.2f" % r.line.unit_price_usd,
                "%.2f" % r.line_total_usd,
                "" if band is None else band.low_usd,
                "" if band is None else band.avg_usd,
                "" if band is None else band.high_usd,
                r.verdict,
                "" if r.diff_vs_avg_usd is None else "%.2f" % r.diff_vs_avg_usd,
                "" if r.pct_vs_avg is None else "%.1f" % r.pct_vs_avg,
                "" if band is None else (band.basis or ""),
                "" if band is None or band.confidence is None else band.confidence,
                "" if band is None else (band.source or ""),
                "" if band is None else (band.period or ""),
            ]
        )
    writer.writerow([])
    writer.writerow(
        [
            "TOTAL",
            "",
            summary.n_lines,
            "",
            "%.2f" % summary.quote_total_usd,
            "",
            "%.2f" % summary.reference_total_usd,
            "",
            "",
            "%.2f" % summary.diff_vs_avg_usd,
            "" if summary.pct_vs_avg is None else "%.1f" % summary.pct_vs_avg,
            "",
            "",
            "",
            "",
        ]
    )
    return out.getvalue()


def quote_to_report(
    results: Sequence[LineResult],
    summary: Optional[QuoteSummary] = None,
    edition: Optional[str] = None,
) -> str:
    """Render a printable plain-text report of the quote."""
    if summary is None:
        summary = summarize_quote(results)
    lines = list(attribution_lines(edition))
    lines.append("")
    lines.append("QUOTE REVIEW")
    lines.append("=" * 60)
    for i, r in enumerate(results, 1):
        band = r.band
        lines.append(
            "%d. %s (%s) x%d at %s per unit -> %s"
            % (
                i,
                r.line.label or r.line.procedure,
                r.line.state_code,
                r.line.quantity,
                format_money(r.line.unit_price_usd),
                r.verdict.upper(),
            )
        )
        if band is not None:
            lines.append(
                "   State range: %s - %s - %s  (avg basis: %s, confidence %s)"
                % (
                    format_money(band.low_usd),
                    format_money(band.avg_usd),
                    format_money(band.high_usd),
                    band.basis or "n/a",
                    band.confidence if band.confidence is not None else "n/a",
                )
            )
            lines.append(
                "   Line total %s vs state average %s (%s, %s)"
                % (
                    format_money(r.line_total_usd),
                    format_money(r.reference_total_usd),
                    format_money(r.diff_vs_avg_usd),
                    format_pct(r.pct_vs_avg),
                )
            )
        for note in r.notes:
            lines.append("   Note: %s" % note)
    lines.append("=" * 60)
    lines.append(
        "TOTAL quoted: %s   |   state-average reference: %s   |   difference: %s (%s)"
        % (
            format_money(summary.quote_total_usd),
            format_money(summary.reference_total_usd),
            format_money(summary.diff_vs_avg_usd),
            format_pct(summary.pct_vs_avg),
        )
    )
    lines.append(
        "Lines: %d below range, %d in range, %d above range, %d without reference."
        % (summary.n_below, summary.n_in, summary.n_above, summary.n_unknown)
    )
    lines.append("")
    lines.append(DISCLAIMER)
    return "\r\n".join(lines) + "\r\n"


def medicaid_state_summary(entry: Dict[str, Any]) -> Dict[str, Any]:
    """Flatten one medicaid/{code}.json states[] entry for display."""
    latest = entry.get("latest") or {}
    official = entry.get("official_fee") or {}
    flag = entry.get("quality_flag") or "ok"
    return {
        "state": entry.get("state"),
        "code": entry.get("code"),
        "period": latest.get("period"),
        "paid_per_line_usd": latest.get("paid_per_line_wavg"),
        "median_cell_usd": latest.get("median_cell"),
        "lines": latest.get("lines"),
        "n_providers": latest.get("n_providers"),
        "confidence": entry.get("confidence"),
        "quality_flag": flag,
        "quality_evidence": entry.get("quality_evidence"),
        "nominal_suspected": flag != "ok",
        "official_fee_usd": official.get("fee_usd"),
        "official_fee_effective": official.get("effective_date"),
        "official_fee_source": official.get("source_url"),
    }


def cash_vs_medicaid_ratio(
    cash_avg_usd: Optional[float], medicaid_paid_usd: Optional[float]
) -> Optional[float]:
    """How many times the cash benchmark exceeds the Medicaid paid amount."""
    if not cash_avg_usd or not medicaid_paid_usd:
        return None
    return round(float(cash_avg_usd) / float(medicaid_paid_usd), 2)


def is_newer_edition(
    local_meta: Dict[str, Any], remote_meta: Dict[str, Any]
) -> bool:
    """True when remote data is a newer edition (or newer generated_at)."""
    if not isinstance(remote_meta, dict) or not isinstance(local_meta, dict):
        return False
    local_edition = str(local_meta.get("edition") or "")
    remote_edition = str(remote_meta.get("edition") or "")
    if not remote_edition:
        return False
    if remote_edition != local_edition:
        return _version_key(remote_edition) > _version_key(local_edition)
    return str(remote_meta.get("generated_at") or "") > str(
        local_meta.get("generated_at") or ""
    )


def _version_key(edition: str) -> tuple:
    """Sort key tolerant to '2026.1' and 'T4-2026' style editions."""
    parts = []
    for chunk in edition.replace("-", ".").split("."):
        parts.append((1, int(chunk)) if chunk.isdigit() else (0, 0, chunk))
    return tuple(parts)
