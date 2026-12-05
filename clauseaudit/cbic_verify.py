"""Date-aware Statutory Discovery & Provenance Reference Module (Evidence Discovery != Binding Legal Proof)."""
import hashlib
import os
import re
import threading
import time
from datetime import datetime, timezone

_CACHE_LOCK = threading.RLock()
_OLOSTEP_CACHE: dict[tuple[str, str], tuple[float, list[dict]]] = {}
_OLOSTEP_TTL_SECONDS = 900.0
ALLOWED_OL_DOMAINS = ["cbic-gst.gov.in", "pib.gov.in", "indiapost.gov.in", "ppac.gov.in"]

REFERENCE_CACHE = [
    {
        "doc_id": "CBIC-56TH-COUNCIL-2025-09-22",
        "keywords": ("996511", "gta", "5%", "18%", "12%", "freight", "gst", "sac"),
        "title": "CBIC 56th GST Council Reform (w.e.f. 2025-09-22) — GTA SAC 996511 Rates",
        "url": "https://cbic-gst.gov.in/gst-goods-services-rates.html",
        "published_date": "2025-09-18",
        "effective_from": "2025-09-22",
        "effective_to": "2099-12-31",
        "source_tier": "STATUTORY_PRIMARY",
        "jurisdiction": "India (CGST/IGST)",
        "authoritative_note": "Subject to CGST Sec. 14 Time of Supply (2-of-3 across invoice, service, payment dates).",
        "snippet": (
            "W.e.f. 22 Sept 2025, Goods Transport Agency (SAC 996511) forward-charge with ITC increased from 12% to 18%; "
            "5% without ITC / RCM remains active. Prior 12% slab is discontinued after 2025-09-22."
        ),
    },
    {
        "doc_id": "CBIC-11-2017-CTR-GTA-PRE2025",
        "keywords": ("996511", "gta", "12%", "5%", "2024", "2025", "pre-reform", "historical"),
        "title": "CBIC Notification 11/2017-CT(R) & 03/2022 — Historical GTA Slabs (< 2025-09-22)",
        "url": "https://cbic-gst.gov.in/gst-goods-services-rates.html",
        "published_date": "2022-07-13",
        "effective_from": "2022-07-18",
        "effective_to": "2025-09-21",
        "source_tier": "STATUTORY_PRIMARY",
        "jurisdiction": "India (CGST/IGST)",
        "authoritative_note": "Applicable strictly where CGST Sec. 14 Time of Supply precedes 2025-09-22.",
        "snippet": (
            "Prior to 22 Sept 2025, GTA (SAC 996511) attracted 5% (no ITC) or 12% (FCM with Annexure V ITC declaration)."
        ),
    },
    {
        "doc_id": "CBIC-HEADING-9968-COURIER",
        "keywords": ("9968", "996812", "courier", "express", "parcel", "18%"),
        "title": "CBIC Heading 9968 / SAC 996812 — Courier Services Mandatory 18% GST",
        "url": "https://cbic-gst.gov.in/gst-goods-services-rates.html",
        "published_date": "2017-06-28",
        "effective_from": "2017-07-01",
        "effective_to": "2099-12-31",
        "source_tier": "STATUTORY_PRIMARY",
        "jurisdiction": "India (CGST/IGST)",
        "authoritative_note": "Statutory Heading 9968 supersedes inconsistent contractual tax text.",
        "snippet": (
            "Courier services under SAC 996812 attract mandatory 18% GST with ITC; they cannot opt for the 5% GTA (SAC 996511) slab."
        ),
    },
    {
        "doc_id": "INDIAPOST-PIN-DISCOVERY-REF",
        "keywords": ("pincode", "oda", "metro", "302", "11", "40", "56", "60", "delivery", "bogus"),
        "title": "India Post Pincode Directory (Non-Binding Reference — Requires Contract Metro Schedule)",
        "url": "https://www.indiapost.gov.in/VAS/Pages/findpincode.aspx",
        "published_date": "2024-01-01",
        "effective_from": "2017-01-01",
        "effective_to": "2099-12-31",
        "source_tier": "POSTAL_DISCOVERY_NON_BINDING",
        "jurisdiction": "India Postal Network",
        "authoritative_note": "India Post pincode lookups alone do NOT establish courier ODA liability without approved Contract Clause 5.3 exclusions.",
        "snippet": (
            "Pin prefixes 11 (Delhi), 40 (Mumbai), 56 (Bengaluru), 60 (Chennai), 70 (Kolkata), 50 (Hyderabad), "
            "38 (Ahmedabad), 302 (Jaipur) indicate metro postal circles; legally binding only via signed contract exemption clause."
        ),
    },
    {
        "doc_id": "CBIC-HSN-PACKAGING-STEEL",
        "keywords": ("4819", "7209", "3920", "corrugated", "steel", "packaging", "hsn"),
        "title": "CBIC HSN Schedule — Corrugated (4819), CR Steel (7209) & Stretch Film (3920)",
        "url": "https://cbic-gst.gov.in/gst-goods-services-rates.html",
        "published_date": "2017-06-28",
        "effective_from": "2017-07-01",
        "effective_to": "2099-12-31",
        "source_tier": "STATUTORY_PRIMARY",
        "jurisdiction": "India (CGST/IGST)",
        "authoritative_note": "Standard 18% goods schedule rate.",
        "snippet": (
            "Corrugated cartons (HSN 4819), cold-rolled steel sheets (HSN 7209), and plastic stretch wrap (HSN 3920) attract 18% GST."
        ),
    },
    {
        "doc_id": "PPAC-RETAIL-DIESEL-CAP",
        "keywords": ("fuel", "atf", "diesel", "fuel surcharge", "ppac"),
        "title": "PPAC India Retail Diesel Benchmark vs Contractual Cap Supremacy",
        "url": "https://ppac.gov.in/prices",
        "published_date": "2026-01-01",
        "effective_from": "2020-01-01",
        "effective_to": "2099-12-31",
        "source_tier": "INDEX_DISCOVERY",
        "jurisdiction": "India (Ministry of Petroleum)",
        "authoritative_note": "External diesel index spikes cannot breach an approved contractual hard cap without written amendment.",
        "snippet": (
            "Retail diesel index movements cannot override an explicit hard surcharge cap in a signed transport agreement."
        ),
    },
]


