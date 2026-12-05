"""Build editable 5-slide ClauseAudit OOXML .pptx, HTML deck preview, storyboard, captions.srt, and 1920x1080 MP4 demo video."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRES_DIR = os.path.join(ROOT, "presentation")
SHOT_DIR = os.path.join(PRES_DIR, "screenshots")

FFMPEG_CANDIDATE = (
    shutil.which("ffmpeg")
    or r"C:\Users\Vikas\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe"
)
FFPROBE_CANDIDATE = (
    shutil.which("ffprobe")
    or r"C:\Users\Vikas\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffprobe.exe"
)

EMU_PER_INCH = 914400
SLIDE_W = 13.333 * EMU_PER_INCH  # 12192000 (16:9)
SLIDE_H = 7.5 * EMU_PER_INCH     # 6858000


def _emu(inches: float) -> int:
    return int(round(inches * EMU_PER_INCH))


def _load_font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = os.path.join(r"C:\Windows\Fonts", name)
    if os.path.exists(path):
        return ImageFont.truetype(path, size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Minimal Valid OOXML PPTX Generator (Zero external python-pptx dependency)
# ---------------------------------------------------------------------------
def _sp_rect(
    shape_id: int,
    name: str,
    x_in: float,
    y_in: float,
    w_in: float,
    h_in: float,
    fill_hex: str | None = None,
    line_hex: str | None = None,
    paragraphs: list[tuple[str, int, str, bool, str]] | None = None,
    pad_l: float = 0.14,
    pad_t: float = 0.08,
) -> str:
    """Create an editable PPTX shape with optional fill, border, and styled paragraphs.

    Each paragraph tuple: (text, font_size_pt, hex_color, bold, font_face)
    """
    fill_xml = f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>' if fill_hex else "<a:noFill/>"
    ln_xml = (
        f'<a:ln w="12700"><a:solidFill><a:srgbClr val="{line_hex}"/></a:solidFill></a:ln>'
        if line_hex
        else '<a:ln><a:noFill/></a:ln>'
    )
    paras_xml = ""
    for text, pt, color, bold, face in (paragraphs or [("", 12, "0F172A", False, "Segoe UI")]):
        b_attr = "1" if bold else "0"
        paras_xml += (
            f'<a:p><a:pPr marL="0" indent="0"><a:spcBef><a:spcPts val="300"/></a:spcBef></a:pPr>'
            f'<a:r><a:rPr lang="en-US" sz="{pt * 100}" b="{b_attr}" dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f'<a:latin typeface="{escape(face)}"/>'
            f'</a:rPr><a:t>{escape(text)}</a:t></a:r></a:p>'
        )

    return (
        f'<p:sp>'
        f'<p:nvSpPr><p:cNvPr id="{shape_id}" name="{escape(name)}"/>'
        f'<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f'<p:spPr>'
        f'<a:xfrm><a:off x="{_emu(x_in)}" y="{_emu(y_in)}"/><a:ext cx="{_emu(w_in)}" cy="{_emu(h_in)}"/></a:xfrm>'
        f'<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val 1800"/></a:avLst></a:prstGeom>'
        f'{fill_xml}{ln_xml}'
        f'</p:spPr>'
        f'<p:txBody><a:bodyPr wrap="square" lIns="{_emu(pad_l)}" rIns="{_emu(pad_l)}" tIns="{_emu(pad_t)}" bIns="{_emu(pad_t)}" anchor="t"/>'
        f'<a:lstStyle/>{paras_xml}</p:txBody>'
        f'</p:sp>'
    )


def _pic_elem(shape_id: int, name: str, rel_id: str, x_in: float, y_in: float, w_in: float, h_in: float) -> str:
    return (
        f'<p:pic>'
        f'<p:nvPicPr><p:cNvPr id="{shape_id}" name="{escape(name)}"/>'
        f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
        f'<p:blipFill><a:blip r:embed="{rel_id}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
        f'<p:spPr><a:xfrm><a:off x="{_emu(x_in)}" y="{_emu(y_in)}"/><a:ext cx="{_emu(w_in)}" cy="{_emu(h_in)}"/></a:xfrm>'
        f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        f'<a:ln w="12700"><a:solidFill><a:srgbClr val="CBD5E1"/></a:solidFill></a:ln>'
        f'</p:spPr>'
        f'</p:pic>'
    )


def _wrap_slide_xml(bg_hex: str, shapes_xml: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        f'<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg_hex}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>'
        '<p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        f'{shapes_xml}</p:spTree></p:cSld>'
        '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
        '</p:sld>'
    )


def _slide_rels_xml(images: list[tuple[str, str]]) -> str:
    rels = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
    ]
    for rid, media_name in images:
        rels.append(
            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{media_name}"/>'
        )
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(rels)
        + "</Relationships>"
    )


def build_pptx_and_html() -> dict:
    pptx_path = os.path.join(PRES_DIR, "ClauseAudit_Deck.pptx")
    html_path = os.path.join(PRES_DIR, "deck.html")

    # Define 5 institutional FinOps slides
    slides_data = []

    # Slide 1: Title & Core Thesis
    s1_shapes = "".join([
        _sp_rect(2, "TopBar", 0.0, 0.0, 13.333, 0.14, fill_hex="398F4D", pad_l=0, pad_t=0),
        _sp_rect(3, "Eyebrow", 0.65, 0.55, 5.8, 0.42, fill_hex="1D3A28", line_hex="2B5239", paragraphs=[
            ("CLAUSEAUDIT v2.1  ·  FORENSIC FINOPS ENGINE", 11, "56BA71", True, "Consolas"),
        ]),
        _sp_rect(4, "Title", 0.65, 1.15, 5.9, 1.85, paragraphs=[
            ("Compile Contracts into Rule IR Once. Audit Invoices Deterministically.", 30, "FFFFFF", True, "Georgia"),
            ("", 8, "FFFFFF", False, "Segoe UI"),
            ("Automated B2B freight and procurement billing audits anchored in schema-validated intermediate rules, Indian GST Sec. 14 logic, and 12-stage recovery tracking.", 13, "D4E2D8", False, "Segoe UI"),
        ], pad_l=0, pad_t=0),
        _sp_rect(5, "KpiCard1", 0.65, 3.35, 2.85, 1.25, fill_hex="1D3A28", line_hex="2B5239", paragraphs=[
            ("ZERO DYNAMIC EVAL/EXEC", 10, "88A491", True, "Consolas"),
            ("Rule IR 2.1", 20, "56BA71", True, "Georgia"),
            ("Schema-validated declarative rules", 11, "EAF2EC", False, "Segoe UI"),
        ]),
        _sp_rect(6, "KpiCard2", 3.7, 3.35, 2.85, 1.25, fill_hex="1D3A28", line_hex="2B5239", paragraphs=[
            ("DETERMINISTIC SYNTHETIC SPEED", 10, "88A491", True, "Consolas"),
            ("~79 ms / 1.2k", 20, "FFFFFF", True, "Georgia"),
            ("₹7,697.66 discrepancy caught", 11, "EAF2EC", False, "Segoe UI"),
        ]),
        _sp_rect(7, "FooterNote", 0.65, 6.65, 12.0, 0.5, paragraphs=[
            ("Disclosure: Live product walkthrough uses synthetic & adversarial benchmarks (0 real customer pilot invoices evaluated yet).", 11, "FBBF24", False, "Segoe UI"),
        ], pad_l=0, pad_t=0),
        _pic_elem(8, "OverviewImg", "rId2", 6.85, 0.95, 5.85, 3.3),
        _sp_rect(9, "CaptionRight", 6.85, 4.42, 5.85, 1.45, fill_hex="1D3A28", line_hex="2B5239", paragraphs=[
            ("Why Judges Trust This Architecture", 12, "56BA71", True, "Segoe UI"),
            ("• Missing annexures or OCR defects pause in PENDING_APPROVAL", 11, "EAF2EC", False, "Segoe UI"),
            ("• Commercial pricing separated strictly from statutory CBIC GST", 11, "EAF2EC", False, "Segoe UI"),
            ("• Credit Note Issued tracked separately from Cash Realized Benefit", 11, "EAF2EC", False, "Segoe UI"),
        ]),
    ])
    slides_data.append(("142D1E", s1_shapes, [("rId2", "01_overview.png")]))

    # Slide 2: Problem & Findings Evidence
    s2_shapes = "".join([
        _sp_rect(2, "Header2", 0.6, 0.4, 12.1, 1.0, paragraphs=[
            ("01 · PROBLEM & PROMPT-WRAPPER FAILURE MODES", 10, "2E7B40", True, "Consolas"),
            ("Why Unchecked AI Contract Audits Create Financial Liability", 24, "142D1E", True, "Georgia"),
        ], pad_l=0, pad_t=0),
        _sp_rect(3, "ProbCol", 0.6, 1.55, 5.7, 2.55, fill_hex="FFFFFF", line_hex="D4E2D8", paragraphs=[
            ("Silent Billing Leakage in 3PL & Supply Chains", 13, "142D1E", True, "Segoe UI"),
            ("• Volumetric divisor inflation (4000 vs contracted 5000)", 11, "264331", False, "Segoe UI"),
            ("• Bogus ODA charges on exempt metro pincodes", 11, "264331", False, "Segoe UI"),
            ("• Uncapped fuel surcharges, RTO/COD leakage & duplicate AWBs", 11, "264331", False, "Segoe UI"),
            ("• Misclassified Courier (SAC 996812 18%) vs GTA (SAC 996511 5%/RCM)", 11, "264331", False, "Segoe UI"),
        ]),
        _sp_rect(4, "FailCol", 0.6, 4.3, 5.7, 2.55, fill_hex="FEF2F2", line_hex="FECACA", paragraphs=[
            ("Why Naive LLM Auditing Breaks in Production", 13, "991B1B", True, "Segoe UI"),
            ("• LLMs hallucinate missing rates instead of treating them as None", 11, "7F1D1D", False, "Segoe UI"),
            ("• Missing Annexure II or equal-precedence conflicts get guessed silently", 11, "7F1D1D", False, "Segoe UI"),
            ("• Prompt-injection inside vendor PDFs can hijack LLM code generation", 11, "7F1D1D", False, "Segoe UI"),
            ("• India Post pincodes mistaken for legal proof rather than non-binding", 11, "7F1D1D", False, "Segoe UI"),
        ]),
        _pic_elem(5, "FindingsImg", "rId2", 6.55, 1.55, 6.2, 3.5),
        _sp_rect(6, "EvidenceNote", 6.55, 5.25, 6.2, 1.6, fill_hex="FFFFFF", line_hex="D4E2D8", paragraphs=[
            ("Forensic Line-Level Evidence Workbench", 12, "142D1E", True, "Segoe UI"),
            ("• Every claim separates Commercial Rate Overcharge vs Statutory GST Mismatch.", 11, "264331", False, "Segoe UI"),
            ("• Verbatim contract quote + page number + dated CBIC provenance attached.", 11, "264331", False, "Segoe UI"),
            ("• Ambiguous/indeterminate items abstain cleanly as UNABLE_TO_ESTABLISH.", 11, "B45309", True, "Segoe UI"),
        ]),
    ])
    slides_data.append(("F5F8F6", s2_shapes, [("rId2", "04_findings.png")]))

    # Slide 3: Core Architecture (Rule IR + Sec. 14 GST)
    s3_shapes = "".join([
        _sp_rect(2, "Header3", 0.6, 0.4, 12.1, 1.0, paragraphs=[
            ("02 · ARCHITECTURE & SAFETY GATES", 10, "2E7B40", True, "Consolas"),
            ("Schema-Validated Rule IR + CGST Section 14 Tax Isolation", 24, "142D1E", True, "Georgia"),
        ], pad_l=0, pad_t=0),
        _sp_rect(3, "PipelineFlow", 0.6, 1.45, 12.1, 0.85, fill_hex="142D1E", line_hex="1D3A28", paragraphs=[
            ("1. PDF Intake + Injection Scan   →   2. Rule IR Extraction (JSON Schema)   →   3. Human Ambiguity Gate   →   4. Zero-exec() Decimal Auditor   →   5. CBIC Sec. 14 + 12-Stage Ledger", 12, "FFFFFF", True, "Segoe UI"),
            ("Contracted rates stay None when omitted; explicit 'Nil'/'waived' stays 0.0; addendum precedence overrides base contract cleanly.", 11, "88A491", False, "Segoe UI"),
        ]),
        _pic_elem(4, "RulebookImg", "rId2", 0.6, 2.55, 7.2, 4.05),
        _sp_rect(5, "GstBox", 8.05, 2.55, 4.65, 2.15, fill_hex="FFFFFF", line_hex="D4E2D8", paragraphs=[
            ("Indian GST & Time-of-Supply Engine", 13, "142D1E", True, "Segoe UI"),
            ("• SAC 996511 (GTA): separates FCM w/o ITC (5%), FCM w/ ITC (18%), RCM (0% vendor invoice).", 11, "264331", False, "Segoe UI"),
            ("• SAC 996812 (Courier): enforces statutory 18% override over erroneous 5% text.", 11, "264331", False, "Segoe UI"),
            ("• Sept 22, 2025 boundary: CGST Sec. 14 2-of-3 check abstains when service/payment dates lack.", 11, "264331", False, "Segoe UI"),
        ]),
        _sp_rect(6, "SecBox", 8.05, 4.88, 4.65, 1.72, fill_hex="EDF7F0", line_hex="AFDDBB", paragraphs=[
            ("Pre-Execution Invariant Gate (10/10 Checks)", 12, "184924", True, "Segoe UI"),
            ("• Monotonic zone slabs & bounded caps", 11, "216131", False, "Segoe UI"),
            ("• Strict approval states (AUTO_VERIFIED / APPROVED / REJECTED)", 11, "216131", False, "Segoe UI"),
            ("• India Post & Web Discovery tagged NON_BINDING", 11, "216131", False, "Segoe UI"),
        ]),
    ])
    slides_data.append(("F5F8F6", s3_shapes, [("rId2", "05_rulebook.png")]))

    # Slide 4: 12-Stage Recovery Ledger & Security Posture
    s4_shapes = "".join([
        _sp_rect(2, "Header4", 0.6, 0.4, 12.1, 1.0, paragraphs=[
            ("03 · FINOPS RECOVERY LIFECYCLE & HARDENED BOUNDARIES", 10, "2E7B40", True, "Consolas"),
            ("12-Stage Append-Only Recovery Ledger & Multi-Tenant Security", 24, "142D1E", True, "Georgia"),
        ], pad_l=0, pad_t=0),
        _pic_elem(3, "RecoveryImg", "rId2", 0.6, 1.5, 7.35, 4.15),
        _sp_rect(4, "LedgerFacts", 0.6, 5.8, 7.35, 1.15, fill_hex="FFFFFF", line_hex="D4E2D8", paragraphs=[
            ("Financial Discipline: Never Confuse Paper Credit Notes with Cash Benefit", 12, "142D1E", True, "Segoe UI"),
            ("Decimal append-only SQLite events enforce overpayment caps, partial CN utilization tranches, idempotent references, reversals, and fee recognition strictly on realized benefit.", 11, "264331", False, "Segoe UI"),
        ]),
        _sp_rect(5, "SecurityCol", 8.2, 1.5, 4.5, 5.45, fill_hex="142D1E", line_hex="1D3A28", paragraphs=[
            ("Verified Production-Grade Controls", 14, "56BA71", True, "Segoe UI"),
            ("", 6, "FFFFFF", False, "Segoe UI"),
            ("• Auth & Tenant Isolation", 12, "FFFFFF", True, "Segoe UI"),
            ("  Optional bearer/API-token + per-tenant HTTP 403 cross-client blocking.", 11, "D4E2D8", False, "Segoe UI"),
            ("• SQLite WAL + BEGIN IMMEDIATE", 12, "FFFFFF", True, "Segoe UI"),
            ("  Atomic UNIQUE(client_id, idempotency_key) upload safety.", 11, "D4E2D8", False, "Segoe UI"),
            ("• Webhook SSRF Prevention", 12, "FFFFFF", True, "Segoe UI"),
            ("  HTTPS public hosts only; blocks loopback, RFC1918 & metadata IPs.", 11, "D4E2D8", False, "Segoe UI"),
            ("• Bounded Untrusted Input", 12, "FFFFFF", True, "Segoe UI"),
            ("  10 MB max, 50 PDF pages, 25k CSV rows, formula-escaped .xlsx.", 11, "D4E2D8", False, "Segoe UI"),
            ("• MCP Containment", 12, "FFFFFF", True, "Segoe UI"),
            ("  ALLOWED_PACKS + os.path.realpath path traversal guard.", 11, "D4E2D8", False, "Segoe UI"),
        ]),
    ])
    slides_data.append(("F5F8F6", s4_shapes, [("rId2", "06_recovery.png")]))

    # Slide 5: Honest Evaluation Benchmarks & Next Step
    s5_shapes = "".join([
        _sp_rect(2, "Header5", 0.6, 0.4, 12.1, 1.0, paragraphs=[
            ("04 · HONEST BENCHMARKS & PILOT ROADMAP", 10, "2E7B40", True, "Consolas"),
            ("Transparent Multi-Tier Evaluation & Design-Partner Readiness", 24, "142D1E", True, "Georgia"),
        ], pad_l=0, pad_t=0),
        _pic_elem(3, "ReportsImg", "rId2", 0.6, 1.5, 7.6, 4.25),
        _sp_rect(4, "EvalStats", 8.45, 1.5, 4.25, 2.55, fill_hex="FFFFFF", line_hex="D4E2D8", paragraphs=[
            ("5 Evaluation Suites (Zero Unverified Claims)", 12, "142D1E", True, "Segoe UI"),
            ("• freight_pack: 1,206 rows · 100% Prec/Rec · 0 FP", 11, "264331", False, "Segoe UI"),
            ("• supply_pack: 300 rows · 100% Prec/Rec · 0 FP", 11, "264331", False, "Segoe UI"),
            ("• heldout_10_months: 10,050 rows · ~71 ms/1k", 11, "264331", False, "Segoe UI"),
            ("• scripted_paraphrases: 250 rows · 10 Sec.14 abstains", 11, "264331", False, "Segoe UI"),
            ("• adversarial_edge: 40 rows · Inj/OCR blocked", 11, "264331", False, "Segoe UI"),
        ]),
        _sp_rect(5, "HonestBox", 8.45, 4.25, 4.25, 1.5, fill_hex="FFFBEB", line_hex="FCD34D", paragraphs=[
            ("Real-World Pilot Status: 0 Live Invoices", 12, "92400E", True, "Segoe UI"),
            ("All accuracy metrics today come from synthetic & adversarial suites. Live Tally/SAP sync is NOT wired yet (5-sheet .xlsx + n8n template ready).", 11, "78350F", False, "Segoe UI"),
        ]),
        _sp_rect(6, "NextStepBanner", 0.6, 5.95, 12.1, 1.0, fill_hex="142D1E", line_hex="398F4D", paragraphs=[
            ("Immediate Next Step: 3-Month Shadowed Pilot with 1–3 Indian D2C / 3PL Finance Teams", 14, "56BA71", True, "Georgia"),
            ("Run real PDF contracts (including messy scans) + monthly AWB CSVs alongside client CAs to verify actual recovery yield before full ERP integration.", 12, "EAF2EC", False, "Segoe UI"),
        ]),
    ])
    slides_data.append(("F5F8F6", s5_shapes, [("rId2", "07_reports.png")]))

    # Write PPTX OOXML zip archive cleanly
    media_files = sorted({img for _, _, imgs in slides_data for _, img in imgs})

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Default Extension="png" ContentType="image/png"/>'
        '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
        '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
        '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
        '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
        + "".join(
            f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            for i in range(1, len(slides_data) + 1)
        )
        + "</Types>"
    )

    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        "</Relationships>"
    )

    pres_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" saveSubsetFonts="1">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        '<p:sldIdLst>'
        + "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 2}"/>' for i in range(1, len(slides_data) + 1))
        + "</p:sldIdLst>"
        f'<p:sldSz cx="{int(SLIDE_W)}" cy="{int(SLIDE_H)}"/>'
        '<p:notesSz cx="6858000" cy="9144000"/>'
        "</p:presentation>"
    )

    pres_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>'
        + "".join(
            f'<Relationship Id="rId{i + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
            for i in range(1, len(slides_data) + 1)
        )
        + "</Relationships>"
    )

    slide_master = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
        "</p:sldMaster>"
    )
    slide_master_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        "</Relationships>"
    )

    slide_layout = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
        '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>'
        "<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>"
        "</p:sldLayout>"
    )
    slide_layout_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        "</Relationships>"
    )

    theme_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="ClauseAuditFinOps">'
        '<a:themeElements>'
        '<a:clrScheme name="FinOps">'
        '<a:dk1><a:srgbClr val="142D1E"/></a:dk1><a:lt1><a:srgbClr val="F5F8F6"/></a:lt1>'
        '<a:dk2><a:srgbClr val="1D3A28"/></a:dk2><a:lt2><a:srgbClr val="EAF2EC"/></a:lt2>'
        '<a:accent1><a:srgbClr val="398F4D"/></a:accent1><a:accent2><a:srgbClr val="D97706"/></a:accent2>'
        '<a:accent3><a:srgbClr val="B91C1C"/></a:accent3><a:accent4><a:srgbClr val="3A5644"/></a:accent4>'
        '<a:accent5><a:srgbClr val="2E7B40"/></a:accent5><a:accent6><a:srgbClr val="516E5B"/></a:accent6>'
        '<a:hlink><a:srgbClr val="398F4D"/></a:hlink><a:folHlink><a:srgbClr val="216131"/></a:folHlink>'
        '</a:clrScheme>'
        '<a:fontScheme name="FinOpsFonts"><a:majorFont><a:latin typeface="Georgia"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
        '<a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
        '<a:fmtScheme name="Simple"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
        '</a:themeElements></a:theme>'
    )

    xml_entries = {
        "[Content_Types].xml": content_types,
        "_rels/.rels": root_rels,
        "ppt/presentation.xml": pres_xml,
        "ppt/_rels/presentation.xml.rels": pres_rels,
        "ppt/slideMasters/slideMaster1.xml": slide_master,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": slide_master_rels,
        "ppt/slideLayouts/slideLayout1.xml": slide_layout,
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": slide_layout_rels,
        "ppt/theme/theme1.xml": theme_xml,
    }
    for idx, (bg, shapes, imgs) in enumerate(slides_data, start=1):
        xml_entries[f"ppt/slides/slide{idx}.xml"] = _wrap_slide_xml(bg, shapes)
        xml_entries[f"ppt/slides/_rels/slide{idx}.xml.rels"] = _slide_rels_xml(imgs)

    # Validate every XML document strictly before writing ZIP
    for path_in_zip, raw_xml in xml_entries.items():
        ET.fromstring(raw_xml.encode("utf-8"))

    with zipfile.ZipFile(pptx_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path_in_zip, raw_xml in xml_entries.items():
            zf.writestr(path_in_zip, raw_xml.encode("utf-8"))
        for fname in media_files:
            zf.write(os.path.join(SHOT_DIR, fname), f"ppt/media/{fname}")

    # Clean standalone HTML slide deck source referencing local PNG screenshots
    html_doc = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>ClauseAudit v2.1 — Hackathon Deck</title>
<style>
  body { margin: 0; font-family: "Segoe UI", system-ui, sans-serif; background: #142D1E; color: #142D1E; }
  .wrap { max-width: 1220px; margin: 0 auto; padding: 32px 20px 64px; display: flex; flex-direction: column; gap: 36px; }
  .slide { aspect-ratio: 16 / 9; border-radius: 12px; padding: 38px 44px; box-sizing: border-box; box-shadow: 0 20px 45px rgba(0,0,0,0.45); display: flex; flex-direction: column; justify-content: space-between; overflow: hidden; }
  .dark { background: #142D1E; color: #F5F8F6; border-top: 8px solid #398F4D; }
  .light { background: #F5F8F6; color: #142D1E; border: 1px solid #D4E2D8; }
  .eyebrow { font-family: Consolas, monospace; font-size: 12px; letter-spacing: 0.08em; color: #2E7B40; text-transform: uppercase; font-weight: 700; }
  .dark .eyebrow { color: #56BA71; }
  h1, h2 { font-family: Georgia, serif; margin: 6px 0 12px; font-weight: 500; line-height: 1.15; }
  h1 { font-size: 34px; } h2 { font-size: 28px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1.12fr; gap: 28px; align-items: start; flex: 1; margin-top: 10px; }
  .card { background: #ffffff; border: 1px solid #D4E2D8; border-radius: 8px; padding: 14px 18px; margin-bottom: 14px; font-size: 14px; line-height: 1.45; }
  .dark .card { background: #1D3A28; border-color: #2B5239; color: #EAF2EC; }
  .danger { background: #fef2f2; border-color: #fecaca; color: #7f1d1d; }
  .warn { background: #fffbeb; border-color: #fcd34d; color: #78350f; }
  .shot { width: 100%; border-radius: 8px; border: 1px solid #D4E2D8; object-fit: cover; }
  .flow { background: #142D1E; color: #fff; padding: 12px 18px; border-radius: 8px; font-size: 13px; margin: 10px 0 16px; }
  .foot { font-size: 12px; color: #516E5B; display: flex; justify-content: space-between; }
  .dark .foot { color: #fbbf24; }
  @media print { .wrap { padding: 0; gap: 0; } .slide { page-break-after: always; border-radius: 0; } }
</style>
</head>
<body>
<div class="wrap">
  <section class="slide dark">
    <div>
      <div class="eyebrow">ClauseAudit v2.1 · Forensic FinOps Engine</div>
      <div class="grid2">
        <div>
          <h1>Compile Contracts into Rule IR Once. Audit Invoices Deterministically.</h1>
          <p style="color:#cbd5e1;font-size:15px;line-height:1.5;">Automated B2B freight and procurement billing audits anchored in schema-validated intermediate rules, Indian GST Sec. 14 logic, and 12-stage recovery tracking.</p>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-top:20px;">
            <div class="card"><div class="eyebrow">Zero eval/exec</div><strong style="font-size:22px;font-family:Georgia">Rule IR 2.1</strong><div>Schema-validated declarative rules</div></div>
            <div class="card"><div class="eyebrow">Synthetic Speed</div><strong style="font-size:22px;font-family:Georgia">~79 ms / 1.2k</strong><div>₹7,697.66 discrepancy caught</div></div>
          </div>
        </div>
        <div>
          <img class="shot" src="screenshots/01_overview.png" alt="ClauseAudit Overview" />
          <div class="card" style="margin-top:12px;">
            <strong>Why Judges Trust This Architecture</strong><br/>
            • Missing annexures or OCR defects pause in PENDING_APPROVAL<br/>
            • Commercial pricing separated from statutory CBIC GST<br/>
            • Credit Note Issued separated from Cash Realized Benefit
          </div>
        </div>
      </div>
    </div>
    <div class="foot"><span>Disclosure: Synthetic & adversarial evaluation suites only (0 real customer pilot invoices yet).</span><span>Slide 1 / 5</span></div>
  </section>

  <section class="slide light">
    <div>
      <div class="eyebrow">01 · Problem & Failure Modes</div>
      <h2>Why Unchecked AI Contract Audits Create Financial Liability</h2>
      <div class="grid2">
        <div>
          <div class="card"><strong>Silent Billing Leakage in 3PL & Supply Chains</strong><br/>• Volumetric divisor drift (4000 vs contracted 5000)<br/>• Bogus ODA fees on exempt metro pincodes<br/>• Uncapped fuel surcharges, RTO/COD leakage & duplicate AWBs<br/>• Courier (SAC 996812 18%) vs GTA (SAC 996511 5%/RCM) mismatch</div>
          <div class="card danger"><strong>Why Naive LLM Auditing Breaks</strong><br/>• Missing rates & annexures get fabricated instead of None<br/>• Equal-precedence conflicts guessed silently<br/>• Prompt injections inside vendor PDFs can hijack LLM code<br/>• India Post pincodes mistaken for statutory ODA proof</div>
        </div>
        <div>
          <img class="shot" src="screenshots/04_findings.png" alt="Findings & Evidence Workbench" />
          <div class="card" style="margin-top:12px;"><strong>Forensic Evidence Workbench:</strong> Commercial Error vs Statutory GST Tax Mismatch + Clause/Page quote + <code>UNABLE_TO_ESTABLISH</code> abstention on indeterminate rules.</div>
        </div>
      </div>
    </div>
    <div class="foot"><span>ClauseAudit v2.1 FinOps Desk</span><span>Slide 2 / 5</span></div>
  </section>

  <section class="slide light">
    <div>
      <div class="eyebrow">02 · Core Architecture & Safety Gates</div>
      <h2>Schema-Validated Rule IR + CGST Section 14 Tax Isolation</h2>
      <div class="flow"><strong>1. PDF Intake + Injection Scan</strong> → <strong>2. Rule IR Schema</strong> → <strong>3. Human Ambiguity Gate</strong> → <strong>4. Zero-exec() Decimal Auditor</strong> → <strong>5. Sec. 14 GST + Recovery Ledger</strong></div>
      <div class="grid2" style="grid-template-columns:1.25fr 1fr;">
        <img class="shot" src="screenshots/05_rulebook.png" alt="Compiled Rulebook & Invariants" />
        <div>
          <div class="card"><strong>Indian GST & Sec. 14 Time-of-Supply</strong><br/>• SAC 996511 separates FCM w/o ITC (5%), FCM w/ ITC (18%) & RCM (0%)<br/>• SAC 996812 courier enforces mandatory 18% override<br/>• Sept 22, 2025 transition requires 2-of-3 dates or cleanly abstains</div>
          <div class="card" style="background:#ecfdf5;border-color:#a7f3d0;color:#065f46;"><strong>Pre-Execution Invariant Gate (10/10)</strong><br/>Monotonic zones, bounded caps, zero <code>exec()</code>, strict approval states, non-binding postal discovery tagging.</div>
        </div>
      </div>
    </div>
    <div class="foot"><span>ClauseAudit v2.1 FinOps Desk</span><span>Slide 3 / 5</span></div>
  </section>

  <section class="slide light">
    <div>
      <div class="eyebrow">03 · Recovery Lifecycle & Security Posture</div>
      <h2>12-Stage Append-Only Recovery Ledger & Multi-Tenant Security</h2>
      <div class="grid2" style="grid-template-columns:1.25fr 1fr;">
        <div>
          <img class="shot" src="screenshots/06_recovery.png" alt="12-Stage Recovery Ledger" />
          <div class="card" style="margin-top:10px;"><strong>Paper CN ≠ Cash Benefit:</strong> Partial CNs, idempotent settlement refs, balance caps, reversals, and realized-only contingency fees enforced in SQLite.</div>
        </div>
        <div class="card" style="background:#0f172a;color:#e2e8f0;height:100%;">
          <strong style="color:#34d399;font-size:16px;">Verified Hardened Controls</strong><br/><br/>
          • <strong>Auth & Tenant Isolation:</strong> Optional bearer/API token + per-tenant HTTP 403 boundary.<br/><br/>
          • <strong>WAL + BEGIN IMMEDIATE:</strong> Atomic <code>UNIQUE(client_id, idempotency_key)</code> upload safety.<br/><br/>
          • <strong>SSRF Webhooks:</strong> HTTPS public hosts only; loopback/RFC1918/metadata blocked.<br/><br/>
          • <strong>Input Bounds:</strong> 10 MB / 50 PDF pages / 25k CSV rows / formula-escaped <code>.xlsx</code>.<br/><br/>
          • <strong>MCP Guard:</strong> <code>ALLOWED_PACKS</code> + realpath traversal check.
        </div>
      </div>
    </div>
    <div class="foot"><span>ClauseAudit v2.1 FinOps Desk</span><span>Slide 4 / 5</span></div>
  </section>

  <section class="slide light">
    <div>
      <div class="eyebrow">04 · Honest Benchmarks & Pilot Next Step</div>
      <h2>Transparent Multi-Tier Evaluation & Design-Partner Readiness</h2>
      <div class="grid2" style="grid-template-columns:1.35fr 1fr;">
        <img class="shot" src="screenshots/07_reports.png" alt="Benchmark Disclosure" />
        <div>
          <div class="card"><strong>5 Transparent Evaluation Suites</strong><br/>• freight_pack: 1,206 rows · 100% Prec/Rec · 0 FP<br/>• supply_pack: 300 rows · 100% Prec/Rec · 0 FP<br/>• heldout_10_months: 10,050 rows · ~71 ms/1k<br/>• scripted_paraphrases: 250 rows · 10 Sec.14 abstains<br/>• adversarial_edge: 40 rows · Inj/OCR blocked</div>
          <div class="card warn"><strong>Real Pilot: 0 Invoices Evaluated</strong><br/>All accuracy metrics today come from synthetic & adversarial suites. Live bi-directional Tally/SAP ERP sync is NOT wired yet.</div>
        </div>
      </div>
      <div class="flow" style="border:1px solid #059669;margin-top:8px;"><strong style="color:#34d399;">Next Step: 3-Month Shadowed Pilot</strong> — Evaluate messy scanned vendor PDFs & live monthly invoices with 1–3 D2C/3PL finance teams and client CAs.</div>
    </div>
    <div class="foot"><span>ClauseAudit v2.1 FinOps Desk</span><span>Slide 5 / 5</span></div>
  </section>
</div>
</body>
</html>
"""
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_doc)

    return {"pptx_path": pptx_path, "html_path": html_path, "slides": len(slides_data), "media": media_files}


