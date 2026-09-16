"""Data loading, validation and update check for the Quote Checker.

Reads the embedded copy of the Real Dental Costs static API (v1, CC BY 4.0).
No third-party dependency, no tkinter, every file opened with encoding='utf-8'.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from .logic import Band, QuoteError, is_newer_edition, normalize_cdt_code, normalize_state_code

META_URL = "https://realdentalcosts.com/api/v1/index/meta.json"
UPDATE_TIMEOUT_S = 10
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024
USER_AGENT = "RDC-Quote-Checker/0.1.0 (+https://realdentalcosts.com)"

EXPECTED_PROCEDURES = 12
EXPECTED_STATES = 51
EXPECTED_MEDICAID_CODES = 61


class DataError(RuntimeError):
    """Raised when embedded data is missing or fails minimal validation."""


def default_data_dir() -> Path:
    """Locate the data directory (PyInstaller bundle, user copy, or repo)."""
    user_dir = user_data_dir()
    if (user_dir / "index" / "meta.json").is_file():
        return user_dir
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return Path(bundle) / "data"
    return Path(__file__).resolve().parent.parent / "data"


def user_data_dir() -> Path:
    """%LOCALAPPDATA%\\RealDentalCosts\\data (updated data lives here)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(base) / "RealDentalCosts" / "data"