def _with_provenance(item: dict, source_label: str) -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    chash = hashlib.sha256(f"{item.get('doc_id','')}|{item.get('snippet','')}".encode()).hexdigest()[:16]
    return {
        "doc_id": item.get("doc_id", "EXT-WEB"),
        "title": item["title"],
        "url": item["url"],
        "snippet": item["snippet"],
        "authoritative_note": item.get("authoritative_note", "Secondary evidence discovery only; verify primary source."),
        "published_date": item.get("published_date", ""),
        "effective_from": item.get("effective_from", ""),
        "effective_to": item.get("effective_to", ""),
        "retrieved_at": now,
        "jurisdiction": item.get("jurisdiction", "India"),
        "source_tier": item.get("source_tier", "WEB_SEARCH_DISCOVERY"),
        "content_hash": chash,
        "source": source_label,
    }


def _domain_source_tier(url: str) -> tuple[str, str]:
    u = (url or "").lower()
    if "indiapost.gov.in" in u:
        return "POSTAL_DISCOVERY_NON_BINDING", "India Post search snippet — non-binding without Contract Clause 5.3 exclusions."
    if "cbic-gst.gov.in" in u or "pib.gov.in" in u:
        return "STATUTORY_DISCOVERY", "Live CBIC/PIB discovery snippet — verify exact notification date & CGST Sec. 14 Time-of-Supply."
    if "ppac.gov.in" in u:
        return "INDEX_DISCOVERY", "Live PPAC index snippet — contractual caps still govern."
    return "WEB_SEARCH_DISCOVERY", "Live web discovery snippet — partner must verify legal applicability."


