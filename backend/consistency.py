"""Statement-versus-media consistency check: documented prototype (Week 6).

DPS asked at the Oct 14 kickoff for officer statements to be cross-checked
against media (named examples: time, temperature, metadata). This module
checks what can be checked WITHOUT a language model:

  * claimed_time        vs the container creation_time tag (metadata)
  * claimed_source/device vs make/model/encoder/handler tags
  * free-text notes     : regex extraction of clock times and temperatures,
                          then the same time check; temperatures are recorded
                          but cannot be verified without an external weather
                          source (hook `WEATHER_PROVIDER`, not called here).

Rules that keep it honest:
  * It never says a statement is false. The strongest output is
    "metadata_differs_from_statement_review_needed".
  * Missing metadata gives "cannot_verify", not a contradiction.
  * Metadata is easy to edit or strip; agreement is not proof either.
  * The full NLP claim-extraction and contradiction engine is Phase 2.

Result statuses per check: consistent | review_needed | cannot_verify.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

TIME_TOLERANCE = timedelta(hours=1)
WEATHER_PROVIDER = None  # Phase 2 hook: callable(lat, lon, utc_time) -> temperature

_TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", re.I)
_TEMP_RE = re.compile(r"\b(-?\d{2,3})\s*(?:°|degrees?)?\s*(f|c|fahrenheit|celsius)\b", re.I)
_DEVICES = ("iphone", "apple", "samsung", "galaxy", "pixel", "google", "gopro", "axon", "motorola",
            "huawei", "sony", "canon", "nikon", "dji")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    s = str(value).strip().replace("Z", "+00:00")
    for fmt in (None, "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            d = datetime.fromisoformat(s) if fmt is None else datetime.strptime(s, fmt)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def extract_from_notes(text: str | None) -> dict:
    text = text or ""
    times = []
    for h, m, ap in _TIME_RE.findall(text):
        h = int(h)
        if ap:
            h = h % 12 + (12 if ap.lower() == "pm" else 0)
        if 0 <= h < 24 and 0 <= int(m) < 60:
            times.append(f"{h:02d}:{int(m):02d}")
    temps = [{"value": int(v), "unit": u[0].upper()} for v, u in _TEMP_RE.findall(text)]
    return {"clock_times_mentioned": times, "temperatures_mentioned": temps}


def _time_check(claimed: str | None, meta_dt: datetime | None, label: str) -> dict:
    cd = _parse_dt(claimed)
    if cd is None:
        return {"check": label, "status": "cannot_verify",
                "detail": "Claimed time was missing or not in a recognisable format."}
    if meta_dt is None:
        return {"check": label, "status": "cannot_verify",
                "detail": "The file carries no creation_time tag to compare against."}
    delta = abs(cd - meta_dt)
    if delta <= TIME_TOLERANCE:
        return {"check": label, "status": "consistent",
                "detail": f"Claimed time and metadata creation_time differ by {delta}. Metadata can be edited."}
    return {"check": label, "status": "review_needed",
            "detail": ("metadata_differs_from_statement_review_needed: claimed "
                       f"{cd.isoformat()} vs metadata {meta_dt.isoformat()} (difference {delta}). "
                       "Time zones and device clocks can explain differences; this is not a finding "
                       "that the statement is false.")}


def check(officer_context: dict, media: dict) -> dict:
    ctx = officer_context or {}
    tags = media.get("tags") or {}
    meta_dt = _parse_dt(tags.get("creation_time"))
    fields = {
        "claimed_time": ctx.get("claimed_time"),
        "claimed_temperature_or_conditions": ctx.get("claimed_conditions"),
        "claimed_device_or_source": ctx.get("claimed_source"),
        "free_text_notes": ctx.get("notes"),
    }
    extracted = extract_from_notes(ctx.get("notes"))
    checks = []
    if fields["claimed_time"]:
        checks.append(_time_check(fields["claimed_time"], meta_dt, "metadata_time_vs_claimed_time"))
    if extracted["clock_times_mentioned"] and meta_dt and not fields["claimed_time"]:
        checks.append({"check": "notes_clock_time_vs_metadata_time_of_day", "status": "cannot_verify",
                       "detail": ("Clock times were found in the notes "
                                  f"({extracted['clock_times_mentioned']}) but no date or time zone was "
                                  "stated, so they cannot be compared to the metadata timestamp.")})
    claim_dev = (fields["claimed_device_or_source"] or "").lower()
    if claim_dev:
        blob = " ".join(str(v) for v in tags.values()).lower() + " " + str(media.get("video_codec") or "")
        named = [d for d in _DEVICES if d in claim_dev]
        found = [d for d in _DEVICES if d in blob]
        if not blob.strip():
            checks.append({"check": "claimed_device_vs_metadata", "status": "cannot_verify",
                           "detail": "No device or encoder metadata present."})
        elif named and found and set(named) & set(found):
            checks.append({"check": "claimed_device_vs_metadata", "status": "consistent",
                           "detail": f"Metadata mentions {sorted(set(named) & set(found))}."})
        elif named and found:
            checks.append({"check": "claimed_device_vs_metadata", "status": "review_needed",
                           "detail": f"Statement names {named}; metadata mentions {found}. Review needed."})
        else:
            checks.append({"check": "claimed_device_vs_metadata", "status": "cannot_verify",
                           "detail": "Metadata has no recognisable device make or model to compare."})
    if fields["claimed_temperature_or_conditions"] or extracted["temperatures_mentioned"]:
        checks.append({"check": "claimed_temperature_vs_weather_record", "status": "cannot_verify",
                       "detail": ("Recorded for the examiner. Verifying temperature needs a location, a time "
                                  "and an external weather record; the hook exists (WEATHER_PROVIDER) but is "
                                  "not connected in the PoC.")})
    statuses = {c["status"] for c in checks}
    return {
        "status": "prototype_metadata_checks",
        "recorded_fields": {k: bool(v) for k, v in fields.items()},
        "fields": fields,
        "extracted_from_notes": extracted,
        "media_metadata_used": {"creation_time": tags.get("creation_time"), "tags_present": sorted(tags)},
        "checks": checks,
        "any_review_needed": "review_needed" in statuses,
        "phase_2_note": ("Full NLP statement parsing, contradiction detection and external data "
                         "sources (weather, CAD logs) are Phase 2."),
    }
