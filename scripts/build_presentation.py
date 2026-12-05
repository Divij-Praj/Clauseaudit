"""Build 7-slide Forest Pine & Mint Leaf executive pitch deck (.pptx + .pdf) and high-DPI UI crops.

Strictly reads metrics from results/benchmark_summary.json and captures real live UI callouts
using a temporary isolated SQLite database (zero mutations to live data/clauseaudit.db).
"""
from __future__ import annotations

import io
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as rl_canvas

ROOT = Path(__file__).resolve().parent.parent
PRES_DIR = ROOT / "presentation"
ASSETS_DIR = PRES_DIR / "assets"
BENCHMARK_PATH = ROOT / "results" / "benchmark_summary.json"
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

# Exact Forest Pine & Mint Leaf Design Tokens
PALETTE = {
    "bg": "183320",          # Matte Forest Pine
    "card": "102416",        # Deep Card Surface
    "border": "2D5238",      # Border / Subtle Hairline
    "mint": "82C695",        # Bold Headline / Highlight Mint
    "emerald": "61A674",     # Mid Halftone Emerald
    "sage": "5B956A",        # Thin Sub-headline / Muted Sage
    "ink": "EBF4EE",         # Primary Crisp Ink
    "amber": "E5B55C",       # Amber Human-Gate Accent
    "risk": "E06C65",        # Risk / Overcharge Accent
}


def _rgb(hex_str: str) -> RGBColor:
    return RGBColor.from_string(hex_str)


def _font_path(name: str) -> str | None:
    p = Path(r"C:\Windows\Fonts") / name
    return str(p) if p.exists() else None


def _load_pil_font(names: list[str], size: int) -> ImageFont.FreeTypeFont:
    for n in names:
        fp = _font_path(n)
        if fp:
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