def verify_external_rule(
    query: str,
    olostep_key: str | None = None,
    limit: int = 2,
    invoice_date: str | None = None,
) -> dict:
    """Retrieve supporting references with provenance; discovery results never fabricate legal bindingness."""
    api_key = olostep_key or os.environ.get("OLOSTEP_API_KEY", "")
    q = (query or "").strip()
    dt = (invoice_date or "").strip()[:10]
    olostep_status = "NOT_CONFIGURED"

    if api_key and q:
        cache_key = (q.lower(), dt)
        with _CACHE_LOCK:
            cached = _OLOSTEP_CACHE.get(cache_key)
            if cached and (time.monotonic() - cached[0]) <= _OLOSTEP_TTL_SECONDS:
                return {
                    "determination": "VERIFIED_DISCOVERY",
                    "citations": cached[1][:limit],
                    "used_olostep": True,
                    "olostep_status": "LIVE_CACHE_HIT",
                }
        try:
            from olostep import Olostep

            client = Olostep(api_key=api_key)
            search = client.searches.create(
                query=f"India {q}",
                limit=max(1, min(limit, 5)),
                include_domains=ALLOWED_OL_DOMAINS,
                scrape_options={"formats": ["markdown"], "timeout": 12, "remove_css_selectors": "default"},
            )
            cits = []
            for link in getattr(search, "links", []) or []:
                is_d = isinstance(link, dict)
                md = ((link.get("markdown_content") if is_d else getattr(link, "markdown_content", None)) or "").strip()
                desc = ((link.get("description") or link.get("snippet")) if is_d else getattr(link, "snippet", None)) or ""
                title = (link.get("title") if is_d else getattr(link, "title", None)) or "External Search Discovery"
                url = (link.get("url") if is_d else getattr(link, "url", None)) or "https://cbic-gst.gov.in/"
                snippet = re.sub(r"\s+", " ", md or desc)[:240] or title
                tier, note = _domain_source_tier(url)
                cits.append(_with_provenance({
                    "doc_id": "OLOSTEP-DISCOVERY",
                    "title": str(title)[:120],
                    "url": str(url),
                    "snippet": snippet,
                    "source_tier": tier,
                    "authoritative_note": note,
                }, "olostep"))
            if cits:
                with _CACHE_LOCK:
                    _OLOSTEP_CACHE[cache_key] = (time.monotonic(), cits)
                return {
                    "determination": "VERIFIED_DISCOVERY",
                    "citations": cits[:limit],
                    "used_olostep": True,
                    "olostep_status": "LIVE_SUCCESS",
                }
            olostep_status = "LIVE_EMPTY_FALLBACK"
        except Exception as exc:
            olostep_status = f"LIVE_ERROR_FALLBACK:{type(exc).__name__}"

    ql = q.lower()
    scored = []
    for item in REFERENCE_CACHE:
        score = sum(
            1 for kw in item["keywords"]
            if re.search(rf"\b{re.escape(kw)}(?:\b|%)", ql) or (kw in ql and len(kw) >= 4 and "%" in kw)
        )
        if score <= 0:
            continue
        if dt and item.get("effective_from") and item.get("effective_to"):
            if not (item["effective_from"] <= dt <= item["effective_to"]):
                continue
        scored.append((score, item))

    scored.sort(key=lambda x: -x[0])
    if not scored:
        return {
            "determination": "UNABLE_TO_ESTABLISH",
            "citations": [],
            "used_olostep": False,
            "olostep_status": olostep_status,
            "reason": f"No authoritative statutory/postal reference matched query '{q}' for date '{dt or 'unspecified'}'.",
        }

    chosen = [it for _, it in scored[:limit]]
    return {
        "determination": "VERIFIED",
        "citations": [_with_provenance(it, "local_reference_cache") for it in chosen],
        "used_olostep": False,
        "olostep_status": olostep_status,
    }
