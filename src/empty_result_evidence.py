"""Offline pure-function verdicts on whether an empty / not-found result
actually proves absence.

The core mistake this guards against: reporting "not found" as
"does not exist / was deleted / never ran" when the query actually
failed (permission denied, transport error, timeout), never explicitly
inspected the target location, or only covered part of the space.
Absence of evidence is only evidence of absence when the search was
explicit, complete, error-free, and authoritative.

Stdlib only, no I/O, no network. Callers collect evidence fields
themselves and pass them in.
"""

from __future__ import annotations

from typing import Any

VERDICTS = (
    "absence_confirmed",
    "absence_unproven",
    "error_masked_as_absence",
    "partial_coverage",
    "presence_confirmed",
    "insufficient_evidence",
)

_RESULT_KINDS = frozenset({
    "empty_list",
    "not_found",
    "error",
    "timeout",
    "permission_denied",
    "transport_error",
    "partial",
    "present",
})

_ERROR_KINDS = frozenset({"error", "timeout", "permission_denied", "transport_error"})
_EMPTY_KINDS = frozenset({"empty_list", "not_found"})
_BOOL_FIELDS = (
    "inspected_explicitly",
    "coverage_complete",
    "error_masked_as_empty",
    "source_authoritative",
)


def _verdict(name, reasons):
    return {"verdict": name, "reasons": list(reasons)}


def assess_empty_result(evidence: Any) -> dict:
    """Judge one evidence record.

    ``evidence`` is a dict with fields:

    - ``result_kind`` (str): one of ``empty_list``, ``not_found``,
      ``error``, ``timeout``, ``permission_denied``,
      ``transport_error``, ``partial``, ``present``.
    - ``inspected_explicitly`` (bool): the target location itself was
      explicitly checked (not merely absent from some list).
    - ``coverage_complete`` (bool): the search covered the whole space
      where the target could exist.
    - ``error_masked_as_empty`` (bool): an underlying error was
      swallowed and surfaced as an empty result.
    - ``source_authoritative`` (bool): the source is authoritative for
      this target.

    Returns ``{"verdict": ..., "reasons": [...]}`` where reasons are
    fixed phrases. Unknown fields are ignored and never echoed.
    A bool field that is present but not exactly ``bool`` (``0``/``1``/
    ``"true"``) is malformed and yields ``insufficient_evidence``; a
    missing bool field means "not established" and can only weaken the
    verdict, never strengthen it.
    """
    if not isinstance(evidence, dict):
        return _verdict("insufficient_evidence", ["evidence_not_dict"])
    try:
        result_kind = evidence.get("result_kind")
        raw = {name: evidence.get(name) for name in _BOOL_FIELDS}
        present_fields = {name for name in _BOOL_FIELDS if name in evidence}
    except Exception:
        return _verdict("insufficient_evidence", ["evidence_unreadable"])

    if type(result_kind) is not str or result_kind not in _RESULT_KINDS:
        return _verdict("insufficient_evidence", ["invalid_result_kind"])

    flags = {}
    for name in _BOOL_FIELDS:
        value = raw[name]
        if value is None and name not in present_fields:
            flags[name] = None  # not established
        elif type(value) is bool:
            flags[name] = value
        else:
            return _verdict("insufficient_evidence", ["invalid_bool_field"])

    masked = flags["error_masked_as_empty"]

    # An error swallowed into an empty result is never absence evidence.
    if masked is True:
        if result_kind == "present":
            return _verdict("insufficient_evidence",
                            ["error_masked_conflicts_with_present"])
        return _verdict("error_masked_as_absence", ["error_masked_as_empty"])

    if result_kind == "present":
        return _verdict("presence_confirmed", ["present_result"])

    # Permission / transport / timeout / generic errors prove nothing
    # about existence. They are not "not found".
    if result_kind in _ERROR_KINDS:
        return _verdict("insufficient_evidence", ["error_result_not_absence"])

    if result_kind == "partial":
        return _verdict("partial_coverage", ["partial_result"])

    # Remaining: empty_list / not_found. Absence is confirmed only when
    # every gate is explicitly established.
    assert result_kind in _EMPTY_KINDS
    reasons = []
    if flags["inspected_explicitly"] is not True:
        reasons.append("no_explicit_inspection")
    if flags["coverage_complete"] is not True:
        reasons.append("coverage_not_complete")
    if masked is not False:
        reasons.append("error_masking_not_ruled_out")
    if flags["source_authoritative"] is not True:
        reasons.append("source_not_authoritative")

    if not reasons:
        return _verdict("absence_confirmed",
                        ["explicit_complete_authoritative_empty_result"])
    if flags["inspected_explicitly"] is True and \
            flags["coverage_complete"] is not True:
        return _verdict("partial_coverage", reasons)
    return _verdict("absence_unproven", reasons)


def summarize(verdicts: Any) -> dict:
    """Count verdicts; unknown or malformed entries count as
    ``insufficient_evidence``. If iteration itself fails partway, the
    whole input counts as one ``insufficient_evidence`` and entries
    already read are discarded. A dict entry whose ``get`` raises also
    counts as ``insufficient_evidence``."""
    counts = {name: 0 for name in VERDICTS}
    try:
        items = list(verdicts)
    except Exception:
        counts["insufficient_evidence"] += 1
        return counts
    for item in items:
        try:
            name = item.get("verdict") if isinstance(item, dict) else item
        except Exception:
            name = None
        if type(name) is str and name in counts:
            counts[name] += 1
        else:
            counts["insufficient_evidence"] += 1
    return counts