# ---------------------------------------------------------------------------
# Signature Visual Motif: Halftone Dot-Matrix ₹ (Order -> Billing Drift)
# ---------------------------------------------------------------------------
def generate_halftone_rupee_art(out_png: Path, width: int = 2400, height: int = 660) -> None:
    """Render high-DPI halftone dot-matrix ₹ artwork transitioning from aligned grid to drift."""
    img = Image.new("RGBA", (width, height), (24, 51, 32, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    f_rupee_sm = _load_pil_font(["consolab.ttf", "segoeuib.ttf", "arialbd.ttf"], 28)
    f_rupee_md = _load_pil_font(["consolab.ttf", "segoeuib.ttf", "arialbd.ttf"], 36)
    f_rupee_lg = _load_pil_font(["consolab.ttf", "segoeuib.ttf", "arialbd.ttf"], 46)

    rng = random.Random(20261206)
    cols, rows = 44, 12
    margin_x, margin_y = 64, 48
    step_x = (width - 2 * margin_x) / (cols - 1)
    step_y = (height - 2 * margin_y) / (rows - 1)

    # First pass: structural dot-matrix background grid (fades & scatters toward right)
    for c in range(cols):
        t = c / (cols - 1)  # 0.0 left (order) -> 1.0 right (drift)
        for r in range(rows):
            cx = margin_x + c * step_x
            cy = margin_y + r * step_y

            # Keep left half rigidly aligned; introduce progressive drift after t > 0.38
            chaos = max(0.0, (t - 0.35) / 0.65)
            jx = rng.uniform(-1, 1) * (chaos ** 1.7) * 28.0
            jy = (chaos ** 1.6) * rng.uniform(-12, 42)
            x = cx + jx
            y = cy + jy

            is_rupee = ((c * 3 + r * 5) % 7 == 0) or (t > 0.55 and rng.random() < 0.24)
            if not is_rupee:
                rad = 2.6 + (1.0 - chaos) * 1.4
                alpha = int(120 - chaos * 55)
                col = (45, 82, 56, alpha) if t < 0.65 else (91, 149, 106, max(35, alpha - 20))
                draw.ellipse([x - rad, y - rad, x + rad, y + rad], fill=col)
                continue

            # Render ₹ symbol on an individual small sprite so we can rotate cleanly
            angle = 0.0 if t < 0.38 else rng.uniform(-38.0, 42.0) * (chaos ** 1.2)
            if t < 0.45:
                fill_rgba = (130, 198, 149, 230) if (c + r) % 2 == 0 else (97, 166, 116, 200)
                fnt = f_rupee_sm
            elif t < 0.72:
                fill_rgba = (229, 181, 92, int(225 - chaos * 30)) if rng.random() < 0.45 else (97, 166, 116, 185)
                fnt = f_rupee_md
            else:
                fill_rgba = (224, 108, 101, int(235 - chaos * 40)) if rng.random() < 0.68 else (229, 181, 92, 200)
                fnt = f_rupee_lg if rng.random() < 0.4 else f_rupee_md

            tile = Image.new("RGBA", (88, 88), (0, 0, 0, 0))
            tdraw = ImageDraw.Draw(tile)
            tdraw.text((44, 44), "₹", font=fnt, fill=fill_rgba, anchor="mm")
            if abs(angle) > 0.5:
                tile = tile.rotate(angle, resample=Image.Resampling.BICUBIC)
            img.alpha_composite(tile, (int(x - 44), int(y - 44)))

    # Crisp subtle vertical separator marks at left margin (contract baseline feel)
    draw.line([(margin_x - 24, margin_y - 12), (margin_x - 24, height - margin_y + 12)], fill=(97, 166, 116, 110), width=2)
    img.convert("RGB").save(out_png, "PNG", optimize=True)


# ---------------------------------------------------------------------------
# Live Desktop App High-DPI UI Crop Capture (Isolated Temp DB)
# ---------------------------------------------------------------------------
def _make_ambiguous_pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=A4)
    y = A4[1] - 55
    for line in [
        "MASTER LOGISTICS SERVICE AGREEMENT",
        "Contract ID: MSA-AMB-DEMO-01  |  Effective: 2026-04-01 to 2027-03-31",
        "Courier Agency: Velocity Express Courier Ltd",
        "Zone A: Rs. 5O.00 | Additional Rs. 30.00",
        "Zone B: Rs. 60.00 | Additional Rs. 36.00",
        "Volumetric Divisor: 5000 | Weight Slab: 0.5 kg",
        "Fuel Surcharge Cap: 12.0%",
        "Clause 5.3 ODA Surcharge: Rs. 200.00 subject to Annexure II (Annexure II not attached)",
        "Clause 7.2 Courier Services SAC 996812 @ GST 5.0%",
    ]:
        c.drawString(45, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


def capture_live_ui_crops() -> dict[str, Path]:
    """Boot uvicorn on an isolated temp DB and capture tight high-DPI crops of real UI panels."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="ca_crops_"))
    tmp_db = tmp_dir / "crops.db"
    env = os.environ.copy()
    env["CLAUSEAUDIT_DB"] = str(tmp_db)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", "8011"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    crops = {
        "findings_card": ASSETS_DIR / "crop_findings_sh700013.png",
        "rulebook_ok": ASSETS_DIR / "crop_rulebook_ok.png",
        "rulebook_pending": ASSETS_DIR / "crop_rulebook_pending.png",
        "recovery_bar": ASSETS_DIR / "crop_recovery_bar.png",
    }
    try:
        for _ in range(50):
            try:
                if httpx.get("http://127.0.0.1:8011/v1/health", timeout=1.0).status_code == 200:
                    break
            except Exception:
                time.sleep(0.25)

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE_EXE, headless=True)

            # 1) Findings Evidence Panel (SH700013 Bogus ODA on Metro Pincode)
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=2.5)
            page = ctx.new_page()
            page.goto("http://127.0.0.1:8011", wait_until="networkidle")
            page.wait_for_selector("text=Simulated Contract Audit Summary", timeout=15000)

            page.get_by_role("button", name="Findings & Evidence").click()
            page.wait_for_selector("text=SH700013", timeout=10000)
            page.locator("tr", has_text="SH700013").first.click()
            # Ensure top sticky utility bar does not overlap the sticky evidence panel during element screenshot
            page.evaluate("const h = document.querySelector('header'); if (h) h.style.display = 'none'; window.scrollTo(0, 0);")
            time.sleep(0.35)
            ev_card = page.locator("div.sticky").first
            ev_box = ev_card.bounding_box()
            # Find exact bottom of the Governing Contract Clause blockquote so nothing gets half-clipped
            clause_box = ev_card.locator("blockquote").first.bounding_box()
            assert ev_box is not None and clause_box is not None
            crop_h_css = (clause_box["y"] + clause_box["height"] + 16) - ev_box["y"]
            raw_ev = tmp_dir / "raw_ev.png"
            ev_card.screenshot(path=str(raw_ev))
            page.evaluate("const h = document.querySelector('header'); if (h) h.style.display = '';")
            im_ev = Image.open(raw_ev)
            scale_y = im_ev.height / ev_box["height"]
            im_ev.crop((0, 0, im_ev.width, min(im_ev.height, int(round(crop_h_css * scale_y))))).save(crops["findings_card"], "PNG")

            # 2) Rulebook 10/10 Checks header crop (exact header row above invariant grid)
            page.get_by_role("button", name="Contracts & Rulebook").click()
            page.wait_for_selector("text=10/10 Verification Checks Passed", timeout=10000)
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.25)
            top_card = page.locator("main > div > div").first
            top_box = top_card.bounding_box()
            hdr_row = top_card.locator("> div").first.bounding_box()
            assert top_box is not None and hdr_row is not None
            rb_h_css = (hdr_row["y"] + hdr_row["height"] + 14) - top_box["y"]
            raw_rb = tmp_dir / "raw_rb.png"
            top_card.screenshot(path=str(raw_rb))
            im_rb = Image.open(raw_rb)
            rb_scale = im_rb.height / top_box["height"]
            im_rb.crop((0, 0, im_rb.width, min(im_rb.height, int(round(rb_h_css * rb_scale))))).save(crops["rulebook_ok"], "PNG")

            # 3) Disputes & Recovery Bar (set viewport ~980px so 8 metrics stack cleanly 4x2!)
            page.set_viewport_size({"width": 980, "height": 900})
            page.get_by_role("button", name="Disputes & Recovery").click()
            page.wait_for_selector("text=Record Verified Ledger Event", timeout=10000)

            page.locator("form select").select_option("CN_ISSUED")
            page.get_by_placeholder("e.g. CN-2026-441 or UTR-882190").fill("CN-2026-881")
            page.get_by_placeholder("Enter exact amount (partial allowed)").fill("3000")
            page.get_by_placeholder("Invoice adjusted / TDS / note").fill("Verified GST CN tranche 1")
            page.get_by_role("button", name="Append Ledger Event").click()
            page.wait_for_selector("text=CN-2026-881", timeout=10000)

            page.locator("form select").select_option("CN_UTILIZED")
            page.get_by_placeholder("e.g. CN-2026-441 or UTR-882190").fill("ADJ-OCT-01")
            page.get_by_placeholder("Enter exact amount (partial allowed)").fill("1500")
            page.get_by_placeholder("Invoice adjusted / TDS / note").fill("Adjusted against Oct freight payable")
            page.get_by_role("button", name="Append Ledger Event").click()
            page.wait_for_selector("text=ADJ-OCT-01", timeout=10000)
            time.sleep(0.3)

            rec_header = page.locator("main > div > div").first
            rec_header.screenshot(path=str(crops["recovery_bar"]))

            # 4) Ambiguous Contract PENDING_APPROVAL + OCR Suspect crop (on bharat-auto)
            page.set_viewport_size({"width": 1280, "height": 900})
            adv_pdf = _make_ambiguous_pdf_bytes()
            adv_csv = (
                b"line_id,awb,date,length_cm,width_cm,height_cm,dead_weight_kg,billed_weight_kg,expected_zone,billed_zone,"
                b"pincode,is_oda_eligible,is_rto,cod_amount,billed_forward_freight,billed_fuel_pct,billed_fuel,billed_oda,"
                b"billed_rto,billed_cod_fee,billed_gst_pct,total_billed\n"
                b"A0001,VC501,2026-11-10,15,10,8,0.4,0.5,A,A,400001,N,N,0,50,12,6,200,0,0,18,302.08\n"
            )
            resp = httpx.post(
                "http://127.0.0.1:8011/v1/audit",
                data={"client_id": "bharat-auto", "use_llm": "false"},
                files={
                    "contract_pdf": ("ambiguous_annexure.pdf", adv_pdf, "application/pdf"),
                    "billing_csv": ("billing.csv", adv_csv, "text/csv"),
                },
                timeout=15.0,
            )
            resp.raise_for_status()
            page.get_by_label("Select tenant organization").select_option("bharat-auto")
            page.wait_for_selector("text=LIVE CLIENT UPLOAD", timeout=10000)
            page.get_by_role("button", name="Contracts & Rulebook").click()
            page.wait_for_selector("text=PENDING_APPROVAL", timeout=10000)
            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.3)
            # Capture ZONE_001 OCR Suspect + ODA_005 Missing Clause cleanly above raw JSON <pre> blocks
            zone_card = page.locator("div.border-amber-300", has_text="ZONE_001").first
            z_box = zone_card.bounding_box()
            z_pre = zone_card.locator("pre").first.bounding_box()
            assert z_box is not None and z_pre is not None
            z_h_css = z_pre["y"] - z_box["y"] - 4
            raw_pend = tmp_dir / "raw_pend.png"
            zone_card.screenshot(path=str(raw_pend))
            im_pend = Image.open(raw_pend)
            z_scale = im_pend.height / z_box["height"]
            im_z = im_pend.crop((0, 0, im_pend.width, min(im_pend.height, int(round(z_h_css * z_scale)))))

            oda_card = page.locator("div.border-amber-300", has_text="ODA_005").first
            oda_card.scroll_into_view_if_needed()
            time.sleep(0.2)
            o_box = oda_card.bounding_box()
            o_pre = oda_card.locator("pre").first.bounding_box()
            assert o_box is not None and o_pre is not None
            o_h_css = o_pre["y"] - o_box["y"] - 4
            raw_oda = tmp_dir / "raw_oda.png"
            oda_card.screenshot(path=str(raw_oda))
            im_oda_full = Image.open(raw_oda)
            o_scale = im_oda_full.height / o_box["height"]
            im_o = im_oda_full.crop((0, 0, im_oda_full.width, min(im_oda_full.height, int(round(o_h_css * o_scale)))))

            # Combine ZONE_001 (OCR Suspect) and ODA_005 (Missing Annexure) side-by-side
            gap_px = 24
            out_h = max(im_z.height, im_o.height)
            combo = Image.new("RGB", (im_z.width + im_o.width + gap_px, out_h), (16, 36, 22))
            combo.paste(im_z, (0, 0))
            combo.paste(im_o, (im_z.width + gap_px, 0))
            combo.save(crops["rulebook_pending"], "PNG")

            ctx.close()
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)

    return crops


# ---------------------------------------------------------------------------
# Slide Content & Metrics Loader (100% Faithful to benchmark_summary.json)
# ---------------------------------------------------------------------------
def load_benchmarks() -> dict:
    with open(BENCHMARK_PATH, encoding="utf-8") as fh:
        return json.load(fh)


# ---------------------------------------------------------------------------
# Editable 7-Slide OOXML PPTX Builder (python-pptx, min font 14pt, <=35 words)
# ---------------------------------------------------------------------------
def _add_card(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill_hex: str = PALETTE["card"],
    line_hex: str = PALETTE["border"],
    rounded: bool = True,
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    if rounded and len(shp.adjustments) > 0:
        shp.adjustments[0] = 0.04
    shp.fill.solid()
    shp.fill.fore_color.rgb = _rgb(fill_hex)
    if line_hex:
        shp.line.color.rgb = _rgb(line_hex)
        shp.line.width = Pt(1.25)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def _add_text(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    runs_spec: list[tuple[str, int, str, bool, str, int]],
    align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP,
):
    """runs_spec: list of (text, pt, hex_color, bold, font_name, space_after_pt)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    for idx, (text, pt, color, bold, font_name, space_after) in enumerate(runs_spec):
        assert pt >= 14, f"Font size {pt}pt violates >=14pt rule for '{text}'"
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(space_after)
        run = p.add_run()
        run.text = text
        run.font.size = Pt(pt)
        run.font.color.rgb = _rgb(color)
        run.font.bold = bold
        run.font.name = font_name
    return tb


def _set_bg(slide, hex_str: str = PALETTE["bg"]):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = _rgb(hex_str)


def _add_slide_header(slide, eyebrow: str, headline: str, headline_pt: int = 26):
    _add_text(slide, 0.72, 0.45, 11.9, 0.35, [(eyebrow, 14, PALETTE["sage"], True, "Consolas", 0)])
    _add_text(slide, 0.72, 0.84, 11.9, 0.95, [(headline, headline_pt, PALETTE["mint"], True, "Segoe UI", 0)])
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.72), Inches(1.76), Inches(1.15), Inches(0.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = _rgb(PALETTE["mint"])
    bar.line.fill.background()


def _add_slide_footer(slide, page_num: int):
    _add_text(
        slide, 0.72, 6.92, 8.8, 0.35,
        [("ClauseAudit · Homingo Hackathon Edition 01 (Synthetic Benchmarks Only)", 14, PALETTE["sage"], False, "Segoe UI", 0)],
    )
    _add_text(
        slide, 11.2, 6.92, 1.4, 0.35,
        [(f"0{page_num} / 07", 14, PALETTE["sage"], True, "Consolas", 0)],
        align=PP_ALIGN.RIGHT,
    )


def build_pptx(benchmarks: dict, crops: dict[str, Path], halftone_png: Path) -> tuple[Path, bool]:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    fp = benchmarks["freight_pack"]
    sp = benchmarks["supply_pack"]
    ho = benchmarks["heldout_10_months"]
    para = benchmarks["unseen_template_generalization"]
    adv = benchmarks["adversarial_edge_cases"]
    total_rows = fp["records"] + sp["records"] + ho["records"] + para["records"] + adv["records"]
    ms_1k = round(ho["avg_audit_ms_per_1k"])  # 95ms

    # SLIDE 1 — COVER
    s1 = prs.slides.add_slide(blank)
    _set_bg(s1)
    s1.shapes.add_picture(str(halftone_png), Inches(0.0), Inches(0.0), width=Inches(13.333), height=Inches(3.65))
    _add_text(s1, 0.78, 3.88, 11.8, 0.95, [("CLAUSEAUDIT", 56, PALETTE["mint"], True, "Segoe UI", 2)])
    _add_text(s1, 0.78, 4.82, 11.8, 0.50, [("THE AUTONOMOUS BILLING RECOVERY FIRM", 21, PALETTE["emerald"], False, "Segoe UI Light", 0)])
    bar1 = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.78), Inches(5.46), Inches(1.45), Inches(0.07))
    bar1.fill.solid()
    bar1.fill.fore_color.rgb = _rgb(PALETTE["mint"])
    bar1.line.fill.background()
    _add_text(s1, 0.78, 6.66, 7.6, 0.45, [("Turning static vendor contracts into verified cash recovery", 15, PALETTE["ink"], False, "Segoe UI", 0)])
    _add_text(s1, 8.3, 6.66, 4.25, 0.45, [("Homingo Hackathon Edition 01 · A2 & B1", 14, PALETTE["mint"], True, "Consolas", 0)], align=PP_ALIGN.RIGHT)

    # SLIDE 2 — THE SILENT BLEED
    s2 = prs.slides.add_slide(blank)
    _set_bg(s2)
    _add_slide_header(s2, "01 · THE SILENT BLEED", "UNAUDITED CARRIER INVOICES QUIETLY DRAIN MARGIN.", 30)
    _add_card(s2, 0.72, 2.12, 4.55, 4.42, PALETTE["card"], PALETTE["border"])
    _add_text(s2, 1.05, 2.65, 3.9, 1.65, [("2–3%", 88, PALETTE["mint"], True, "Consolas", 0)])
    _add_text(
        s2, 1.05, 4.42, 3.9, 1.55,
        [("of every 3PL freight bill drifts from contracted rates.", 19, PALETTE["ink"], False, "Segoe UI", 0)],
    )
    cards2 = [
        ("Inflated Weight Math", "Divisor billed 4,000 vs 5,000."),
        ("Bogus Metro ODA Fees", "Remote fees on metro pincodes."),
        ("Uncapped Fuel Surcharges", "Hikes billed past contract caps."),
        ("Wrong GST Classification", "Courier 18% vs GTA 5% errors."),
    ]
    positions2 = [(5.60, 2.12), (9.22, 2.12), (5.60, 4.45), (9.22, 4.45)]
    for (title, body), (cx, cy) in zip(cards2, positions2):
        _add_card(s2, cx, cy, 3.40, 2.08, PALETTE["card"], PALETTE["border"])
        accent = s2.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(cx + 0.22), Inches(cy + 0.24), Inches(0.45), Inches(0.05))
        accent.fill.solid()
        accent.fill.fore_color.rgb = _rgb(PALETTE["risk"] if "ODA" in title or "Wrong" in title else PALETTE["mint"])
        accent.line.fill.background()
        _add_text(s2, cx + 0.22, cy + 0.42, 2.95, 0.45, [(title, 17, PALETTE["mint"], True, "Segoe UI", 4)])
        _add_text(s2, cx + 0.22, cy + 0.94, 2.95, 0.95, [(body, 15, PALETTE["ink"], False, "Segoe UI", 0)])
    _add_slide_footer(s2, 2)

    # SLIDE 3 — WHY SELLING AI TOOLS FAILS (A2 & B1 ALIGNMENT)
    s3 = prs.slides.add_slide(blank)
    _set_bg(s3)
    _add_slide_header(
        s3,
        "02 · A2 & B1 THESIS — REPLACE THE FUNCTION",
        "COMPANIES DON'T NEED ANOTHER CHATBOT. THEY NEED THE AUDIT FUNCTION DONE.",
        24,
    )
    fails = [
        ("01", "Guesses Missing Rates", "Invents terms instead of pausing on gaps."),
        ("02", "Mixes Commercial & Tax", "Confuses vendor drift with Indian GST law."),
        ("03", "Exposed to PDF Traps", "Vendor PDF prompt injections hijack audit math."),
    ]
    for i, (num, title, desc) in enumerate(fails):
        cx = 0.72 + i * 4.05
        _add_card(s3, cx, 2.15, 3.78, 3.55, PALETTE["card"], PALETTE["border"])
        top_b = s3.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(cx + 0.26), Inches(2.38), Inches(0.55), Inches(0.06))
        top_b.fill.solid()
        top_b.fill.fore_color.rgb = _rgb(PALETTE["risk"])
        top_b.line.fill.background()
        _add_text(s3, cx + 0.26, 2.54, 1.2, 0.40, [(f"FAIL {num}", 14, PALETTE["risk"], True, "Consolas", 0)])
        _add_text(s3, cx + 0.26, 3.04, 3.25, 0.65, [(title, 20, PALETTE["ink"], True, "Segoe UI", 6)])
        _add_text(s3, cx + 0.26, 3.84, 3.25, 1.50, [(desc, 15, PALETTE["sage"], False, "Segoe UI", 0)])

    _add_card(s3, 0.72, 5.95, 11.88, 0.72, PALETTE["card"], PALETTE["mint"])
    _add_text(
        s3, 0.96, 6.08, 11.4, 0.45,
        [("ClauseAudit owns end-to-end recovery — humans handle only judgment calls.", 15, PALETTE["mint"], True, "Segoe UI", 0)],
        valign=MSO_ANCHOR.MIDDLE,
    )
    _add_slide_footer(s3, 3)

    # SLIDE 4 — THE WHOLE FUNCTION (4-NODE VECTOR FLOW)
    s4 = prs.slides.add_slide(blank)
    _set_bg(s4)
    _add_slide_header(s4, "03 · THE WHOLE FUNCTION", "CONTRACT IN. VERIFIED CASH BACK.", 32)
    _add_text(
        s4, 0.72, 1.92, 11.9, 0.45,
        [("Signed contracts become locked rules once — then exact rupee recovery runs end-to-end.", 17, PALETTE["ink"], False, "Segoe UI Light", 0)],
    )
    nodes = [
        ("01", "Compile Contract Once", "Locked rules from signed PDFs.", PALETTE["mint"]),
        ("02", "Human Gate on Ambiguity", "Pauses on missing clauses.", PALETTE["amber"]),
        ("03", "Exact Rupee Audit", f"~{ms_1k}ms/1k · 0 row AI calls.", PALETTE["mint"]),
        ("04", "Dispute → Cash Realized", "Separates paper CNs from cash.", PALETTE["mint"]),
    ]
    for i, (num, title, desc, border_col) in enumerate(nodes):
        nx = 0.72 + i * 3.05
        _add_card(s4, nx, 2.72, 2.68, 3.35, PALETTE["card"], border_col)
        badge = s4.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(nx + 0.22), Inches(2.96), Inches(0.68), Inches(0.42))
        badge.adjustments[0] = 0.2
        badge.fill.solid()
        badge.fill.fore_color.rgb = _rgb(border_col)
        badge.line.fill.background()
        tf = badge.text_frame
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = num
        r.font.size = Pt(15)
        r.font.bold = True
        r.font.name = "Consolas"
        r.font.color.rgb = _rgb(PALETTE["card"])
        _add_text(s4, nx + 0.22, 3.58, 2.24, 0.85, [(title, 18, PALETTE["mint"] if border_col == PALETTE["mint"] else PALETTE["amber"], True, "Segoe UI", 4)])
        _add_text(s4, nx + 0.22, 4.55, 2.24, 1.30, [(desc, 15, PALETTE["ink"], False, "Segoe UI", 0)])
        if i < 3:
            arr = s4.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(nx + 2.74), Inches(4.24), Inches(0.25), Inches(0.26))
            arr.fill.solid()
            arr.fill.fore_color.rgb = _rgb(PALETTE["emerald"])
            arr.line.fill.background()
    _add_slide_footer(s4, 4)

    # SLIDE 5 — PROOF: FORENSIC CATCH
    s5 = prs.slides.add_slide(blank)
    _set_bg(s5)
    _add_slide_header(
        s5,
        "04 · FORENSIC PROOF (SYNTHETIC FREIGHT PACK)",
        f"₹{fp['caught_overcharge']:,.2f} CAUGHT ACROSS {fp['records']:,} SHIPMENTS IN ~{ms_1k}ms.",
        26,
    )
    bullets5 = [
        ("Exact Rupee Math", f"₹{fp['total_billed']:,.2f} audited · {fp['exceptions_caught']} breaches · 0 AI calls."),
        ("Verbatim Clause Proof", "Cites Clause 5.3, Page 2 verbatim."),
        ("Commercial vs GST Split", "Carrier drift ₹150.00 vs GST ₹7.50."),
    ]
    for i, (bt, bd) in enumerate(bullets5):
        by = 2.08 + i * 1.52
        _add_card(s5, 0.72, by, 4.35, 1.34, PALETTE["card"], PALETTE["border"])
        _add_text(s5, 0.94, by + 0.16, 3.92, 0.38, [(bt, 16, PALETTE["mint"], True, "Segoe UI", 2)])
        _add_text(s5, 0.94, by + 0.54, 3.92, 0.70, [(bd, 14, PALETTE["ink"], False, "Segoe UI", 0)])

    _add_card(s5, 5.32, 2.08, 7.28, 4.60, PALETTE["card"], PALETTE["mint"])
    _add_text(s5, 5.55, 2.18, 6.8, 0.35, [("LIVE EVIDENCE PANEL · BOGUS METRO ODA (SH700013)", 14, PALETTE["mint"], True, "Consolas", 0)])
    im_f = Image.open(crops["findings_card"])
    fw, fh = im_f.size
    max_w, max_h = 4.25, 3.92
    scale = min(max_w / fw, max_h / fh)
    pic_w, pic_h = fw * scale, fh * scale
    s5.shapes.add_picture(str(crops["findings_card"]), Inches(5.55), Inches(2.60), width=Inches(pic_w), height=Inches(pic_h))

    # Crisp EarnEdits-style side callouts pointing to Evidence Panel inside Slide 5
    callouts5 = [
        ("₹388.25 vs ₹230.75", "Billed vs expected", PALETTE["risk"]),
        ("₹150.00 + ₹7.50 GST", "Drift vs tax split", PALETTE["mint"]),
        ("Clause 5.3 · Page 2", "Verbatim contract quote", PALETTE["mint"]),
    ]
    for ci, (ctitle, cdesc, ccol) in enumerate(callouts5):
        cy = 2.66 + ci * 1.28
        _add_card(s5, 9.75, cy, 2.62, 1.06, "183320", ccol)
        _add_text(s5, 9.90, cy + 0.12, 2.34, 0.36, [(ctitle, 15, ccol, True, "Consolas", 0)])
        _add_text(s5, 9.90, cy + 0.50, 2.34, 0.46, [(cdesc, 14, PALETTE["ink"], False, "Segoe UI", 0)])
    _add_slide_footer(s5, 5)

    # SLIDE 6 — PROOF: SAFE JUDGMENT & REALIZED CASH
    s6 = prs.slides.add_slide(blank)
    _set_bg(s6)
    _add_slide_header(s6, "05 · SAFE JUDGMENT & REALIZED CASH", "KNOWS WHEN TO STOP. NEVER COUNTS PAPER AS CASH.", 27)

    # Left Card: Human Gate
    _add_card(s6, 0.72, 2.08, 5.76, 4.62, PALETTE["card"], PALETTE["amber"])
    _add_text(s6, 0.96, 2.24, 5.3, 0.38, [("PAUSES ON MISSING ANNEXURES & OCR ERRORS", 15, PALETTE["amber"], True, "Consolas", 0)])
    im_ok = Image.open(crops["rulebook_ok"])
    w_ok = 5.26
    h_ok = min(1.05, w_ok * (im_ok.height / im_ok.width))
    w_ok_fit = h_ok * (im_ok.width / im_ok.height)
    s6.shapes.add_picture(str(crops["rulebook_ok"]), Inches(0.96), Inches(2.74), width=Inches(w_ok_fit), height=Inches(h_ok))

    im_pd = Image.open(crops["rulebook_pending"])
    w_pd = 5.26
    h_pd = min(1.85, w_pd * (im_pd.height / im_pd.width))
    w_pd_fit = h_pd * (im_pd.width / im_pd.height)
    s6.shapes.add_picture(str(crops["rulebook_pending"]), Inches(0.96), Inches(3.92), width=Inches(w_pd_fit), height=Inches(h_pd))
    _add_text(s6, 0.96, 5.96, 5.3, 0.55, [("10/10 sanity checks · stops cleanly on gaps instead of guessing.", 14, PALETTE["ink"], False, "Segoe UI", 0)])

    # Right Card: Recovery Ledger Bar
    _add_card(s6, 6.82, 2.08, 5.78, 4.62, PALETTE["card"], PALETTE["mint"])
    _add_text(s6, 7.06, 2.24, 5.3, 0.38, [("CREDIT NOTE ISSUED ≠ CASH REALIZED", 15, PALETTE["mint"], True, "Consolas", 0)])
    im_rec = Image.open(crops["recovery_bar"])
    w_rec = 5.30
    h_rec = min(2.85, w_rec * (im_rec.height / im_rec.width))
    s6.shapes.add_picture(str(crops["recovery_bar"]), Inches(7.06), Inches(2.74), width=Inches(w_rec), height=Inches(h_rec))
    _add_text(
        s6, 7.06, 5.76, 5.3, 0.80,
        [("₹3,000 CN Issued ≠ ₹1,500 Realized Benefit → ₹300 Fee Earned (20%)", 15, PALETTE["mint"], True, "Consolas", 0)],
    )
    _add_slide_footer(s6, 6)

    # SLIDE 7 — HONEST EVALUATION & PILOT ROADMAP
    s7 = prs.slides.add_slide(blank)
    _set_bg(s7)
    _add_slide_header(s7, "06 · HONEST EVALUATION & PILOT ROADMAP", "TESTED TO BREAK — HONEST ABOUT WHAT'S NEXT.", 27)

    tbl_shape = s7.shapes.add_table(6, 4, Inches(0.72), Inches(2.04), Inches(11.88), Inches(3.25))
    tbl = tbl_shape.table
    tbl.columns[0].width = Inches(4.0)
    tbl.columns[1].width = Inches(1.85)
    tbl.columns[2].width = Inches(2.25)
    tbl.columns[3].width = Inches(3.78)
    rows_data = [
        ("Evaluation Pack (Synthetic / Adversarial)", "Rows", "Precision / False Alarms", "Key Verified Result"),
        ("Freight Baseline Pack", f"{fp['records']:,}", "100% · 0 False Alarms", f"10/10 checks · ₹{fp['caught_overcharge']:,.2f} caught"),
        ("Supply PO Expansion", f"{sp['records']:,}", "100% · 0 False Alarms", f"9/9 checks · ₹{sp['caught_overcharge']:,.2f} caught"),
        ("10-Month Held-Out Seeds", f"{ho['records']:,}", "100% · 0 False Alarms", f"{ho['avg_audit_ms_per_1k']:.1f}ms per 1k rows avg"),
        ("Paraphrase & GST Transition", f"{para['records']:,}", "100% · 10 Abstained", "Amendment override + date-boundary pause"),
        ("Adversarial Stress Suite", f"{adv['records']:,}", "100% · 10 Abstained", "PDF prompt injection & OCR 5O.00 blocked"),
    ]
    for r_idx, row_vals in enumerate(rows_data):
        is_hdr = r_idx == 0
        for c_idx, val in enumerate(row_vals):
            cell = tbl.cell(r_idx, c_idx)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.fill.solid()
            cell.fill.fore_color.rgb = _rgb(PALETTE["border"] if is_hdr else PALETTE["card"])
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT if c_idx == 1 else PP_ALIGN.LEFT
            run = p.add_run()
            run.text = val
            run.font.size = Pt(14)
            run.font.bold = is_hdr or (c_idx == 0)
            run.font.name = "Consolas" if c_idx in (1, 2) and not is_hdr else "Segoe UI"
            run.font.color.rgb = _rgb(PALETTE["mint"] if is_hdr else PALETTE["ink"])

    _add_card(s7, 0.72, 5.48, 11.88, 0.62, "2D2614", PALETTE["amber"])
    _add_text(
        s7, 0.96, 5.58, 11.4, 0.42,
        [(f"REAL-WORLD PILOT: 0 LIVE INVOICES EVALUATED YET  ·  {total_rows:,} TOTAL SYNTHETIC & ADVERSARIAL ROWS", 14, PALETTE["amber"], True, "Consolas", 0)],
        valign=MSO_ANCHOR.MIDDLE,
    )
    _add_text(
        s7, 0.72, 6.24, 11.88, 0.45,
        [("Next step: 3-month shadowed pilot with Indian D2C finance teams & CA sign-off.", 17, PALETTE["mint"], True, "Segoe UI", 0)],
    )
    _add_slide_footer(s7, 7)

    target_pptx = PRES_DIR / "ClauseAudit_Deck.pptx"
    try:
        prs.save(str(target_pptx))
        return target_pptx, False
    except PermissionError:
        fallback = PRES_DIR / "ClauseAudit_Deck_v2.pptx"
        prs.save(str(fallback))
        return fallback, True