# ---------------------------------------------------------------------------
# 1920x1080 MP4 Product Demo Video + SRT Captions + Storyboard Generator
# ---------------------------------------------------------------------------
def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), cand, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _render_title_slate(out_path: str, heading: str, sub: str, badge: str, bullets: list[str]):
    img = Image.new("RGB", (1920, 1080), "#142D1E")
    draw = ImageDraw.Draw(img)
    f_eyebrow = _load_font("consolab.ttf", 26)
    f_title = _load_font("georgiab.ttf", 68)
    f_sub = _load_font("segoeui.ttf", 32)
    f_bullet = _load_font("segoeui.ttf", 28)

    # Top mint-leaf accent rule
    draw.rectangle([0, 0, 1920, 12], fill="#398F4D")
    # Badge pill
    draw.rounded_rectangle([140, 130, 880, 194], radius=8, fill="#1D3A28", outline="#2B5239", width=2)
    draw.text((168, 148), badge, font=f_eyebrow, fill="#56BA71")

    y = 245
    for line in _wrap_text(draw, heading, f_title, 1600):
        draw.text((140, y), line, font=f_title, fill="#FFFFFF")
        y += 84

    y += 18
    for line in _wrap_text(draw, sub, f_sub, 1520):
        draw.text((140, y), line, font=f_sub, fill="#D4E2D8")
        y += 44

    y += 42
    for idx_b, b in enumerate(bullets, start=1):
        draw.rounded_rectangle([140, y, 1740, y + 68], radius=8, fill="#1D3A28", outline="#2B5239", width=1)
        draw.rounded_rectangle([162, y + 16, 212, y + 52], radius=6, fill="#398F4D")
        draw.text((175, y + 20), f"{idx_b:02d}", font=f_eyebrow, fill="#FFFFFF")
        draw.text((234, y + 18), b, font=f_bullet, fill="#EAF2EC")
        y += 88

    img.save(out_path, "PNG")


