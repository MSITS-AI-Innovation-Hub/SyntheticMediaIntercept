"""Statement-vs-media consistency check: PoC stub (Week 4).

DPS confirmed at the Oct 14 kickoff that cross-checking officer
statements against media is wanted (named examples: time, temperature,
metadata). The full NLP claim-extraction engine is explicitly Phase 2.

What Week 4 delivers is the interface, so the roadmap is visible and
the upload form already captures the fields the engine will need:
claimed time, claimed temperature / conditions, claimed device/source,
and free-text notes. This stub records those fields, checks only what
can be checked without NLP (file metadata vs claimed time, if both are
present), and marks everything else as not yet implemented. It never
invents a contradiction.
"""
from __future__ import annotations


def check(officer_context: dict, media: dict) -> dict:
    fields = {
        "claimed_time": officer_context.get("claimed_time"),
        "claimed_temperature_or_conditions": officer_context.get("claimed_conditions"),
        "claimed_device_or_source": officer_context.get("claimed_source"),
        "free_text_notes": officer_context.get("notes"),
    }
    checks = []
    if fields["claimed_time"] and media.get("duration_seconds") is not None:
        checks.append({
            "check": "metadata_time_vs_claimed_time",
            "status": "not_implemented_in_poc",
            "detail": ("Claimed time recorded; comparing it against embedded "
                       "timestamps requires the Phase 2 engine."),
        })
    return {
        "status": "stub_only",
        "recorded_fields": {k: bool(v) for k, v in fields.items()},
        "fields": fields,
        "checks": checks,
        "phase_2_note": ("Full NLP statement parsing and automated "
                         "contradiction detection are out of PoC scope."),
    }