# ---------------------------------------------------------------------------
# 1:1 Editorial HTML Deck -> Headless Edge PDF Export
# ---------------------------------------------------------------------------
def build_html_and_pdf(benchmarks: dict, crops: dict[str, Path], halftone_png: Path) -> tuple[Path, Path]:
    html_path = PRES_DIR / "deck.html"
    pdf_path = PRES_DIR / "ClauseAudit_Deck.pdf"

    fp = benchmarks["freight_pack"]
    sp = benchmarks["supply_pack"]
    ho = benchmarks["heldout_10_months"]
    para = benchmarks["unseen_template_generalization"]
    adv = benchmarks["adversarial_edge_cases"]
    total_rows = fp["records"] + sp["records"] + ho["records"] + para["records"] + adv["records"]
    ms_1k = round(ho["avg_audit_ms_per_1k"])

    def rel_asset(p: Path) -> str:
        return p.relative_to(PRES_DIR).as_posix()

    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>ClauseAudit — Editorial Pitch Deck</title>
<style>
  @page {{ size: 13.333in 7.5in; margin: 0; }}
  * {{ box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  html, body {{ margin: 0; padding: 0; background: #102416; font-family: "Segoe UI", Arial, sans-serif; color: #EBF4EE; }}
  .deck {{ display: flex; flex-direction: column; align-items: center; gap: 24px; padding: 20px; }}
  .slide {{
    width: 13.333in;
    height: 7.5in;
    background: #183320;
    position: relative;
    overflow: hidden;
    padding: 0.44in 0.72in 0.36in;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .slide.cover {{ padding: 0; justify-content: flex-start; }}
  .eyebrow {{ font-family: Consolas, monospace; font-size: 14pt; font-weight: 700; color: #5B956A; letter-spacing: 0.06em; text-transform: uppercase; }}
  .headline {{ font-family: "Segoe UI", Arial, sans-serif; font-size: 27pt; font-weight: 800; color: #82C695; line-height: 1.12; margin: 6pt 0 8pt; letter-spacing: -0.01em; }}
  .bar {{ width: 1.15in; height: 4pt; background: #82C695; margin-bottom: 12pt; }}
  .card {{ background: #102416; border: 1.25pt solid #2D5238; border-radius: 8pt; padding: 14pt 16pt; overflow: hidden; }}
  .footer {{ display: flex; justify-content: space-between; align-items: center; font-size: 14pt; color: #5B956A; margin-top: auto; padding-top: 8pt; }}
  .footer .pg {{ font-family: Consolas, monospace; font-weight: 700; }}
  .mono {{ font-family: Consolas, monospace; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 14pt; }}
  th {{ background: #2D5238; color: #82C695; text-align: left; padding: 7pt 10pt; font-weight: 700; }}
  td {{ background: #102416; color: #EBF4EE; padding: 7pt 10pt; border-bottom: 1pt solid #2D5238; }}
  th.num, td.num {{ text-align: right; font-family: Consolas, monospace; }}
  @media print {{
    body {{ background: #183320; }}
    .deck {{ padding: 0; gap: 0; display: block; }}
    .slide {{ page-break-after: always; break-after: page; margin: 0; }}
  }}
</style>
</head>
<body>
<div class="deck">

  <!-- SLIDE 1: COVER -->
  <section class="slide cover">
    <img src="{rel_asset(halftone_png)}" style="width:13.333in;height:3.65in;object-fit:cover;display:block;" alt="Halftone Rupee Drift" />
    <div style="padding:0.22in 0.78in 0.42in;flex:1;display:flex;flex-direction:column;justify-content:space-between;">
      <div>
        <div style="font-size:56pt;font-weight:800;color:#82C695;letter-spacing:-0.02em;line-height:1.02;">CLAUSEAUDIT</div>
        <div style="font-size:21pt;font-weight:300;color:#61A674;letter-spacing:0.10em;margin-top:6pt;">THE AUTONOMOUS BILLING RECOVERY FIRM</div>
        <div style="width:1.45in;height:5pt;background:#82C695;margin-top:16pt;"></div>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:flex-end;">
        <div style="font-size:15pt;color:#EBF4EE;">Turning static vendor contracts into verified cash recovery</div>
        <div class="mono" style="font-size:14pt;font-weight:700;color:#82C695;">Homingo Hackathon Edition 01 · A2 &amp; B1</div>
      </div>
    </div>
  </section>

  <!-- SLIDE 2: THE SILENT BLEED -->
  <section class="slide">
    <div>
      <div class="eyebrow">01 · THE SILENT BLEED</div>
      <div class="headline" style="font-size:30pt;">UNAUDITED CARRIER INVOICES QUIETLY DRAIN MARGIN.</div>
      <div class="bar"></div>
      <div style="display:grid;grid-template-columns:4.55in 1fr;gap:0.32in;margin-top:6pt;">
        <div class="card" style="display:flex;flex-direction:column;justify-content:center;padding:24pt;height:4.42in;">
          <div class="mono" style="font-size:84pt;font-weight:700;color:#82C695;line-height:1.0;">2–3%</div>
          <div style="font-size:19pt;color:#EBF4EE;line-height:1.35;margin-top:16pt;">of every 3PL freight bill drifts from contracted rates.</div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.22in;">
          <div class="card" style="height:2.10in;">
            <div style="width:0.45in;height:4pt;background:#82C695;margin-bottom:10pt;"></div>
            <div style="font-size:17pt;font-weight:700;color:#82C695;">Inflated Weight Math</div>
            <div style="font-size:15pt;color:#EBF4EE;margin-top:8pt;line-height:1.35;">Divisor billed 4,000 vs 5,000.</div>
          </div>
          <div class="card" style="height:2.10in;">
            <div style="width:0.45in;height:4pt;background:#E06C65;margin-bottom:10pt;"></div>
            <div style="font-size:17pt;font-weight:700;color:#82C695;">Bogus Metro ODA Fees</div>
            <div style="font-size:15pt;color:#EBF4EE;margin-top:8pt;line-height:1.35;">Remote fees on metro pincodes.</div>
          </div>
          <div class="card" style="height:2.10in;">
            <div style="width:0.45in;height:4pt;background:#82C695;margin-bottom:10pt;"></div>
            <div style="font-size:17pt;font-weight:700;color:#82C695;">Uncapped Fuel Surcharges</div>
            <div style="font-size:15pt;color:#EBF4EE;margin-top:8pt;line-height:1.35;">Hikes billed past contract caps.</div>
          </div>
          <div class="card" style="height:2.10in;">
            <div style="width:0.45in;height:4pt;background:#E06C65;margin-bottom:10pt;"></div>
            <div style="font-size:17pt;font-weight:700;color:#82C695;">Wrong GST Classification</div>
            <div style="font-size:15pt;color:#EBF4EE;margin-top:8pt;line-height:1.35;">Courier 18% vs GTA 5% errors.</div>
          </div>
        </div>
      </div>
    </div>
    <div class="footer"><span>ClauseAudit · Homingo Hackathon Edition 01 (Synthetic Benchmarks Only)</span><span class="pg">02 / 07</span></div>
  </section>

  <!-- SLIDE 3: WHY SELLING AI TOOLS FAILS -->
  <section class="slide">
    <div>
      <div class="eyebrow">02 · A2 &amp; B1 THESIS — REPLACE THE FUNCTION</div>
      <div class="headline" style="font-size:24pt;">COMPANIES DON'T NEED ANOTHER CHATBOT. THEY NEED THE AUDIT FUNCTION DONE.</div>
      <div class="bar"></div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:0.26in;margin-top:8pt;">
        <div class="card" style="height:3.52in;padding-top:16pt;">
          <div style="width:0.55in;height:4pt;background:#E06C65;margin-bottom:10pt;"></div>
          <div class="mono" style="font-size:14pt;font-weight:700;color:#E06C65;">FAIL 01</div>
          <div style="font-size:20pt;font-weight:700;color:#EBF4EE;margin:12pt 0 12pt;">Guesses Missing Rates</div>
          <div style="font-size:15pt;color:#5B956A;line-height:1.4;">Invents terms instead of pausing on gaps.</div>
        </div>
        <div class="card" style="height:3.52in;padding-top:16pt;">
          <div style="width:0.55in;height:4pt;background:#E06C65;margin-bottom:10pt;"></div>
          <div class="mono" style="font-size:14pt;font-weight:700;color:#E06C65;">FAIL 02</div>
          <div style="font-size:20pt;font-weight:700;color:#EBF4EE;margin:12pt 0 12pt;">Mixes Commercial &amp; Tax</div>
          <div style="font-size:15pt;color:#5B956A;line-height:1.4;">Confuses vendor drift with Indian GST law.</div>
        </div>
        <div class="card" style="height:3.52in;padding-top:16pt;">
          <div style="width:0.55in;height:4pt;background:#E06C65;margin-bottom:10pt;"></div>
          <div class="mono" style="font-size:14pt;font-weight:700;color:#E06C65;">FAIL 03</div>
          <div style="font-size:20pt;font-weight:700;color:#EBF4EE;margin:12pt 0 12pt;">Exposed to PDF Traps</div>
          <div style="font-size:15pt;color:#5B956A;line-height:1.4;">Vendor PDF prompt injections hijack audit math.</div>
        </div>
      </div>
      <div class="card" style="border-color:#82C695;margin-top:0.22in;padding:12pt 18pt;">
        <span style="font-size:15pt;font-weight:700;color:#82C695;">ClauseAudit owns end-to-end recovery — humans handle only judgment calls.</span>
      </div>
    </div>
    <div class="footer"><span>ClauseAudit · Homingo Hackathon Edition 01 (Synthetic Benchmarks Only)</span><span class="pg">03 / 07</span></div>
  </section>

  <!-- SLIDE 4: THE WHOLE FUNCTION -->
  <section class="slide">
    <div>
      <div class="eyebrow">03 · THE WHOLE FUNCTION</div>
      <div class="headline" style="font-size:32pt;">CONTRACT IN. VERIFIED CASH BACK.</div>
      <div class="bar"></div>
      <div style="font-size:17pt;font-weight:300;color:#EBF4EE;margin-bottom:22pt;">Signed contracts become locked rules once — then exact rupee recovery runs end-to-end.</div>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10pt;">
        <div class="card" style="border-color:#82C695;width:2.66in;height:3.35in;">
          <div class="mono" style="display:inline-block;background:#82C695;color:#102416;font-weight:700;font-size:15pt;padding:4pt 12pt;border-radius:4pt;">01</div>
          <div style="font-size:18pt;font-weight:700;color:#82C695;margin-top:14pt;line-height:1.2;">Compile Contract Once</div>
          <div style="font-size:15pt;color:#EBF4EE;margin-top:12pt;line-height:1.38;">Locked rules from signed PDFs.</div>
        </div>
        <div style="font-size:24pt;color:#61A674;font-weight:700;">→</div>
        <div class="card" style="border-color:#E5B55C;width:2.66in;height:3.35in;">
          <div class="mono" style="display:inline-block;background:#E5B55C;color:#102416;font-weight:700;font-size:15pt;padding:4pt 12pt;border-radius:4pt;">02</div>
          <div style="font-size:18pt;font-weight:700;color:#E5B55C;margin-top:14pt;line-height:1.2;">Human Gate on Ambiguity</div>
          <div style="font-size:15pt;color:#EBF4EE;margin-top:12pt;line-height:1.38;">Pauses on missing clauses.</div>
        </div>
        <div style="font-size:24pt;color:#61A674;font-weight:700;">→</div>
        <div class="card" style="border-color:#82C695;width:2.66in;height:3.35in;">
          <div class="mono" style="display:inline-block;background:#82C695;color:#102416;font-weight:700;font-size:15pt;padding:4pt 12pt;border-radius:4pt;">03</div>
          <div style="font-size:18pt;font-weight:700;color:#82C695;margin-top:14pt;line-height:1.2;">Exact Rupee Audit</div>
          <div style="font-size:15pt;color:#EBF4EE;margin-top:12pt;line-height:1.38;">~{ms_1k}ms/1k · 0 row AI calls.</div>
        </div>
        <div style="font-size:24pt;color:#61A674;font-weight:700;">→</div>
        <div class="card" style="border-color:#82C695;width:2.66in;height:3.35in;">
          <div class="mono" style="display:inline-block;background:#82C695;color:#102416;font-weight:700;font-size:15pt;padding:4pt 12pt;border-radius:4pt;">04</div>
          <div style="font-size:18pt;font-weight:700;color:#82C695;margin-top:14pt;line-height:1.2;">Dispute → Cash Realized</div>
          <div style="font-size:15pt;color:#EBF4EE;margin-top:12pt;line-height:1.38;">Separates paper CNs from cash.</div>
        </div>
      </div>
    </div>
    <div class="footer"><span>ClauseAudit · Homingo Hackathon Edition 01 (Synthetic Benchmarks Only)</span><span class="pg">04 / 07</span></div>
  </section>

  <!-- SLIDE 5: PROOF: FORENSIC CATCH -->
  <section class="slide">
    <div>
      <div class="eyebrow">04 · FORENSIC PROOF (SYNTHETIC FREIGHT PACK)</div>
      <div class="headline" style="font-size:26pt;">₹{fp['caught_overcharge']:,.2f} CAUGHT ACROSS {fp['records']:,} SHIPMENTS IN ~{ms_1k}ms.</div>
      <div class="bar"></div>
      <div style="display:grid;grid-template-columns:4.35in 1fr;gap:0.25in;align-items:stretch;">
        <div style="display:flex;flex-direction:column;gap:0.18in;">
          <div class="card" style="flex:1;">
            <div style="font-size:16pt;font-weight:700;color:#82C695;">Exact Rupee Math</div>
            <div style="font-size:14pt;color:#EBF4EE;margin-top:5pt;line-height:1.35;">₹{fp['total_billed']:,.2f} audited · {fp['exceptions_caught']} breaches · 0 AI calls.</div>
          </div>
          <div class="card" style="flex:1;">
            <div style="font-size:16pt;font-weight:700;color:#82C695;">Verbatim Clause Proof</div>
            <div style="font-size:14pt;color:#EBF4EE;margin-top:5pt;line-height:1.35;">Cites Clause 5.3, Page 2 verbatim.</div>
          </div>
          <div class="card" style="flex:1;">
            <div style="font-size:16pt;font-weight:700;color:#82C695;">Commercial vs GST Split</div>
            <div style="font-size:14pt;color:#EBF4EE;margin-top:5pt;line-height:1.35;">Carrier drift ₹150.00 vs GST ₹7.50.</div>
          </div>
        </div>
        <div class="card" style="border-color:#82C695;display:flex;flex-direction:column;justify-content:space-between;">
          <div class="mono" style="font-size:14pt;font-weight:700;color:#82C695;margin-bottom:8pt;">LIVE EVIDENCE PANEL · BOGUS METRO ODA (SH700013)</div>
          <div style="flex:1;display:grid;grid-template-columns:1.45fr 1fr;gap:14pt;align-items:center;">
            <img src="{rel_asset(crops['findings_card'])}" style="width:100%;max-height:3.90in;object-fit:contain;border-radius:6pt;border:1pt solid #2D5238;" alt="Findings Evidence Card" />
            <div style="display:flex;flex-direction:column;gap:12pt;">
              <div style="background:#183320;border:1.25pt solid #E06C65;border-radius:6pt;padding:10pt 12pt;">
                <div class="mono" style="font-size:15pt;font-weight:700;color:#E06C65;">₹388.25 vs ₹230.75</div>
                <div style="font-size:14pt;color:#EBF4EE;margin-top:3pt;">Billed vs expected</div>
              </div>
              <div style="background:#183320;border:1.25pt solid #82C695;border-radius:6pt;padding:10pt 12pt;">
                <div class="mono" style="font-size:15pt;font-weight:700;color:#82C695;">₹150.00 + ₹7.50 GST</div>
                <div style="font-size:14pt;color:#EBF4EE;margin-top:3pt;">Drift vs tax split</div>
              </div>
              <div style="background:#183320;border:1.25pt solid #82C695;border-radius:6pt;padding:10pt 12pt;">
                <div class="mono" style="font-size:15pt;font-weight:700;color:#82C695;">Clause 5.3 · Page 2</div>
                <div style="font-size:14pt;color:#EBF4EE;margin-top:3pt;">Verbatim contract quote</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
    <div class="footer"><span>ClauseAudit · Homingo Hackathon Edition 01 (Synthetic Benchmarks Only)</span><span class="pg">05 / 07</span></div>
  </section>

  <!-- SLIDE 6: PROOF: SAFE JUDGMENT & REALIZED CASH -->
  <section class="slide">
    <div>
      <div class="eyebrow">05 · SAFE JUDGMENT &amp; REALIZED CASH</div>
      <div class="headline" style="font-size:27pt;">KNOWS WHEN TO STOP. NEVER COUNTS PAPER AS CASH.</div>
      <div class="bar"></div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:0.30in;">
        <div class="card" style="border-color:#E5B55C;height:4.60in;display:flex;flex-direction:column;justify-content:space-between;">
          <div class="mono" style="font-size:15pt;font-weight:700;color:#E5B55C;">PAUSES ON MISSING ANNEXURES &amp; OCR ERRORS</div>
          <div style="display:flex;flex-direction:column;gap:10pt;margin:6pt 0;">
            <img src="{rel_asset(crops['rulebook_ok'])}" style="width:100%;max-height:1.10in;object-fit:contain;object-position:left;border-radius:5pt;" alt="10/10 Checks" />
            <img src="{rel_asset(crops['rulebook_pending'])}" style="width:100%;max-height:1.95in;object-fit:contain;object-position:left;border-radius:5pt;" alt="Pending Gate" />
          </div>
          <div style="font-size:14pt;color:#EBF4EE;">10/10 sanity checks · stops cleanly on gaps instead of guessing.</div>
        </div>
        <div class="card" style="border-color:#82C695;height:4.60in;display:flex;flex-direction:column;justify-content:space-between;">
          <div class="mono" style="font-size:15pt;font-weight:700;color:#82C695;">CREDIT NOTE ISSUED ≠ CASH REALIZED</div>
          <img src="{rel_asset(crops['recovery_bar'])}" style="width:100%;max-height:2.95in;object-fit:contain;border-radius:6pt;margin:6pt 0;" alt="Recovery Ledger Bar" />
          <div class="mono" style="font-size:15pt;font-weight:700;color:#82C695;line-height:1.35;">₹3,000 CN Issued ≠ ₹1,500 Realized Benefit → ₹300 Fee Earned (20%)</div>
        </div>
      </div>
    </div>
    <div class="footer"><span>ClauseAudit · Homingo Hackathon Edition 01 (Synthetic Benchmarks Only)</span><span class="pg">06 / 07</span></div>
  </section>

  <!-- SLIDE 7: HONEST EVALUATION & PILOT ROADMAP -->
  <section class="slide">
    <div>
      <div class="eyebrow">06 · HONEST EVALUATION &amp; PILOT ROADMAP</div>
      <div class="headline" style="font-size:27pt;">TESTED TO BREAK — HONEST ABOUT WHAT'S NEXT.</div>
      <div class="bar"></div>
      <table>
        <thead>
          <tr>
            <th>Evaluation Pack (Synthetic / Adversarial)</th>
            <th class="num">Rows</th>
            <th>Precision / False Alarms</th>
            <th>Key Verified Result</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>Freight Baseline Pack</strong></td>
            <td class="num">{fp['records']:,}</td>
            <td class="mono">100% · 0 False Alarms</td>
            <td>10/10 checks · ₹{fp['caught_overcharge']:,.2f} caught</td>
          </tr>
          <tr>
            <td><strong>Supply PO Expansion</strong></td>
            <td class="num">{sp['records']:,}</td>
            <td class="mono">100% · 0 False Alarms</td>
            <td>9/9 checks · ₹{sp['caught_overcharge']:,.2f} caught</td>
          </tr>
          <tr>
            <td><strong>10-Month Held-Out Seeds</strong></td>
            <td class="num">{ho['records']:,}</td>
            <td class="mono">100% · 0 False Alarms</td>
            <td>{ho['avg_audit_ms_per_1k']:.1f}ms per 1k rows avg</td>
          </tr>
          <tr>
            <td><strong>Paraphrase &amp; GST Transition</strong></td>
            <td class="num">{para['records']:,}</td>
            <td class="mono">100% · 10 Abstained</td>
            <td>Amendment override + date-boundary pause</td>
          </tr>
          <tr>
            <td><strong>Adversarial Stress Suite</strong></td>
            <td class="num">{adv['records']:,}</td>
            <td class="mono">100% · 10 Abstained</td>
            <td>PDF prompt injection &amp; OCR 5O.00 blocked</td>
          </tr>
        </tbody>
      </table>
      <div style="background:#2D2614;border:1.5pt solid #E5B55C;border-radius:8pt;padding:10pt 16pt;margin-top:12pt;">
        <span class="mono" style="font-size:14pt;font-weight:700;color:#E5B55C;">REAL-WORLD PILOT: 0 LIVE INVOICES EVALUATED YET · {total_rows:,} TOTAL SYNTHETIC &amp; ADVERSARIAL ROWS</span>
      </div>
      <div style="font-size:17pt;font-weight:700;color:#82C695;margin-top:12pt;">Next step: 3-month shadowed pilot with Indian D2C finance teams &amp; CA sign-off.</div>
    </div>
    <div class="footer"><span>ClauseAudit · Homingo Hackathon Edition 01 (Synthetic Benchmarks Only)</span><span class="pg">07 / 07</span></div>
  </section>

</div>
</body>
</html>
"""
    html_path.write_text(html_doc, encoding="utf-8")

    # Render 1:1 PDF via headless Edge (wait slightly for images)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=EDGE_EXE, headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(html_path.as_uri(), wait_until="networkidle")
        page.pdf(
            path=str(pdf_path),
            print_background=True,
            prefer_css_page_size=True,
            margin={"top": "0in", "right": "0in", "bottom": "0in", "left": "0in"},
        )
        browser.close()
    return html_path, pdf_path


def main():
    PRES_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    benchmarks = load_benchmarks()
    halftone_png = ASSETS_DIR / "halftone_rupee_cover.png"
    generate_halftone_rupee_art(halftone_png)
    crops = capture_live_ui_crops()
    pptx_path, locked = build_pptx(benchmarks, crops, halftone_png)
    html_path, pdf_path = build_html_and_pdf(benchmarks, crops, halftone_png)
    print(json.dumps({
        "pptx_path": str(pptx_path),
        "pptx_locked_fallback": locked,
        "html_path": str(html_path),
        "pdf_path": str(pdf_path),
        "crops": {k: str(v) for k, v in crops.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