def _render_ui_frame(src_png: str, out_path: str, tag: str, caption: str):
    canvas = Image.new("RGB", (1920, 1080), "#142D1E")
    shot = Image.open(src_png).convert("RGB")
    # Fit inside 1920x952 at top cleanly while reserving bottom 128px lower-third caption bar
    target_w, target_h = 1920, 952
    shot_resized = shot.resize((target_w, target_h), Image.Resampling.LANCZOS)
    canvas.paste(shot_resized, (0, 0))

    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 952, 1920, 1080], fill="#142D1E")
    draw.rectangle([0, 952, 1920, 956], fill="#398F4D")

    f_tag = _load_font("consolab.ttf", 22)
    f_cap = _load_font("segoeuib.ttf", 28)

    tag_w = max(230, draw.textbbox((0, 0), tag, font=f_tag)[2] + 44)
    draw.rounded_rectangle([48, 984, 48 + tag_w, 1044], radius=6, fill="#398F4D")
    draw.text((70, 1001), tag, font=f_tag, fill="#FFFFFF")

    cap_x = 48 + tag_w + 28
    cap_lines = _wrap_text(draw, caption, f_cap, 1872 - cap_x)
    cap_y = 998 if len(cap_lines) == 1 else 980
    for cl in cap_lines[:2]:
        draw.text((cap_x, cap_y), cl, font=f_cap, fill="#F5F8F6")
        cap_y += 36
    canvas.save(out_path, "PNG")


