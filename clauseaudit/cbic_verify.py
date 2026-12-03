"""External statutory & logistics rate verifier powered by Olostep + curated Indian reference cache."""
import os
import re

REFERENCE_CACHE = [
    {
        "keywords": ("996511", "gta", "5%", "12%", "courier", "freight", "gst", "sac"),
        "title": "CBIC Notification 11/2017-CT(R) & 03/2022 — GTA Freight GST Slabs (5% vs 12%)",
        "url": "https://cbic-gst.gov.in/gst-goods-services-rates.html",
        "snippet": "Goods Transport Agency (SAC 996511) attracts 5% GST (no ITC) or 12% only if supplier explicitly exercises forward-charge option per contract.",
    },
    {
        "keywords": ("pincode", "oda", "metro", "302", "11", "40", "56", "60", "delivery"),
        "title": "India Post Pincode Directory — State Capital & Tier-1 Metro Classification",
        "url": "https://www.indiapost.gov.in/VAS/Pages/findpincode.aspx",
        "snippet": "Pin prefixes 11 (Delhi), 40 (Mumbai), 56 (Bengaluru), 60 (Chennai), 70 (Kolkata), 50 (Hyderabad), 38 (Ahmedabad), 302 (Jaipur) are core metro delivery zones.",
    },
    {
        "keywords": ("4819", "7209", "3920", "corrugated", "steel", "packaging", "hsn"),
        "title": "CBIC HSN Rate Schedule — Packaging (4819), Steel (7209) & Plastics (3920)",
        "url": "https://cbic-gst.gov.in/gst-goods-services-rates.html",
        "snippet": "Corrugated boxes (HSN 4819), CR steel sheets (HSN 7209), and industrial stretch film (HSN 3920) carry standard 18% GST.",
    },
    {
        "keywords": ("fuel", "atf", "diesel", "surcharge", "ppac"),
        "title": "PPAC India Retail Diesel & ATF Fuel Benchmark Index",
        "url": "https://ppac.gov.in/prices",
        "snippet": "Contractual fuel surcharge caps override carrier base fuel index adjustments unless bilateral contract amendment is executed.",
    },
]


def verify_external_rule(query: str, olostep_key: str | None = None, limit: int = 2) -> dict:
    """Search external statutory/pincode/fuel sources via Olostep when configured, else curated cache."""
    api_key = olostep_key or os.environ.get("OLOSTEP_API_KEY", "")
    q = (query or "").strip()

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
                cits.append({
                    "title": (getattr(link, "title", "") or "External Citation")[:120],
                    "url": getattr(link, "url", "https://cbic-gst.gov.in/"),
                    "snippet": snippet,
                    "source": "olostep",
                })
            if cits:
                return {"citations": cits, "used_olostep": True}
        except Exception:
            pass

    ql = q.lower()
    scored = []
    for item in REFERENCE_CACHE:
        score = sum(1 for kw in item["keywords"] if kw in ql)
        if score:
            scored.append((score, item))
    scored.sort(key=lambda x: -x[0])
    chosen = [it for _, it in scored[:limit]] or [REFERENCE_CACHE[0]]
    return {
        "citations": [
            {"title": it["title"], "url": it["url"], "snippet": it["snippet"], "source": "local_reference_cache"}
            for it in chosen
        ],
        "used_olostep": False,
    }