def read_json(path: Path) -> Any:
    """Read one UTF-8 JSON file, raising DataError on any problem."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise DataError("missing data file: %s" % path)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise DataError("invalid JSON in %s: %s" % (path, exc))


def validate_meta(obj: Any) -> Dict[str, Any]:
    """Minimal schema check of an index/meta.json payload."""
    if not isinstance(obj, dict):
        raise DataError("meta must be a JSON object")
    for key in ("api_version", "edition", "generated_at", "license"):
        if not isinstance(obj.get(key), str) or not obj[key]:
            raise DataError("meta: missing or invalid %r" % key)
    if obj["api_version"] != "v1":
        raise DataError("meta: unsupported api_version %r" % obj["api_version"])
    return obj


def validate_procedure(obj: Any) -> Dict[str, Any]:
    """Minimal schema check of a procedure/{slug}.json payload."""
    if not isinstance(obj, dict):
        raise DataError("procedure must be a JSON object")
    for key in ("slug", "label", "basis"):
        if not isinstance(obj.get(key), str):
            raise DataError("procedure: missing %r" % key)
    by_state = obj.get("by_state")
    if not isinstance(by_state, list) or len(by_state) != EXPECTED_STATES:
        raise DataError(
            "procedure %s: by_state must hold %d entries"
            % (obj.get("slug"), EXPECTED_STATES)
        )
    for entry in by_state:
        if not isinstance(entry, dict) or not isinstance(entry.get("code"), str):
            raise DataError("procedure %s: malformed by_state entry" % obj.get("slug"))
        for key in ("low_usd", "avg_usd", "high_usd"):
            value = entry.get(key)
            if not isinstance(value, (int, float)) or value <= 0:
                raise DataError(
                    "procedure %s / %s: invalid %s"
                    % (obj.get("slug"), entry.get("code"), key)
                )
        if not entry["low_usd"] <= entry["avg_usd"] <= entry["high_usd"]:
            raise DataError(
                "procedure %s / %s: low <= avg <= high violated"
                % (obj.get("slug"), entry.get("code"))
            )
    return obj


def validate_state(obj: Any) -> Dict[str, Any]:
    """Minimal schema check of a state/{xx}.json payload."""
    if not isinstance(obj, dict):
        raise DataError("state must be a JSON object")
    if not isinstance(obj.get("code"), str) or len(obj["code"]) != 2:
        raise DataError("state: missing code")
    rci = obj.get("restorative_cost_index")
    if not isinstance(rci, dict) or not isinstance(rci.get("value"), (int, float)):
        raise DataError("state %s: missing restorative_cost_index.value" % obj["code"])
    procedures = obj.get("procedures")
    if not isinstance(procedures, list) or len(procedures) != EXPECTED_PROCEDURES:
        raise DataError(
            "state %s: procedures must hold %d entries"
            % (obj["code"], EXPECTED_PROCEDURES)
        )
    return obj


def validate_medicaid(obj: Any) -> Dict[str, Any]:
    """Minimal schema check of a medicaid/{code}.json payload."""
    if not isinstance(obj, dict):
        raise DataError("medicaid must be a JSON object")
    if not isinstance(obj.get("code"), str):
        raise DataError("medicaid: missing code")
    if not isinstance(obj.get("national"), dict):
        raise DataError("medicaid %s: missing national block" % obj.get("code"))
    if not isinstance(obj.get("states"), list) or not obj["states"]:
        raise DataError("medicaid %s: missing states[]" % obj.get("code"))
    if not isinstance(obj.get("caveats"), list) or not obj["caveats"]:
        raise DataError("medicaid %s: missing caveats" % obj.get("code"))
    return obj


class DataStore:
    """Lazy, cached access to the embedded Real Dental Costs data set."""

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else default_data_dir()
        self._cache: Dict[str, Any] = {}
        if not (self.data_dir / "index" / "meta.json").is_file():
            raise DataError("no data directory at %s" % self.data_dir)

    # -- raw documents ---------------------------------------------------
    def _load(self, relative: str, validator=None) -> Any:
        if relative not in self._cache:
            obj = read_json(self.data_dir / relative)
            if validator is not None:
                validator(obj)
            self._cache[relative] = obj
        return self._cache[relative]

    def meta(self) -> Dict[str, Any]:
        return self._load("index/meta.json", validate_meta)

    def edition(self) -> str:
        return str(self.meta().get("edition", ""))

    def procedures(self) -> List[Dict[str, Any]]:
        return self._load("procedures.json")["procedures"]

    def states(self) -> List[Dict[str, Any]]:
        return self._load("states.json")["states"]

    def procedure_slugs(self) -> List[str]:
        return [p["slug"] for p in self.procedures()]

    def state_codes(self) -> List[str]:
        return [s["code"] for s in self.states()]

    def medicaid_codes(self) -> List[str]:
        index = self._load("medicaid/index.json")
        codes = index.get("codes")
        if isinstance(codes, dict):
            return sorted(codes.keys())
        if isinstance(codes, list):
            out = []
            for item in codes:
                out.append(item["code"] if isinstance(item, dict) else str(item))
            return sorted(out)
        raise DataError("medicaid/index.json: unreadable codes list")

    def medicaid_labels(self) -> Dict[str, str]:
        index = self._load("medicaid/index.json")
        codes = index.get("codes")
        if isinstance(codes, dict):
            out = {}
            for code, value in codes.items():
                out[code] = value if isinstance(value, str) else str(
                    (value or {}).get("label", "")
                )
            return out
        return {c: "" for c in self.medicaid_codes()}

    def procedure(self, slug: str) -> Dict[str, Any]:
        slug = str(slug).strip().lower()
        if slug not in self.procedure_slugs():
            raise QuoteError("unknown procedure: %r" % slug)
        return self._load("procedure/%s.json" % slug, validate_procedure)

    def state(self, code: str) -> Dict[str, Any]:
        code = normalize_state_code(code)
        if code not in self.state_codes():
            raise QuoteError("unknown state: %r" % code)
        return self._load("state/%s.json" % code.lower(), validate_state)

    def medicaid(self, code: str) -> Dict[str, Any]:
        code = normalize_cdt_code(code)
        if code not in self.medicaid_codes():
            raise QuoteError("unknown CDT code: %r" % code)
        return self._load("medicaid/%s.json" % code, validate_medicaid)

    def fee_index(self) -> Dict[str, Any]:
        return self._load("medicaid-dental-fee-index-2026.json")

    # -- derived views ---------------------------------------------------
    def band(self, slug: str, state_code: str) -> Band:
        """Reference band for one procedure in one state."""
        doc = self.procedure(slug)
        code = normalize_state_code(state_code)
        for entry in doc["by_state"]:
            if entry.get("code") == code:
                provenance = doc.get("provenance") or {}
                return Band(
                    state_code=code,
                    low_usd=float(entry["low_usd"]),
                    avg_usd=float(entry["avg_usd"]),
                    high_usd=float(entry["high_usd"]),
                    confidence=entry.get("confidence", provenance.get("confidence")),
                    basis=doc.get("basis"),
                    source=provenance.get("source_url") or provenance.get("source"),
                    period=provenance.get("period"),
                    label=doc.get("label"),
                )
        raise QuoteError("no band for %s in %s" % (slug, code))

    def procedure_label(self, slug: str) -> str:
        for entry in self.procedures():
            if entry["slug"] == slug:
                return entry.get("label", slug)
        raise QuoteError("unknown procedure: %r" % slug)

    def medicaid_state(self, code: str, state_code: str) -> Optional[Dict[str, Any]]:
        """states[] entry for one CDT code in one state, None when unpublished."""
        doc = self.medicaid(code)
        wanted = normalize_state_code(state_code)
        for entry in doc["states"]:
            if entry.get("code") == wanted:
                return entry
        return None

    def fee_index_row(self, code: str, state_code: str) -> Optional[Dict[str, Any]]:
        """Fee Index 2026 row (state FFS schedule) for a CDT code, if covered."""
        wanted_code = normalize_cdt_code(code)
        wanted_state = normalize_state_code(state_code)
        for row in self.fee_index().get("rows", []):
            if row.get("cdt_code") == wanted_code and row.get("state_code") == wanted_state:
                return row
        return None

    # -- integrity -------------------------------------------------------
    def selftest(self) -> Dict[str, int]:
        """Load and validate every document; raise DataError on any defect."""
        validate_meta(self.meta())
        states = self.state_codes()
        slugs = self.procedure_slugs()
        codes = self.medicaid_codes()
        if len(states) != EXPECTED_STATES:
            raise DataError("expected %d states, found %d" % (EXPECTED_STATES, len(states)))
        if len(slugs) != EXPECTED_PROCEDURES:
            raise DataError(
                "expected %d procedures, found %d" % (EXPECTED_PROCEDURES, len(slugs))
            )
        if len(codes) != EXPECTED_MEDICAID_CODES:
            raise DataError(
                "expected %d Medicaid codes, found %d"
                % (EXPECTED_MEDICAID_CODES, len(codes))
            )
        bands = 0
        for slug in slugs:
            self.procedure(slug)
            for state_code in states:
                self.band(slug, state_code)
                bands += 1
        for state_code in states:
            self.state(state_code)
        for code in codes:
            self.medicaid(code)
        fee_rows = len(self.fee_index().get("rows", []))
        if fee_rows <= 0:
            raise DataError("fee index holds no rows")
        return {
            "states": len(states),
            "procedures": len(slugs),
            "medicaid_codes": len(codes),
            "medicaid_files": len(codes) + 1,
            "bands": bands,
            "fee_index_rows": fee_rows,
        }


def fetch_remote_meta(
    url: str = META_URL, timeout: int = UPDATE_TIMEOUT_S
) -> Dict[str, Any]:
    """GET the published meta.json over HTTPS. No other network request exists."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise DataError("refusing non-HTTPS URL: %s" % url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = response.read(MAX_DOWNLOAD_BYTES + 1)
    if len(payload) > MAX_DOWNLOAD_BYTES:
        raise DataError("remote meta.json exceeds %d bytes" % MAX_DOWNLOAD_BYTES)
    try:
        obj = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise DataError("remote meta.json is not valid JSON: %s" % exc)
    return validate_meta(obj)


def check_for_update(
    store: DataStore, url: str = META_URL, timeout: int = UPDATE_TIMEOUT_S
) -> Dict[str, Any]:
    """Compare embedded edition with the published one. Never raises.

    On any network/validation failure the embedded data is kept as-is and the
    result carries ok=False with the error message.
    """
    local = store.meta()
    result = {
        "ok": False,
        "update_available": False,
        "local_edition": local.get("edition"),
        "local_generated_at": local.get("generated_at"),
        "remote_edition": None,
        "remote_generated_at": None,
        "error": None,
    }
    try:
        remote = fetch_remote_meta(url, timeout)
    except Exception as exc:  # network, TLS, timeout, schema: all non-fatal
        result["error"] = "%s: %s" % (type(exc).__name__, exc)
        return result
    result["ok"] = True
    result["remote_edition"] = remote.get("edition")
    result["remote_generated_at"] = remote.get("generated_at")
    result["update_available"] = is_newer_edition(local, remote)
    return result