def _fmt_srt_ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    hh = ms // 3600000
    mm = (ms % 3600000) // 60000
    ss = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{rem:03d}"


def build_demo_video_and_docs() -> dict:
    scenes = [
        {
            "id": "scene_01_title",
            "duration": 6.0,
            "kind": "slate",
            "tag": "INTRO",
            "heading": "ClauseAudit v2.1 — Deterministic Contract-to-IR Billing Auditor",
            "sub": "Compile commercial contracts into schema-validated Rule IR once, then audit 1,000+ monthly invoices with Decimal math.",
            "badge": "HOMINGO EDITION 01  ·  FORENSIC FINOPS",
            "bullets": [
                "Zero dynamic eval() or exec() - restricted declarative Rule IR 2.1",
                "Ambiguous or missing clauses pause safely as PENDING_APPROVAL / ABSTAIN",
                "12-Stage Append-Only Recovery Ledger separates CN Issued vs Cash Realized",
            ],
            "caption": "ClauseAudit compiles signed vendor contracts into schema-validated Rule IR once, then runs deterministic billing audits.",
        },
        {
            "id": "scene_02_overview",
            "duration": 8.0,
            "kind": "ui",
            "src": "01_overview.png",
            "tag": "01 · OVERVIEW",
            "caption": "Synthetic Demo: ₹2,60,055.93 audited across 1,206 consignments · 114 flagged (₹7,697.66) · 0 abstentions",
        },
        {
            "id": "scene_03_tour",
            "duration": 6.5,
            "kind": "ui",
            "src": "02_guided_tour.png",
            "tag": "02 · GUIDED TOUR",
            "caption": "In-app 9-step Guided Demo Mode — isolated strictly via DEMO MODE · SYNTHETIC DATA banner",
        },
        {
            "id": "scene_04_workspace",
            "duration": 7.5,
            "kind": "ui",
            "src": "03_workspace.png",
            "tag": "03 · INTAKE & RESET",
            "caption": "Upload guardrails (10 MB, 50 PDF pages, 25k CSV rows), isolated demo reset & separated run history",
        },
        {
            "id": "scene_05_rulebook",
            "duration": 10.5,
            "kind": "ui",
            "src": "05_rulebook.png",
            "tag": "04 · RULE IR & GATE",
            "caption": "6 Rule IR nodes pass 10/10 verification invariants; missing annexures or OCR defects block in PENDING_APPROVAL",
        },
        {
            "id": "scene_06_findings",
            "duration": 10.5,
            "kind": "ui",
            "src": "04_findings.png",
            "tag": "05 · EVIDENCE",
            "caption": "Commercial drift split cleanly from CBIC GST Sec. 14 tax errors, pinned to verbatim Clause & Page quotes",
        },
        {
            "id": "scene_07_recovery",
            "duration": 11.5,
            "kind": "ui",
            "src": "06_recovery.png",
            "tag": "06 · LEDGER",
            "caption": "12-Stage Ledger: CN_ISSUED (₹3,000) separated from CN_UTILIZED (₹1,500) — earned fee only on realized benefit",
        },
        {
            "id": "scene_08_reports",
            "duration": 8.5,
            "kind": "ui",
            "src": "07_reports.png",
            "tag": "07 · BENCHMARKS",
            "caption": "5 transparent synthetic & adversarial suites (100% precision) + explicit disclosure: 0 real pilot invoices yet",
        },
        {
            "id": "scene_09_closing",
            "duration": 8.0,
            "kind": "slate",
            "tag": "CLOSING",
            "heading": "Ready for Controlled D2C / 3PL Finance Design-Partner Pilots",
            "sub": "Security-hardened core engine built honestly for Indian commercial contracts, GST compliance, and CA workflows.",
            "badge": "SECURITY & PILOT READINESS",
            "bullets": [
                "Multi-tenant HTTP 403 isolation, SSRF-guarded webhooks & escaped .xlsx exports",
                "OpenAPI REST endpoints + stdio MCP server + importable n8n webhook template",
                "Next Step: 3-month shadowed pilot on real vendor MSAs with client CAs",
            ],
            "caption": "Security-hardened and ready for a 3-month shadowed design-partner pilot with client CAs.",
        },
    ]

    mp4_path = os.path.join(PRES_DIR, "clauseaudit_demo.mp4")
    srt_path = os.path.join(PRES_DIR, "captions.srt")
    shots_path = os.path.join(PRES_DIR, "shots.json")
    storyboard_path = os.path.join(PRES_DIR, "STORYBOARD.md")

    tmp_dir = tempfile.mkdtemp(prefix="ca_video_")
    try:
        clip_paths = []
        srt_lines = []
        sb_lines = [
            "# ClauseAudit v2.1 — Video Storyboard & Shot List\n",
            f"- Output Resolution: `1920x1080` (`16:9`), `30 fps`, H.264 (`libx264`, `yuv420p`)\n",
            f"- Total Duration: `{sum(s['duration'] for s in scenes):.1f} seconds`\n\n",
            "| Shot | Timecode | Duration | Visual Source | Narration / Caption |\n",
            "|---|---|---:|---|---|\n",
        ]

        t_cur = 0.0
        shots_manifest = []
        for idx, sc in enumerate(scenes, start=1):
            t_start = t_cur
            t_end = t_cur + sc["duration"]
            t_cur = t_end

            png_path = os.path.join(tmp_dir, f"frame_{idx:02d}.png")
            clip_path = os.path.join(tmp_dir, f"clip_{idx:02d}.mp4")
            if sc["kind"] == "slate":
                _render_title_slate(png_path, sc["heading"], sc["sub"], sc["badge"], sc["bullets"])
                src_label = f"Rendered Slate ({sc['tag']})"
            else:
                _render_ui_frame(os.path.join(SHOT_DIR, sc["src"]), png_path, sc["tag"], sc["caption"])
                src_label = f"screenshots/{sc['src']}"

            dur = sc["duration"]
            fade_out_t = max(0.2, dur - 0.35)
            cmd = [
                FFMPEG_CANDIDATE,
                "-y",
                "-loop", "1",
                "-i", png_path,
                "-t", f"{dur:.2f}",
                "-vf", f"fps=30,format=yuv420p,fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out_t:.2f}:d=0.35",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "18",
                "-pix_fmt", "yuv420p",
                "-an",
                clip_path,
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            clip_paths.append(clip_path)

            srt_lines.append(f"{idx}\n{_fmt_srt_ts(t_start)} --> {_fmt_srt_ts(t_end)}\n{sc['caption']}\n")
            sb_lines.append(
                f"| {sc['tag']} | `{t_start:04.1f}s – {t_end:04.1f}s` | {dur:.1f}s | `{src_label}` | {sc['caption']} |\n"
            )
            shots_manifest.append({
                "shot_index": idx,
                "id": sc["id"],
                "start_sec": round(t_start, 2),
                "end_sec": round(t_end, 2),
                "duration_sec": dur,
                "source": src_label,
                "caption": sc["caption"],
            })

        concat_txt = os.path.join(tmp_dir, "concat.txt")
        with open(concat_txt, "w", encoding="utf-8") as cf:
            for cp in clip_paths:
                cf.write(f"file '{cp.replace(os.sep, '/')}'\n")

        subprocess.run(
            [
                FFMPEG_CANDIDATE,
                "-y",
                "-f", "concat",
                "-safe", "0",
                "-i", concat_txt,
                "-c", "copy",
                "-movflags", "+faststart",
                mp4_path,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        with open(srt_path, "w", encoding="utf-8") as sf:
            sf.write("\n".join(srt_lines))
        with open(storyboard_path, "w", encoding="utf-8") as sbf:
            sbf.writelines(sb_lines)
        with open(shots_path, "w", encoding="utf-8") as shf:
            json.dump({"duration_sec": t_cur, "resolution": "1920x1080", "fps": 30, "shots": shots_manifest}, shf, indent=2)

        probe = subprocess.run(
            [FFPROBE_CANDIDATE, "-v", "error", "-show_entries", "stream=width,height,codec_name,r_frame_rate,duration", "-of", "json", mp4_path],
            check=True,
            capture_output=True,
            text=True,
        )
        return {
            "mp4_path": mp4_path,
            "srt_path": srt_path,
            "storyboard_path": storyboard_path,
            "shots_path": shots_path,
            "size_mb": round(os.path.getsize(mp4_path) / (1024 * 1024), 2),
            "ffprobe": json.loads(probe.stdout),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main():
    os.makedirs(PRES_DIR, exist_ok=True)
    deck_res = build_pptx_and_html()
    video_res = build_demo_video_and_docs()
    print(json.dumps({"deck": deck_res, "video": video_res}, indent=2))


if __name__ == "__main__":
    main()
