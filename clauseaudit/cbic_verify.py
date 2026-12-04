"""Date-aware Statutory & Logistics Rate Verification with Source Provenance & Applicability Checks."""
import hashlib
import os
import re
from datetime import datetime, timezone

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
        "snippet": (
            "Prior to 22 Sept 2025, GTA (SAC 996511) attracted 5% (no ITC) or 12% (FCM with ITC opted via Annexure V)."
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
        "snippet": (
            "Courier services under SAC 996812 attract mandatory 18% GST with ITC; they cannot opt for the 5% GTA (SAC 996511) slab."
        ),
    },
    {
        "doc_id": "INDIAPOST-PIN-METRO-REF",
        "keywords": ("pincode", "oda", "metro", "302", "11", "40", "56", "60", "delivery", "bogus"),
        "title": "India Post Pincode Directory + Contractual Metro Prefix Schedule",
        "url": "https://www.indiapost.gov.in/VAS/Pages/findpincode.aspx",
        "published_date": "2024-01-01",
        "effective_from": "2017-01-01",
        "effective_to": "2099-12-31",
        "source_tier": "POSTAL_AND_CONTRACT_REF",
        "jurisdiction": "India Postal Network",
        "snippet": (
            "Pin prefixes 11 (Delhi), 40 (Mumbai), 56 (Bengaluru), 60 (Chennai), 70 (Kolkata), 50 (Hyderabad), "
            "38 (Ahmedabad), 302 (Jaipur) identify Tier-1 metros; enforceable strictly alongside contracted Clause 5.3 metro exemptions."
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
        "snippet": (
            "Corrugated cartons (HSN 4819), cold-rolled steel sheets (HSN 7209), and plastic stretch wrap (HSN 3920) attract 18% standard GST."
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
        "source_tier": "INDEX_BENCHMARK",
        "jurisdiction": "India (Ministry of Petroleum)",
        "snippet": (
            "Retail diesel index fluctuations cannot breach an explicit hard cap in a signed transport contract without bilateral amendment."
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
        "published_date": item.get("published_date", ""),
        "effective_from": item.get("effective_from", ""),
        "effective_to": item.get("effective_to", ""),
        "retrieved_at": now,
        "jurisdiction": item.get("jurisdiction", "India"),
        "source_tier": item.get("source_tier", "WEB_SEARCH"),
        "content_hash": chash,
        "source": source_label,
    }


def verify_external_rule(
    query: str,
    olostep_key: str | None = None,
    limit: int = 2,
    invoice_date: str | None = None,
) -> dict:
    """Verify statutory/postal/fuel rules with explicit effective-date filtering and full provenance."""
    api_key = olostep_key or os.environ.get("OLOSTEP_API_KEY", "")
    q = (query or "").strip()
    dt = (invoice_date or "").strip()[:10]

    if api_key and q:
        try:
            from olostep import Olostep

            client = Olostep(api_key=api_key)
            search = client.searches.create(
                query=f"site:cbic-gst.gov.in OR site:indiapost.gov.in OR site:ppac.gov.in India {q}",
                limit=max(1, min(limit, 3)),
                scrape_options={"formats": ["markdown"], "timeout": 12, "remove_css_selectors": "default"},
            )
            cits = []
            for link in getattr(search, "links", []) or []:
                md = (getattr(link, "markdown_content", None) or "").strip()
                snippet = re.sub(r"\s+", " ", md)[:220] if md else (getattr(link, "title", "") or "External verification")
                cits.append(_with_provenance({
                    "doc_id": "OLOSTEP-LIVE",
                    "title": (getattr(link, "title", "") or "External Citation")[:120],
                    "url": getattr(link, "url", "https://cbic-gst.gov.in/"),
                    "snippet": snippet,
                    "source_tier": "OLOSTEP_LIVE_SEARCH",
                }, "olostep"))
            if cits:
                return {"determination": "VERIFIED", "citations": cits, "used_olostep": True}
        except Exception:
            pass

    ql = q.lower()
    scored = []
    for item in REFERENCE_CACHE:
        score = sum(
            1 for kw in item["keywords"]
            if re.search(rf"\b{re.escape(kw)}(?:\b|%)", ql) or (kw in ql and len(kw) >= 4 and "%" in kw)
        )
        if score <= 0:
            continue
        # Date-aware applicability filter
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
            "reason": f"No authoritative statutory/postal reference matched query '{q}' for date '{dt or 'unspecified'}'.",
        }

    chosen = [it for _, it in scored[:limit]]
    return {
        "determination": "VERIFIED",
        "citations": [_with_provenance(it, "local_reference_cache") for it in chosen],
        "used_olostep": False,
    }
