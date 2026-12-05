"""Build 90-second EarnEdits-style kinetic + live desktop app demo video (1920x1080 @ 30fps, AAC stereo).

Outputs:
- presentation/clauseaudit_demo.mp4
- presentation/captions.srt
- presentation/STORYBOARD.md
- presentation/shots.json
- presentation/voiceover_swap.ps1
- presentation/assets/sfx_music_bed.wav (reused by voiceover_swap.ps1)
"""
from __future__ import annotations

import asyncio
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
import wave
from pathlib import Path

import edge_tts
import httpx
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas as rl_canvas
from scipy.signal import butter, lfilter

ROOT = Path(__file__).resolve().parent.parent
PRES_DIR = ROOT / "presentation"
ASSETS_DIR = PRES_DIR / "assets"
BENCHMARK_PATH = ROOT / "results" / "benchmark_summary.json"
EDGE_EXE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

FFMPEG = (
    shutil.which("ffmpeg")
    or r"C:\Users\Vikas\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe"
)
FFPROBE = (
    shutil.which("ffprobe")
    or r"C:\Users\Vikas\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffprobe.exe"
)

VOICE_NAME = "en-US-AndrewNeural"
VOICE_RATE = "+10%"
FPS = 30
W, H = 1920, 1080
SR = 44100

# Forest Pine & Mint Leaf Palette
C_BG = "#183320"
C_CARD = "#102416"
C_BORDER = "#2D5238"
C_MINT = "#82C695"
C_EMERALD = "#61A674"
C_SAGE = "#5B956A"
C_INK = "#EBF4EE"
C_AMBER = "#E5B55C"
C_RISK = "#E06C65"


def _load_font(names: list[str], size: int) -> ImageFont.FreeTypeFont:
    for n in names:
        fp = Path(r"C:\Windows\Fonts") / n
        if fp.exists():
            return ImageFont.truetype(str(fp), size)
    return ImageFont.load_default()


def _probe_duration(media_path: Path) -> float:
    res = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(media_path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(res.stdout.strip())


def _ease_out_cubic(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def _ease_in_out_cubic(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return 4 * p * p * p if p < 0.5 else 1.0 - ((-2 * p + 2) ** 3) / 2.0


# ---------------------------------------------------------------------------
# 1. Edge-TTS Voiceover Generation + Exact WordBoundary Timing
# ---------------------------------------------------------------------------
VOICE_SCRIPT = [
    {
        "id": "seg_01",
        "tag": "HOOK",
        "text": (
            "Two to three percent of every Indian logistics bill disappears quietly. "
            "Inflated weight formulas. Bogus metro surcharges. Wrong GST. "
            "Finance teams don't catch it — because nobody audits twelve hundred shipments by hand."
        ),
    },
    {
        "id": "seg_02",
        "tag": "THESIS",
        "text": (
            "Most AI tools just throw invoices into a chatbot. That's dangerous. "
            "Chatbots guess missing clauses, hallucinate math, and fall for hidden PDF, prompt injections. "
            "We built Clause Audit to replace the entire billing recovery function instead."
        ),
    },
    {
        "id": "seg_03",
        "tag": "01 · COMPILE ONCE",
        "text": (
            "Here is Clause Audit running live. On a twelve-hundred-shipment freight dataset, "
            "it reads the signed rate card once and compiles it into locked, inspectable rules — "
            "running ten automated sanity checks before a single rupee is audited."
        ),
    },
    {
        "id": "seg_04",
        "tag": "02 · CATCH WITH PROOF",
        "text": (
            "Every row runs on exact decimal math in ninety-five milliseconds — zero AI calls per row. "
            "Click any flagged shipment, and you see the exact billed amount, contracted rate, "
            "verbatim clause and page quote, and commercial drift separated cleanly from Indian GST law."
        ),
    },
    {
        "id": "seg_05",
        "tag": "SAFE HUMAN GATE",
        "text": (
            "And when a contract is vague, missing an annexure, or corrupted by bad scans, "
            "Clause Audit refuses to guess — it pauses for human sign-off."
        ),
    },
    {
        "id": "seg_06",
        "tag": "03 · REALIZED CASH ONLY",
        "text": (
            "Approved claims move into our recovery ledger — drafting English emails or Hindi WhatsApp notices, "
            "and separating paper Credit Notes from actual cash realized so recovery fees only count on real money back."
        ),
    },
    {
        "id": "seg_07",
        "tag": "EVALUATION & CLOSE",
        "text": (
            "Across eleven thousand eight hundred synthetic and adversarial test rows, "
            "Clause Audit hits one hundred percent precision with zero false alarms — "
            "with zero live enterprise invoices audited yet, ready for our first three-month D2C pilot. "
            "This is Clause Audit."
        ),
    },
]


async def _synth_one(seg: dict, out_dir: Path) -> dict:
    mp3_path = out_dir / f"{seg['id']}.mp3"
    wav_path = out_dir / f"{seg['id']}.wav"
    comm = edge_tts.Communicate(seg["text"], VOICE_NAME, rate=VOICE_RATE, boundary="WordBoundary")
    audio_buf = bytearray()
    words = []
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio_buf.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            st = chunk["offset"] / 10_000_000.0
            du = chunk["duration"] / 10_000_000.0
            words.append({"text": chunk["text"], "start": st, "end": st + du})
    mp3_path.write_bytes(bytes(audio_buf))
    subprocess.run(
        [FFMPEG, "-y", "-i", str(mp3_path), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(wav_path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    dur = _probe_duration(wav_path)
    return {**seg, "mp3": mp3_path, "wav": wav_path, "duration": dur, "words": words}


def generate_voiceover_segments(out_dir: Path) -> dict[str, dict]:
    async def run_all():
        return [await _synth_one(seg, out_dir) for seg in VOICE_SCRIPT]

    results = asyncio.run(run_all())
    return {r["id"]: r for r in results}


# ---------------------------------------------------------------------------
# 2. Live Desktop App Recording (Real Playwright Interactions + Smooth Cursor)
# ---------------------------------------------------------------------------
CURSOR_INIT_JS = """
(() => {
  const install = () => {
    if (document.getElementById('ca-demo-cursor')) return;
    const style = document.createElement('style');
    style.textContent = `
      #ca-demo-cursor {
        position: fixed; left: 0; top: 0; width: 32px; height: 32px;
        pointer-events: none; z-index: 2147483647;
        transform: translate(-4px, -3px);
        transition: transform 0.04s linear;
        filter: drop-shadow(0 3px 8px rgba(0,0,0,0.45));
      }
      .ca-ripple {
        position: fixed; width: 22px; height: 22px; margin-left: -11px; margin-top: -11px;
        border-radius: 999px; border: 3px solid #82C695; background: rgba(130,198,149,0.22);
        pointer-events: none; z-index: 2147483646;
        animation: caRippleAnim 0.55s cubic-bezier(0.22, 1, 0.36, 1) forwards;
      }
      @keyframes caRippleAnim {
        0% { transform: scale(0.4); opacity: 1; }
        100% { transform: scale(2.8); opacity: 0; }
      }
      .ca-spotlight {
        outline: 2.5px solid #82C695 !important;
        outline-offset: 3px !important;
        box-shadow: 0 0 0 6px rgba(130, 198, 149, 0.18) !important;
        transition: box-shadow 0.25s ease, outline 0.25s ease;
      }
    `;
    document.head.appendChild(style);
    const cur = document.createElement('div');
    cur.id = 'ca-demo-cursor';
    cur.innerHTML = `<svg viewBox="0 0 28 28" width="28" height="28" xmlns="http://www.w3.org/2000/svg">
      <path d="M3 2 L3 23 L8.8 17.4 L13.4 25.6 L16.8 23.8 L12.2 15.6 L20.5 15.6 Z"
            fill="#102416" stroke="#82C695" stroke-width="2.1" stroke-linejoin="round"/>
    </svg>`;
    document.body.appendChild(cur);

    window.addEventListener('mousemove', (e) => {
      cur.style.left = e.clientX + 'px';
      cur.style.top = e.clientY + 'px';
    }, true);

    window.addEventListener('mousedown', (e) => {
      const r = document.createElement('div');
      r.className = 'ca-ripple';
      r.style.left = e.clientX + 'px';
      r.style.top = e.clientY + 'px';
      document.body.appendChild(r);
      cur.style.transform = 'translate(-4px, -3px) scale(0.86)';
      setTimeout(() => { cur.style.transform = 'translate(-4px, -3px) scale(1.0)'; }, 120);
      setTimeout(() => r.remove(), 600);
    }, true);
  };
  if (document.body) install();
  else window.addEventListener('DOMContentLoaded', install);
})();
"""


def _smooth_move(page, cur_pos: list[float], tx: float, ty: float, dur_s: float = 0.45):
    steps = max(8, int(dur_s * 30))
    sx, sy = cur_pos[0], cur_pos[1]
    for i in range(1, steps + 1):
        p = _ease_in_out_cubic(i / steps)
        nx = sx + (tx - sx) * p
        ny = sy + (ty - sy) * p
        page.mouse.move(nx, ny)
        time.sleep(dur_s / steps)
    cur_pos[0], cur_pos[1] = tx, ty


def _glide_to_locator(page, loc, cur_pos: list[float], dur_s: float = 0.45, click: bool = False, clicks_log: list[float] | None = None, clip_t0: float = 0.0, y_bias: float = 0.5):
    box = loc.bounding_box()
    if not box:
        return None
    tx = box["x"] + box["width"] * 0.5
    ty = box["y"] + box["height"] * y_bias
    _smooth_move(page, cur_pos, tx, ty, dur_s=dur_s)
    if click:
        if clicks_log is not None:
            clicks_log.append(time.perf_counter() - clip_t0)
        page.mouse.click(tx, ty)
        time.sleep(0.18)
    return box


def _smooth_scroll(page, delta_y: int, dur_s: float = 0.55):
    steps = max(8, int(dur_s * 30))
    step_y = delta_y / steps
    for _ in range(steps):
        page.evaluate(f"window.scrollBy(0, {step_y:.2f})")
        time.sleep(dur_s / steps)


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


def record_live_app_clips(tmp_dir: Path, segs: dict[str, dict]) -> dict[str, dict]:
    """Boot uvicorn on an isolated DB and record 4 live interactive 1920x1080 Playwright clips."""
    db_path = tmp_dir / "video_demo.db"
    env = os.environ.copy()
    env["CLAUSEAUDIT_DB"] = str(db_path)

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", "8012"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    clips_info: dict[str, dict] = {}
    try:
        for _ in range(50):
            try:
                if httpx.get("http://127.0.0.1:8012/v1/health", timeout=1.0).status_code == 200:
                    break
            except Exception:
                time.sleep(0.25)

        # Pre-seed an isolated ambiguous contract audit on bharat-auto for Clip C
        adv_pdf = _make_ambiguous_pdf_bytes()
        adv_csv = (
            b"line_id,awb,date,length_cm,width_cm,height_cm,dead_weight_kg,billed_weight_kg,expected_zone,billed_zone,"
            b"pincode,is_oda_eligible,is_rto,cod_amount,billed_forward_freight,billed_fuel_pct,billed_fuel,billed_oda,"
            b"billed_rto,billed_cod_fee,billed_gst_pct,total_billed\n"
            b"A0001,VC501,2026-11-10,15,10,8,0.4,0.5,A,A,400001,N,N,0,50,12,6,200,0,0,18,302.08\n"
        )
        httpx.post(
            "http://127.0.0.1:8012/v1/audit",
            data={"client_id": "bharat-auto", "use_llm": "false"},
            files={"contract_pdf": ("ambiguous_annexure.pdf", adv_pdf, "application/pdf"), "billing_csv": ("billing.csv", adv_csv, "text/csv")},
            timeout=15.0,
        ).raise_for_status()

        # Pre-seed clean vedic-naturals demo run + record CN_ISSUED (₹3,000) & CN_UTILIZED (₹1,500) later
        demo_res = httpx.post(
            "http://127.0.0.1:8012/v1/demo/audit",
            json={"pack": "freight_pack", "client_id": "vedic-naturals", "use_llm": False, "high_value_threshold": 1500.0},
            timeout=15.0,
        )
        demo_res.raise_for_status()
        vedic_run_id = demo_res.json()["run_id"]

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE_EXE, headless=True)

            # ---------------------------------------------------------------
            # CLIP A: Overview -> Contracts & Rulebook (seg_03)
            # ---------------------------------------------------------------
            rec_a = tmp_dir / "rec_a"
            rec_a.mkdir(exist_ok=True)
            ctx_a = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(rec_a), record_video_size={"width": W, "height": H})
            ctx_a.add_init_script(CURSOR_INIT_JS)
            page = ctx_a.new_page()
            rec_start_a = time.perf_counter()
            clicks_a: list[float] = []
            cur_a = [960.0, 520.0]

            page.goto("http://127.0.0.1:8012", wait_until="networkidle")
            page.wait_for_selector("text=Simulated Contract Audit Summary", timeout=15000)
            time.sleep(0.25)
            # Trim blank loading frames cleanly before Clip A starts
            prep_offset_a = time.perf_counter() - rec_start_a
            t0_a = time.perf_counter()

            time.sleep(0.55)
            _glide_to_locator(page, page.locator("text=TOTAL BILLED AUDITED").first, cur_a, dur_s=0.50)
            time.sleep(0.35)
            _glide_to_locator(page, page.locator("text=CONFIRMED DISCREPANCIES").first, cur_a, dur_s=0.45)
            time.sleep(0.35)
            _glide_to_locator(page, page.locator("text=Bogus ODA on Metro Pincode").first, cur_a, dur_s=0.45)
            time.sleep(0.35)

            # Click Contracts & Rulebook
            _glide_to_locator(page, page.get_by_role("button", name="Contracts & Rulebook"), cur_a, dur_s=0.45, click=True, clicks_log=clicks_a, clip_t0=t0_a)
            page.wait_for_selector("text=10/10 Verification Checks Passed", timeout=10000)
            time.sleep(0.35)
            rulebook_visible_t = time.perf_counter() - t0_a

            chk_box = page.locator("text=10/10 Verification Checks Passed").first.bounding_box()
            _glide_to_locator(page, page.locator("text=10/10 Verification Checks Passed").first, cur_a, dur_s=0.55)
            time.sleep(0.85)
            _smooth_scroll(page, 260, dur_s=0.60)
            time.sleep(0.45)
            vol_card = page.locator("div", has_text="VOL_002").filter(has_text="Volumetric Weight & Slab Rule").last
            vol_box = vol_card.bounding_box()
            _glide_to_locator(page, page.locator("text=VOL_002").first, cur_a, dur_s=0.5)
            time.sleep(0.55)
            _glide_to_locator(page, page.locator("text=ODA_005").first, cur_a, dur_s=0.5)

            elapsed_a = time.perf_counter() - t0_a
            target_a = segs["seg_03"]["duration"] + 1.1
            if elapsed_a < target_a:
                time.sleep(target_a - elapsed_a)
            vid_a = page.video.path()
            ctx_a.close()
            clips_info["clip_a"] = {
                "path": Path(vid_a),
                "prep_offset": prep_offset_a,
                "rulebook_visible_t": rulebook_visible_t,
                "clicks": clicks_a,
                "focus": (
                    (chk_box["x"] + chk_box["width"] * 0.35) if chk_box else 1420,
                    (chk_box["y"] + 60) if chk_box else 220,
                ),
                "vol_box": vol_box,
                "recorded_dur": time.perf_counter() - t0_a,
            }

            # ---------------------------------------------------------------
            # CLIP B: Findings & Forensic Evidence (SH700013) (seg_04)
            # ---------------------------------------------------------------
            rec_b = tmp_dir / "rec_b"
            rec_b.mkdir(exist_ok=True)
            ctx_b = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(rec_b), record_video_size={"width": W, "height": H})
            ctx_b.add_init_script(CURSOR_INIT_JS)
            page = ctx_b.new_page()
            rec_start_b = time.perf_counter()
            clicks_b: list[float] = []
            cur_b = [500.0, 260.0]

            page.goto("http://127.0.0.1:8012", wait_until="networkidle")
            page.wait_for_selector("text=Simulated Contract Audit Summary", timeout=15000)
            page.get_by_role("button", name="Findings & Evidence").click()
            page.wait_for_selector("text=SH700013", timeout=10000)
            page.mouse.move(cur_b[0], cur_b[1])
            time.sleep(0.35)
            # Trim blank loading + Overview flash completely before Clip B starts
            prep_offset_b = time.perf_counter() - rec_start_b
            t0_b = time.perf_counter()

            time.sleep(0.65)
            _glide_to_locator(page, page.locator("tr", has_text="SH700403").first, cur_b, dur_s=0.55)
            time.sleep(0.55)
            _glide_to_locator(page, page.locator("tr", has_text="SH700013").first, cur_b, dur_s=0.55, click=True, clicks_log=clicks_b, clip_t0=t0_b)
            time.sleep(0.95)

            ev_card = page.locator("div.sticky").first
            ev_box = ev_card.bounding_box()
            clause_el = ev_card.locator("blockquote").first
            clause_box = clause_el.bounding_box()
            comm_el = ev_card.locator("text=Commercial Error").first
            comm_box = comm_el.bounding_box()

            _glide_to_locator(page, comm_el, cur_b, dur_s=0.65)
            time.sleep(1.3)
            _glide_to_locator(page, clause_el, cur_b, dur_s=0.65)

            elapsed_b = time.perf_counter() - t0_b
            target_b = segs["seg_04"]["duration"] + 1.1
            if elapsed_b < target_b:
                time.sleep(target_b - elapsed_b)
            vid_b = page.video.path()
            ctx_b.close()
            clips_info["clip_b"] = {
                "path": Path(vid_b),
                "prep_offset": prep_offset_b,
                "clicks": clicks_b,
                "ev_box": ev_box,
                "comm_box": comm_box,
                "clause_box": clause_box,
                "recorded_dur": time.perf_counter() - t0_b,
            }

            # ---------------------------------------------------------------
            # CLIP C: Ambiguity Gate Pause (PENDING_APPROVAL) (seg_05)
            # ---------------------------------------------------------------
            rec_c = tmp_dir / "rec_c"
            rec_c.mkdir(exist_ok=True)
            ctx_c = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(rec_c), record_video_size={"width": W, "height": H})
            ctx_c.add_init_script(CURSOR_INIT_JS)
            page = ctx_c.new_page()
            rec_start_c = time.perf_counter()
            clicks_c: list[float] = []
            cur_c = [1500.0, 220.0]

            page.goto("http://127.0.0.1:8012", wait_until="networkidle")
            page.wait_for_selector("text=Simulated Contract Audit Summary", timeout=15000)
            page.get_by_label("Select tenant organization").select_option("bharat-auto")
            page.wait_for_selector("text=LIVE CLIENT UPLOAD", timeout=10000)
            page.get_by_role("button", name="Contracts & Rulebook").click()
            page.wait_for_selector("text=PENDING_APPROVAL", timeout=10000)
            page.mouse.move(cur_c[0], cur_c[1])
            time.sleep(0.35)
            # Trim blank loading + Overview flash completely before Clip C starts
            prep_offset_c = time.perf_counter() - rec_start_c
            t0_c = time.perf_counter()

            time.sleep(0.65)
            _glide_to_locator(page, page.locator("text=5/10 Verification Checks Passed").first, cur_c, dur_s=0.6)
            time.sleep(0.75)
            _smooth_scroll(page, 210, dur_s=0.5)
            zone_el = page.locator("div.border-amber-300", has_text="ZONE_001").first
            zone_box = zone_el.bounding_box()
            _glide_to_locator(page, zone_el, cur_c, dur_s=0.55, y_bias=0.35)
            time.sleep(0.85)
            oda_el = page.locator("div.border-amber-300", has_text="ODA_005").first
            _glide_to_locator(page, oda_el, cur_c, dur_s=0.6, y_bias=0.35)

            elapsed_c = time.perf_counter() - t0_c
            target_c = segs["seg_05"]["duration"] + 1.1
            if elapsed_c < target_c:
                time.sleep(target_c - elapsed_c)
            vid_c = page.video.path()
            ctx_c.close()
            clips_info["clip_c"] = {
                "path": Path(vid_c),
                "prep_offset": prep_offset_c,
                "clicks": clicks_c,
                "zone_box": zone_box,
                "recorded_dur": time.perf_counter() - t0_c,
            }

            # ---------------------------------------------------------------
            # CLIP D: Disputes & Recovery + Hindi WhatsApp (3.8s) + Reports (seg_06)
            # ---------------------------------------------------------------
            httpx.post(
                "http://127.0.0.1:8012/v1/disputes/events",
                json={"run_id": vedic_run_id, "event_type": "CN_ISSUED", "amount": 3000.0, "reference_no": "CN-2026-881", "note": "Verified GST CN tranche 1"},
                timeout=10.0,
            ).raise_for_status()
            httpx.post(
                "http://127.0.0.1:8012/v1/disputes/events",
                json={"run_id": vedic_run_id, "event_type": "CN_UTILIZED", "amount": 1500.0, "reference_no": "ADJ-OCT-01", "note": "Adjusted against Oct freight payable"},
                timeout=10.0,
            ).raise_for_status()

            rec_d = tmp_dir / "rec_d"
            rec_d.mkdir(exist_ok=True)
            ctx_d = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(rec_d), record_video_size={"width": W, "height": H})
            ctx_d.add_init_script(CURSOR_INIT_JS)
            page = ctx_d.new_page()
            rec_start_d = time.perf_counter()
            clicks_d: list[float] = []
            cur_d = [650.0, 280.0]

            page.goto("http://127.0.0.1:8012", wait_until="networkidle")
            page.wait_for_selector("text=Simulated Contract Audit Summary", timeout=15000)
            page.get_by_role("button", name="Disputes & Recovery").click()
            page.wait_for_selector("text=CN-2026-881", timeout=10000)
            page.mouse.move(cur_d[0], cur_d[1])
            time.sleep(0.35)
            # Trim blank loading + Overview flash completely before Clip D starts
            prep_offset_d = time.perf_counter() - rec_start_d
            t0_d = time.perf_counter()

            time.sleep(0.65)
            realized_el = page.locator("text=Realized Total").first
            realized_box = realized_el.bounding_box()
            _glide_to_locator(page, page.locator("text=CN Issued").first, cur_d, dur_s=0.45)
            time.sleep(0.45)
            _glide_to_locator(page, realized_el, cur_d, dur_s=0.45)
            time.sleep(1.35)

            _smooth_scroll(page, 480, dur_s=0.55)
            time.sleep(0.30)
            _glide_to_locator(page, page.get_by_role("button", name="Hindi WhatsApp"), cur_d, dur_s=0.45, click=True, clicks_log=clicks_d, clip_t0=t0_d)
            # Hold cleanly on Hindi WhatsApp draft for >= 3.8s so judges can read it!
            time.sleep(3.85)

            page.evaluate("window.scrollTo(0, 0)")
            time.sleep(0.18)
            _glide_to_locator(page, page.get_by_role("button", name="Reports & Exports"), cur_d, dur_s=0.45, click=True, clicks_log=clicks_d, clip_t0=t0_d)
            page.wait_for_selector("text=Real Pilot: 0 Invoices Evaluated", timeout=10000)
            time.sleep(0.35)
            _glide_to_locator(page, page.locator("text=Real Pilot: 0 Invoices Evaluated").first, cur_d, dur_s=0.55)

            elapsed_d = time.perf_counter() - t0_d
            target_d = max(segs["seg_06"]["duration"] + 1.8, 12.6) + 0.9
            if elapsed_d < target_d:
                time.sleep(target_d - elapsed_d)
            vid_d = page.video.path()
            ctx_d.close()
            clips_info["clip_d"] = {
                "path": Path(vid_d),
                "prep_offset": prep_offset_d,
                "clicks": clicks_d,
                "realized_box": realized_box,
                "recorded_dur": time.perf_counter() - t0_d,
            }

            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    return clips_info


# ---------------------------------------------------------------------------
# 3. EarnEdits Kinetic Motion Graphics HTML5 Renderer (30fps Frame-Exact)
# ---------------------------------------------------------------------------
KINETIC_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body {
    width: 1920px; height: 1080px; overflow: hidden;
    background: #183320; color: #EBF4EE;
    font-family: "Segoe UI", Arial, sans-serif;
  }
  canvas#bg { position: absolute; inset: 0; width: 1920px; height: 1080px; z-index: 0; }
  .stage {
    position: absolute; inset: 0; z-index: 2;
    display: flex; flex-direction: column; justify-content: center; align-items: center;
    padding: 80px 130px;
  }
  .mono { font-family: Consolas, monospace; }
  .pill {
    display: inline-flex; align-items: center; gap: 12px;
    padding: 12px 26px; border-radius: 10px;
    background: #102416; border: 2px solid #2D5238;
    font-family: Consolas, monospace; font-size: 26px; font-weight: 700;
    letter-spacing: 0.08em; color: #82C695;
  }
  .grain {
    position: absolute; inset: 0; z-index: 5; pointer-events: none;
    opacity: 0.045;
    background-image: radial-gradient(#EBF4EE 1px, transparent 0);
    background-size: 4px 4px;
  }
</style>
</head>
<body>
<canvas id="bg" width="1920" height="1080"></canvas>
<div id="stage" class="stage"></div>
<div class="grain"></div>
<script>
const bg = document.getElementById('bg');
const ctx = bg.getContext('2d');
const stage = document.getElementById('stage');

function easeOut(p) { p = Math.max(0, Math.min(1, p)); return 1 - Math.pow(1 - p, 3); }
function easeInOut(p) { p = Math.max(0, Math.min(1, p)); return p < 0.5 ? 4*p*p*p : 1 - Math.pow(-2*p+2, 3)/2; }

function drawHalftone(t, chaosBias = 0.0) {
  ctx.fillStyle = '#183320';
  ctx.fillRect(0, 0, 1920, 1080);

  // Subtle geometric editorial corner grid lines
  ctx.strokeStyle = 'rgba(45, 82, 56, 0.35)';
  ctx.lineWidth = 1.5;
  for (let x = 120; x < 1920; x += 240) {
    ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 1080); ctx.stroke();
  }

  const cols = 28, rows = 14;
  const stepX = 1800 / (cols - 1), stepY = 980 / (rows - 1);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';

  for (let c = 0; c < cols; c++) {
    const norm = c / (cols - 1);
    for (let r = 0; r < rows; r++) {
      const seed = (c * 31 + r * 17) % 97;
      const chaos = Math.max(0, (norm - 0.32 + chaosBias)) * 1.15;
      const dx = Math.sin(t * 1.4 + seed) * chaos * 24;
      const dy = (Math.cos(t * 1.1 + seed) * 14 + chaos * 28) * chaos;
      const x = 60 + c * stepX + dx;
      const y = 50 + r * stepY + dy;

      if ((c * 3 + r * 5) % 7 === 0) {
        ctx.save();
        ctx.translate(x, y);
        const rot = chaos > 0.15 ? Math.sin(seed + t * 0.9) * chaos * 0.45 : 0;
        ctx.rotate(rot);
        ctx.font = '700 28px Consolas, monospace';
        if (norm > 0.65 && seed % 2 === 0) ctx.fillStyle = 'rgba(224, 108, 101, 0.24)';
        else if (norm > 0.48) ctx.fillStyle = 'rgba(229, 181, 92, 0.20)';
        else ctx.fillStyle = 'rgba(130, 198, 149, 0.20)';
        ctx.fillText('₹', 0, 0);
        ctx.restore();
      } else {
        ctx.fillStyle = 'rgba(91, 149, 106, 0.17)';
        ctx.beginPath();
        ctx.arc(x, y, 2.2, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }
}

window.renderScene = function(sceneId, t, dur, data) {
  drawHalftone(t, sceneId === 'hook' ? 0.18 : 0.0);

  if (sceneId === 'hook') {
    // Word-synced slam moments driven proportionally by exact narration duration
    const p1 = easeOut(t / 0.30);
    const t2 = dur * 0.24, t3 = dur * 0.48, t4 = dur * 0.72;
    const showLine2 = t >= t2;
    const p2 = easeOut((t - t2) / 0.30);
    const showLine3 = t >= t3;
    const p3 = easeOut((t - t3) / 0.30);
    const showLine4 = t >= t4;
    const p4 = easeOut((t - t4) / 0.32);

    stage.innerHTML = `
      <div style="width:100%;max-width:1540px;text-align:left;">
        <div class="pill" style="margin-bottom:36px;opacity:${p1};transform:translateY(${(1-p1)*18}px);">
          <span style="width:12px;height:12px;border-radius:50%;background:#E06C65;"></span>
          SILENT BILLING LEAKAGE · 3PL &amp; FREIGHT
        </div>
        <div style="display:flex;align-items:baseline;gap:34px;flex-wrap:wrap;opacity:${p1};transform:scale(${0.92 + 0.08*p1});transform-origin:left;">
          <span class="mono" style="font-size:158px;font-weight:800;color:#82C695;line-height:0.95;letter-spacing:-0.03em;">2–3%</span>
          <span style="font-size:74px;font-weight:900;color:#E06C65;letter-spacing:-0.02em;">LEAKED.</span>
        </div>
        <div style="margin-top:24px;font-size:48px;font-weight:800;color:#EBF4EE;letter-spacing:-0.01em;
                    opacity:${showLine2 ? p2 : 0};transform:translateY(${showLine2 ? (1-p2)*28 : 28}px);">
          ₹7,697.66 IN ONE MONTH. ONE CARRIER.
        </div>
        <div class="mono" style="margin-top:8px;font-size:22px;font-weight:700;letter-spacing:0.14em;color:#5B956A;
                    opacity:${showLine2 ? p2 : 0};transform:translateY(${showLine2 ? (1-p2)*22 : 22}px);">
          SYNTHETIC FREIGHT BASELINE
        </div>
        <div style="display:flex;gap:20px;margin-top:34px;flex-wrap:wrap;
                    opacity:${showLine3 ? p3 : 0};transform:translateY(${showLine3 ? (1-p3)*22 : 22}px);">
          <div style="background:#102416;border:2px solid #2D5238;padding:16px 26px;border-radius:10px;font-size:28px;font-weight:700;color:#EBF4EE;">Inflated Weight Math</div>
          <div style="background:#102416;border:2px solid #E06C65;padding:16px 26px;border-radius:10px;font-size:28px;font-weight:700;color:#E06C65;">Bogus Metro ODA</div>
          <div style="background:#102416;border:2px solid #E5B55C;padding:16px 26px;border-radius:10px;font-size:28px;font-weight:700;color:#E5B55C;">Wrong GST Slabs</div>
        </div>
        <div style="margin-top:42px;font-size:44px;font-weight:300;color:#82C695;
                    opacity:${showLine4 ? p4 : 0};transform:translateY(${showLine4 ? (1-p4)*20 : 20}px);">
          Nobody audits <span class="mono" style="font-weight:700;color:#EBF4EE;">1,206</span> shipments by hand.
        </div>
      </div>
    `;
  } else if (sceneId === 'thesis') {
    const pTop = easeOut(t / 0.30);
    const tc1 = dur * 0.25, tc2 = dur * 0.39, tc3 = dur * 0.52, tMorph = dur * 0.70;
    const pChip1 = easeOut((t - tc1) / 0.28);
    const pChip2 = easeOut((t - tc2) / 0.28);
    const pChip3 = easeOut((t - tc3) / 0.28);
    const pMorph = easeOut((t - tMorph) / 0.42);

    if (t < tMorph - 0.08) {
      stage.innerHTML = `
        <div style="width:100%;max-width:1540px;text-align:left;">
          <div class="pill" style="margin-bottom:32px;border-color:#E06C65;color:#E06C65;opacity:${pTop};">
            WHY CHATBOT WRAPPERS FAIL FINANCE
          </div>
          <div style="font-size:66px;font-weight:900;line-height:1.08;letter-spacing:-0.02em;color:#EBF4EE;opacity:${pTop};transform:translateY(${(1-pTop)*24}px);">
            DON'T SELL FINANCE ANOTHER CHATBOT.<br/>
            <span style="color:#82C695;">REPLACE THE AUDIT FUNCTION.</span>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:28px;margin-top:46px;">
            <div style="background:#102416;border:2px solid #E06C65;border-radius:14px;padding:30px;opacity:${pChip1};transform:translateY(${(1-pChip1)*30}px);">
              <div class="mono" style="font-size:20px;color:#E06C65;font-weight:700;">FAILURE 01</div>
              <div style="font-size:34px;font-weight:800;color:#EBF4EE;margin-top:12px;">Hallucinated Rates</div>
              <div style="font-size:24px;color:#5B956A;margin-top:10px;">Guesses instead of pausing</div>
            </div>
            <div style="background:#102416;border:2px solid #E06C65;border-radius:14px;padding:30px;opacity:${pChip2};transform:translateY(${(1-pChip2)*30}px);">
              <div class="mono" style="font-size:20px;color:#E06C65;font-weight:700;">FAILURE 02</div>
              <div style="font-size:34px;font-weight:800;color:#EBF4EE;margin-top:12px;">PDF Prompt Injection</div>
              <div style="font-size:24px;color:#5B956A;margin-top:10px;">Untrusted text hijacks math</div>
            </div>
            <div style="background:#102416;border:2px solid #E06C65;border-radius:14px;padding:30px;opacity:${pChip3};transform:translateY(${(1-pChip3)*30}px);">
              <div class="mono" style="font-size:20px;color:#E06C65;font-weight:700;">FAILURE 03</div>
              <div style="font-size:34px;font-weight:800;color:#EBF4EE;margin-top:12px;">Paper CN ≠ Cash</div>
              <div style="font-size:24px;color:#5B956A;margin-top:10px;">Counts uncollected credit</div>
            </div>
          </div>
        </div>
      `;
    } else {
      stage.innerHTML = `
        <div style="text-align:center;opacity:${pMorph};transform:scale(${0.86 + 0.14*pMorph});">
          <div class="pill" style="margin-bottom:28px;">HOMINGO EDITION 01 · A2 &amp; B1</div>
          <div style="font-size:138px;font-weight:900;color:#82C695;letter-spacing:-0.03em;line-height:1.0;">CLAUSEAUDIT</div>
          <div style="width:180px;height:6px;background:#82C695;margin:24px auto;"></div>
          <div style="font-size:36px;font-weight:300;color:#EBF4EE;letter-spacing:0.14em;">THE AUTONOMOUS BILLING RECOVERY FIRM</div>
        </div>
      `;
    }
  } else if (sceneId.startsWith('stinger_')) {
    const p = easeOut(t / 0.28);
    const barW = Math.round(easeInOut(Math.min(1, t / (dur * 0.75))) * 460);
    stage.innerHTML = `
      <div style="text-align:center;opacity:${p};transform:scale(${0.92 + 0.08*p});">
        <div class="mono" style="font-size:26px;color:#5B956A;font-weight:700;letter-spacing:0.16em;">LIVE SYSTEM WALKTHROUGH</div>
        <div style="font-size:88px;font-weight:900;color:#82C695;margin-top:16px;letter-spacing:-0.02em;">${data.title}</div>
        <div style="width:${barW}px;height:6px;background:#82C695;margin:26px auto 0;border-radius:3px;"></div>
      </div>
    `;
  } else if (sceneId === 'close') {
    const p1 = easeOut(t / 0.32);
    const countP = easeOut(Math.min(1, t / 1.3));
    const rowsVal = Math.round(data.total_rows * countP).toLocaleString('en-US');
    const showAmber = t >= dur * 0.35;
    const pAmb = easeOut((t - dur * 0.35) / 0.32);
    const showEnd = t >= dur - 2.6;
    const pEnd = easeOut((t - (dur - 2.6)) / 0.42);

    if (!showEnd) {
      stage.innerHTML = `
        <div style="width:100%;max-width:1540px;text-align:left;">
          <div class="pill" style="margin-bottom:30px;opacity:${p1};">HONEST SYNTHETIC &amp; ADVERSARIAL EVALUATION</div>
          <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:24px;opacity:${p1};">
            <div style="background:#102416;border:2px solid #2D5238;border-radius:14px;padding:32px;">
              <div class="mono" style="font-size:66px;font-weight:800;color:#82C695;">${rowsVal}</div>
              <div style="font-size:24px;color:#EBF4EE;margin-top:10px;">Synthetic &amp; Adversarial Rows</div>
            </div>
            <div style="background:#102416;border:2px solid #82C695;border-radius:14px;padding:32px;">
              <div class="mono" style="font-size:66px;font-weight:800;color:#82C695;">100%</div>
              <div style="font-size:24px;color:#EBF4EE;margin-top:10px;">Detection Precision</div>
            </div>
            <div style="background:#102416;border:2px solid #2D5238;border-radius:14px;padding:32px;">
              <div class="mono" style="font-size:66px;font-weight:800;color:#82C695;">0</div>
              <div style="font-size:24px;color:#EBF4EE;margin-top:10px;">False Alarms</div>
            </div>
            <div style="background:#102416;border:2px solid #2D5238;border-radius:14px;padding:32px;">
              <div class="mono" style="font-size:66px;font-weight:800;color:#82C695;">${data.ms_1k}ms</div>
              <div style="font-size:24px;color:#EBF4EE;margin-top:10px;">Per 1,000 Shipments</div>
            </div>
          </div>
          <div style="margin-top:36px;background:#2D2614;border:2.5px solid #E5B55C;border-radius:12px;padding:24px 32px;
                      display:flex;justify-content:space-between;align-items:center;
                      opacity:${showAmber ? pAmb : 0};transform:translateY(${showAmber ? (1-pAmb)*20 : 20}px);">
            <span class="mono" style="font-size:26px;font-weight:700;color:#E5B55C;">0 LIVE PILOT INVOICES YET — READY FOR 3-MONTH D2C PILOT</span>
            <span style="font-size:24px;color:#EBF4EE;font-weight:600;">CA Sign-Off Milestone</span>
          </div>
        </div>
      `;
    } else {
      stage.innerHTML = `
        <div style="text-align:center;opacity:${pEnd};transform:scale(${0.9 + 0.1*pEnd});">
          <div style="font-size:146px;font-weight:900;color:#82C695;letter-spacing:-0.03em;line-height:1.0;">CLAUSEAUDIT</div>
          <div style="font-size:36px;font-weight:300;color:#5B956A;letter-spacing:0.16em;margin-top:12px;">CONTRACT IN · VERIFIED CASH BACK</div>
          <div style="width:160px;height:5px;background:#82C695;margin:28px auto;"></div>
          <div class="pill" style="font-size:28px;border-color:#82C695;">github.com/divij-praj/Clauseaudit</div>
        </div>
      `;
    }
  }
};
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# 4. Callout Badge & Synced Word-Highlight Caption Overlay Helpers
# ---------------------------------------------------------------------------
def _make_callout_overlay(
    badge_text: str,
    target_xy: tuple[float, float],
    badge_xy: tuple[float, float],
    accent_hex: str = C_MINT,
    zoom_cx: float = 960.0,
    zoom_cy: float = 540.0,
    zoom_scale: float = 1.22,
    show_pointer: bool = True,
) -> Image.Image:
    """Create a 1920x1080 transparent RGBA overlay with floating badge + exact clamped connector line."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    f_badge = _load_font(["consolab.ttf", "segoeuib.ttf", "arialbd.ttf"], 25)

    # Exact clamped crop transform matching im.crop((x0, y0, x0+cw, y0+ch)).resize((W, H))
    cw = W / zoom_scale
    ch = H / zoom_scale
    x0 = max(0.0, min(W - cw, zoom_cx - cw * 0.5))
    y0 = max(0.0, min(H - ch, zoom_cy - ch * 0.5))
    tx = max(40.0, min(W - 40.0, (target_xy[0] - x0) * zoom_scale))
    ty = max(40.0, min(H - 40.0, (target_xy[1] - y0) * zoom_scale))

    bbox = draw.textbbox((0, 0), badge_text, font=f_badge)
    bw = (bbox[2] - bbox[0]) + 42
    bh = 56
    bx = max(24.0, min(W - bw - 24.0, badge_xy[0]))
    by = max(18.0, min(H - bh - 24.0, badge_xy[1]))
    col_rgb = tuple(int(accent_hex.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))

    if show_pointer:
        # Exit cleanly from whichever edge of the badge faces the target
        if ty > by + bh + 12:
            sx, sy = bx + bw * 0.5, by + bh
        elif ty < by - 12:
            sx, sy = bx + bw * 0.5, by
        else:
            sx = bx + (bw if tx > bx + bw else 0.0)
            sy = by + bh * 0.5

        dist = math.hypot(tx - sx, ty - sy)
        steps = max(4, int(dist / 14))
        for i in range(0, steps, 2):
            p0, p1 = i / steps, min(1.0, (i + 1) / steps)
            lx0, ly0 = sx + (tx - sx) * p0, sy + (ty - sy) * p0
            lx1, ly1 = sx + (tx - sx) * p1, sy + (ty - sy) * p1
            draw.line([(lx0, ly0), (lx1, ly1)], fill=(*col_rgb, 240), width=4)

        draw.ellipse([tx - 11, ty - 11, tx + 11, ty + 11], fill=(*col_rgb, 75))
        draw.ellipse([tx - 6, ty - 6, tx + 6, ty + 6], fill=(*col_rgb, 255))

    # Floating dark-green pill badge
    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=10, fill=(16, 36, 22, 245), outline=(*col_rgb, 255), width=3)
    draw.text((bx + 21, by + 13), badge_text, font=f_badge, fill=(*col_rgb, 255))
    return img


def _build_caption_chunks(words: list[dict], chunk_size: int = 7, source_text: str = "") -> list[dict]:
    """Group word timestamps into readable phrases, breaking cleanly on sentence boundaries."""
    # Re-attach trailing punctuation from source_text tokens when available
    src_tokens = source_text.split()
    enriched = []
    si = 0
    for w in words:
        tok = w["text"]
        while si < len(src_tokens):
            st_clean = src_tokens[si].strip(".,!?;:\"'—-")
            if st_clean.lower() == tok.lower() or tok.lower() in src_tokens[si].lower():
                tok = src_tokens[si]
                si += 1
                break
            si += 1
        enriched.append({**w, "display": tok})

    chunks = []
    cur: list[dict] = []
    for w in enriched:
        cur.append(w)
        ends_sentence = w["display"].endswith((".", "!", "?", "—"))
        if len(cur) >= chunk_size or ends_sentence:
            chunks.append({
                "start": cur[0]["start"],
                "end": cur[-1]["end"] + 0.14,
                "words": cur,
            })
            cur = []
    if cur:
        chunks.append({
            "start": cur[0]["start"],
            "end": cur[-1]["end"] + 0.14,
            "words": cur,
        })
    return chunks


def _draw_caption_pill(frame_img: Image.Image, chunk: dict, t_rel: float) -> Image.Image:
    """Draw a clean lower-third caption pill with active Mint word highlighting."""
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    f_cap = _load_font(["segoeuib.ttf", "arialbd.ttf"], 30)

    # Measure total width of word group
    space_w = 10
    widths = []
    for w in chunk["words"]:
        txt = w.get("display", w["text"])
        bb = draw.textbbox((0, 0), txt, font=f_cap)
        widths.append(bb[2] - bb[0])
    total_w = sum(widths) + space_w * max(0, len(widths) - 1)

    pill_w = total_w + 56
    pill_h = 56
    px = (W - pill_w) / 2.0
    py = H - 92.0
    draw.rounded_rectangle([px, py, px + pill_w, py + pill_h], radius=12, fill=(16, 36, 22, 228), outline=(45, 82, 56, 235), width=2)

    cx = px + 28
    for w, ww in zip(chunk["words"], widths):
        txt = w.get("display", w["text"])
        is_active = w["start"] - 0.04 <= t_rel <= w["end"] + 0.08
        col = (130, 198, 149, 255) if is_active else (235, 244, 238, 255)
        draw.text((cx, py + 11), txt, font=f_cap, fill=col)
        cx += ww + space_w

    out = frame_img.convert("RGBA")
    out.alpha_composite(overlay)
    return out.convert("RGB")


# ---------------------------------------------------------------------------
# 5. Procedural SFX & Ambient Pulse Bed Synthesis (NumPy + SciPy + WAV)
# ---------------------------------------------------------------------------
def _bandpass(sig: np.ndarray, low: float, high: float, sr: int = SR) -> np.ndarray:
    b, a = butter(3, [low / (sr * 0.5), high / (sr * 0.5)], btype="band")
    return lfilter(b, a, sig)


def _lowpass(sig: np.ndarray, cutoff: float, sr: int = SR) -> np.ndarray:
    b, a = butter(3, cutoff / (sr * 0.5), btype="low")
    return lfilter(b, a, sig)


def _synth_whoosh(dur_s: float = 0.40) -> np.ndarray:
    n = int(dur_s * SR)
    rng = np.random.default_rng(7)
    noise = rng.normal(0, 1, n)
    # Time-varying warm airy swoosh
    env = np.sin(np.linspace(0, np.pi, n)) ** 1.6
    low_band = _bandpass(noise, 160, 750) * np.linspace(1.0, 0.25, n)
    mid_band = _bandpass(noise, 550, 1900) * np.sin(np.linspace(0, np.pi, n))
    sig = (low_band * 0.65 + mid_band * 0.45) * env
    sig = sig / max(1e-6, np.max(np.abs(sig))) * 0.24
    return np.column_stack([sig, sig])


def _synth_click(dur_s: float = 0.045) -> np.ndarray:
    n = int(dur_s * SR)
    t = np.linspace(0, dur_s, n, endpoint=False)
    sig = np.sin(2 * np.pi * 1150 * t) * np.exp(-t * 140) * 0.5 + np.sin(2 * np.pi * 520 * t) * np.exp(-t * 95) * 0.5
    sig = sig / max(1e-6, np.max(np.abs(sig))) * 0.22
    return np.column_stack([sig, sig])


def _synth_chime(dur_s: float = 1.15) -> np.ndarray:
    n = int(dur_s * SR)
    t = np.linspace(0, dur_s, n, endpoint=False)
    n1 = np.sin(2 * np.pi * 440.0 * t) * np.exp(-t * 4.2)  # A4
    n2 = np.where(t >= 0.09, np.sin(2 * np.pi * 659.25 * (t - 0.09)) * np.exp(-(t - 0.09) * 3.6), 0.0)  # E5
    sig = (n1 * 0.5 + n2 * 0.55) * 0.20
    return np.column_stack([sig * 0.95, sig * 1.05])


def _synth_ambient_bed(total_dur: float) -> np.ndarray:
    n = int(math.ceil(total_dur * SR))
    t = np.linspace(0, total_dur, n, endpoint=False)
    # Warm clean D-major-9 low pad (filtered well below vocal presence)
    pad = (
        0.48 * np.sin(2 * np.pi * 73.42 * t)
        + 0.30 * np.sin(2 * np.pi * 110.0 * t)
        + 0.18 * np.sin(2 * np.pi * 146.83 * t)
        + 0.12 * np.sin(2 * np.pi * 185.0 * t)
    )
    # Subtle 112 BPM pulse modulation
    pulse = 0.72 + 0.28 * (0.5 + 0.5 * np.sin(2 * np.pi * (112.0 / 60.0) * t - math.pi / 2))
    bed = _lowpass(pad * pulse, 420.0)
    # Gentle fade in and out
    fade_n = int(1.2 * SR)
    bed[:fade_n] *= np.linspace(0, 1, fade_n)
    bed[-fade_n:] *= np.linspace(1, 0, fade_n)
    # Normalize RMS cleanly to around -25 dBFS before speech ducking
    rms = math.sqrt(float(np.mean(bed ** 2)))
    target_rms = 10 ** (-24.5 / 20.0)
    bed = bed * (target_rms / max(1e-9, rms))
    return np.column_stack([bed, bed])


def _write_wav(path: Path, stereo: np.ndarray) -> None:
    clipped = np.clip(stereo, -0.98, 0.98)
    pcm = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


def _read_wav_stereo(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        arr = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32767.0
        if wf.getnchannels() == 1:
            arr = np.column_stack([arr, arr])
        else:
            arr = arr.reshape(-1, 2)
    return arr


# ---------------------------------------------------------------------------
# 6. Master Video Compositor & Audio Mixing Pipeline
# ---------------------------------------------------------------------------
def _fmt_srt_ts(sec: float) -> str:
    ms = max(0, int(round(sec * 1000)))
    hh = ms // 3600000
    mm = (ms % 3600000) // 60000
    ss = (ms % 60000) // 1000
    rem = ms % 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d},{rem:03d}"


def build_demo_video() -> dict:
    PRES_DIR.mkdir(parents=True, exist_ok=True)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    benchmarks = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    fp = benchmarks["freight_pack"]
    ho = benchmarks["heldout_10_months"]
    total_rows = (
        fp["records"]
        + benchmarks["supply_pack"]["records"]
        + ho["records"]
        + benchmarks["unseen_template_generalization"]["records"]
        + benchmarks["adversarial_edge_cases"]["records"]
    )
    ms_1k = round(ho["avg_audit_ms_per_1k"])

    tmp_dir = Path(tempfile.mkdtemp(prefix="ca_vidbuild_"))
    try:
        # 1) Synthesize Voiceover Segments & Measure Exact Spoken Durations
        segs = generate_voiceover_segments(tmp_dir)

        # Build seamless timeline without interrupting 1.0s stinger flashes
        timeline = [
            {
                "id": "B01_hook",
                "kind": "kinetic",
                "scene": "hook",
                "dur": round(segs["seg_01"]["duration"] + 0.40, 2),
                "vo_id": "seg_01",
                "vo_offset": 0.15,
                "label": "01 · SILENT LEAKAGE HOOK",
                "data": {},
            },
            {
                "id": "B02_thesis",
                "kind": "kinetic",
                "scene": "thesis",
                "dur": round(segs["seg_02"]["duration"] + 0.45, 2),
                "vo_id": "seg_02",
                "vo_offset": 0.15,
                "label": "02 · REPLACE THE FUNCTION",
                "data": {},
            },
            {
                "id": "B04_app_overview_rulebook",
                "kind": "app",
                "clip": "clip_a",
                "dur": round(segs["seg_03"]["duration"] + 0.40, 2),
                "vo_id": "seg_03",
                "vo_offset": 0.15,
                "label": "03 · LIVE OVERVIEW & LOCKED RULEBOOK",
            },
            {
                "id": "B06_app_findings",
                "kind": "app",
                "clip": "clip_b",
                "dur": round(segs["seg_04"]["duration"] + 0.40, 2),
                "vo_id": "seg_04",
                "vo_offset": 0.15,
                "label": "04 · FORENSIC EVIDENCE (SH700013)",
            },
            {
                "id": "B07_app_gate",
                "kind": "app",
                "clip": "clip_c",
                "dur": round(segs["seg_05"]["duration"] + 0.45, 2),
                "vo_id": "seg_05",
                "vo_offset": 0.15,
                "label": "05 · HUMAN AMBIGUITY GATE",
            },
            {
                "id": "B09_app_recovery",
                "kind": "app",
                "clip": "clip_d",
                "dur": round(max(segs["seg_06"]["duration"] + 1.80, 12.60), 2),
                "vo_id": "seg_06",
                "vo_offset": 0.15,
                "label": "06 · RECOVERY LEDGER, HINDI WHATSAPP & REPORTS",
            },
            {
                "id": "B10_close",
                "kind": "kinetic",
                "scene": "close",
                "dur": round(max(10.5, segs["seg_07"]["duration"] + 1.00), 2),
                "vo_id": "seg_07",
                "vo_offset": 0.18,
                "label": "07 · HONEST EVALUATION & PILOT CLOSE",
                "data": {"total_rows": total_rows, "ms_1k": ms_1k},
            },
        ]

        # 2) Record Real Live App Clips via Playwright
        clips_info = record_live_app_clips(tmp_dir, segs)

        # Assign start_t and end_t across timeline
        cur_t = 0.0
        for blk in timeline:
            blk["start_t"] = cur_t
            blk["end_t"] = cur_t + blk["dur"]
            cur_t = blk["end_t"]
        total_dur = cur_t

        # 3) Build Sample-Accurate Audio Tracks (Voice Track + SFX/Bed Stem)
        total_samples = int(math.ceil(total_dur * SR))
        voice_mix = np.zeros((total_samples, 2), dtype=np.float32)
        sfx_bed_mix = _synth_ambient_bed(total_dur)[:total_samples]

        whoosh = _synth_whoosh()
        click_sfx = _synth_click()
        chime = _synth_chime()

        def _add_audio(buf: np.ndarray, sample: np.ndarray, at_sec: float, gain: float = 1.0):
            s0 = int(round(at_sec * SR))
            if s0 < 0 or s0 >= len(buf):
                return
            end = min(len(buf), s0 + len(sample))
            buf[s0:end] += sample[:end - s0] * gain

        # Place voice segments, tamed -8 dB whooshes (>=2.2s apart), UI clicks, and chimes
        srt_entries = []
        srt_idx = 1
        last_whoosh_t = -10.0
        whoosh_gain = 0.85 * (10 ** (-8.0 / 20.0))  # -8 dB lower than v1
        for i, blk in enumerate(timeline):
            if i > 0:
                w_t = max(0.0, blk["start_t"] - 0.14)
                if w_t - last_whoosh_t >= 2.2:
                    _add_audio(sfx_bed_mix, whoosh, w_t, gain=whoosh_gain)
                    last_whoosh_t = w_t
            if blk["vo_id"]:
                seg = segs[blk["vo_id"]]
                vo_start = blk["start_t"] + blk["vo_offset"]
                vo_arr = _read_wav_stereo(seg["wav"])
                _add_audio(voice_mix, vo_arr, vo_start, gain=1.0)
                # Build chunked SRT entries
                for ch in _build_caption_chunks(seg["words"], chunk_size=8, source_text=seg["text"]):
                    c_st = vo_start + ch["start"]
                    c_en = min(blk["end_t"], vo_start + ch["end"])
                    txt = " ".join(w.get("display", w["text"]) for w in ch["words"])
                    srt_entries.append(f"{srt_idx}\n{_fmt_srt_ts(c_st)} --> {_fmt_srt_ts(c_en)}\n{txt}\n")
                    srt_idx += 1
            if blk["kind"] == "app":
                cinfo = clips_info[blk["clip"]]
                for ck_t in cinfo["clicks"]:
                    if 0.05 < ck_t < blk["dur"] - 0.1:
                        _add_audio(sfx_bed_mix, click_sfx, blk["start_t"] + ck_t, gain=0.95)
            if blk["id"] in ("B04_app_overview_rulebook", "B10_close"):
                chime_t = blk["start_t"] + (blk["dur"] * 0.58 if blk["id"] == "B04_app_overview_rulebook" else blk["dur"] - 3.0)
                _add_audio(sfx_bed_mix, chime, chime_t, gain=0.75)

        # Save SFX+Ambient stem + Full Voiceover stem
        bed_wav = ASSETS_DIR / "sfx_music_bed.wav"
        vo_wav = tmp_dir / "full_voiceover.wav"
        _write_wav(bed_wav, sfx_bed_mix)
        _write_wav(vo_wav, voice_mix)

        # Duck SFX/Ambient bed cleanly under Voiceover using FFmpeg sidechaincompress + loudnorm
        mixed_audio = tmp_dir / "master_audio.m4a"
        subprocess.run(
            [
                FFMPEG, "-y",
                "-i", str(vo_wav),
                "-i", str(bed_wav),
                "-filter_complex",
                "[1:a][0:a]sidechaincompress=threshold=0.015:ratio=6:attack=35:release=320[ducked];"
                "[0:a][ducked]amix=inputs=2:duration=first:weights=1.0 0.72:normalize=0,"
                "loudnorm=I=-15.5:TP=-1.5:LRA=7[aout]",
                "-map", "[aout]",
                "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
                str(mixed_audio),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 4) Render Video Frames Stream Directly into H.264 MP4
        raw_video_mp4 = tmp_dir / "video_only.mp4"
        ff_proc = subprocess.Popen(
            [
                FFMPEG, "-y",
                "-f", "rawvideo", "-vcodec", "rawvideo",
                "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
                "-i", "-",
                "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
                str(raw_video_mp4),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        kinetic_html = tmp_dir / "kinetic.html"
        kinetic_html.write_text(KINETIC_HTML, encoding="utf-8")

        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=EDGE_EXE, headless=True)
            kpage = browser.new_page(viewport={"width": W, "height": H})
            kpage.goto(kinetic_html.as_uri(), wait_until="load")

            for blk in timeline:
                n_frames = max(1, int(round(blk["dur"] * FPS)))
                vo_chunks = []
                if blk["vo_id"]:
                    vo_chunks = _build_caption_chunks(segs[blk["vo_id"]]["words"], chunk_size=7, source_text=segs[blk["vo_id"]]["text"])

                if blk["kind"] == "kinetic":
                    for fi in range(n_frames):
                        t_loc = fi / FPS
                        kpage.evaluate(
                            "([sid, t, d, dat]) => window.renderScene(sid, t, d, dat)",
                            [blk["scene"], t_loc, blk["dur"], blk["data"]],
                        )
                        jpeg_bytes = kpage.screenshot(type="jpeg", quality=93)
                        frame_im = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")
                        # Burn synced lower-third caption pill ONLY during kinetic scenes
                        if blk["vo_id"] and not (blk["scene"] == "close" and t_loc >= blk["dur"] - 2.6):
                            t_rel_vo = t_loc - blk["vo_offset"]
                            for ch in vo_chunks:
                                if ch["start"] - 0.05 <= t_rel_vo <= ch["end"] + 0.05:
                                    frame_im = _draw_caption_pill(frame_im, ch, t_rel_vo)
                                    break
                        ff_proc.stdin.write(frame_im.tobytes())
                else:
                    # Stream decoded Playwright webm from exact prep_offset (trimmed after target DOM painted!)
                    cinfo = clips_info[blk["clip"]]
                    prep_off = float(cinfo.get("prep_offset", 0.0))
                    dec_proc = subprocess.Popen(
                        [
                            FFMPEG, "-v", "error",
                            "-ss", f"{prep_off:.3f}",
                            "-i", str(cinfo["path"]),
                            "-vf", f"fps={FPS},scale={W}:{H}",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                    frame_bytes_len = W * H * 3

                    # Configure EarnEdits zoom window + floating callout per clip
                    if blk["clip"] == "clip_a":
                        rb_t = float(cinfo.get("rulebook_visible_t", blk["dur"] * 0.45))
                        z_start = max(rb_t + 0.40, blk["dur"] * 0.56)
                        z_end, z_max = blk["dur"] * 0.94, 1.20
                        fx, fy = cinfo["focus"]
                        callout = _make_callout_overlay(
                            "LOCKED RULES · 10/10 CHECKS PASSED",
                            target_xy=(fx, fy),
                            badge_xy=(fx - 460, fy + 150),
                            accent_hex=C_MINT,
                            zoom_cx=fx, zoom_cy=fy, zoom_scale=z_max,
                        )
                    elif blk["clip"] == "clip_b":
                        z_start, z_end, z_max = blk["dur"] * 0.34, blk["dur"] * 0.92, 1.24
                        evb = cinfo["ev_box"]
                        fx = (evb["x"] + evb["width"] * 0.5) if evb else 1480.0
                        fy = 390.0
                        cb = cinfo["comm_box"]
                        tx = (cb["x"] + cb["width"] * 0.5) if cb else 1350.0
                        ty = (cb["y"] + cb["height"] * 0.5) if cb else 430.0
                        callout = _make_callout_overlay(
                            "COMMERCIAL ₹150 + GST ₹7.50 · CLAUSE 5.3 P.2",
                            target_xy=(tx, ty),
                            badge_xy=(990.0, 22.0),
                            accent_hex=C_MINT,
                            zoom_cx=fx, zoom_cy=fy, zoom_scale=z_max,
                        )
                    elif blk["clip"] == "clip_c":
                        z_start, z_end, z_max = blk["dur"] * 0.25, blk["dur"] * 0.90, 1.22
                        zb = cinfo["zone_box"]
                        fx = (zb["x"] + zb["width"] * 0.75) if zb else 760.0
                        fy = (zb["y"] + zb["height"] * 0.45) if zb else 480.0
                        callout = _make_callout_overlay(
                            "PAUSES ON GAPS & OCR · HUMAN SIGN-OFF",
                            target_xy=(fx - 120, fy),
                            badge_xy=(980.0, 150.0),
                            accent_hex=C_AMBER,
                            zoom_cx=fx, zoom_cy=fy, zoom_scale=z_max,
                        )
                    else:  # clip_d
                        z_start, z_end, z_max = 0.45, 3.45, 1.20
                        rb = cinfo["realized_box"]
                        fx = (rb["x"] + rb["width"] * 0.5) if rb else 1120.0
                        fy = (rb["y"] + rb["height"] * 0.5) if rb else 280.0
                        callout = _make_callout_overlay(
                            "₹3,000 CN ≠ ₹1,500 CASH REALIZED → ₹300 FEE",
                            target_xy=(fx, fy),
                            badge_xy=(640.0, 78.0),
                            accent_hex=C_MINT,
                            zoom_cx=fx, zoom_cy=fy, zoom_scale=z_max,
                        )

                    last_im: Image.Image | None = None
                    for fi in range(n_frames):
                        t_loc = fi / FPS
                        buf = dec_proc.stdout.read(frame_bytes_len)
                        if len(buf) == frame_bytes_len:
                            im = Image.frombytes("RGB", (W, H), buf)
                            last_im = im
                        elif last_im is not None:
                            im = last_im.copy()
                        else:
                            raise RuntimeError(f"No decoded frames from {cinfo['path']}")

                        # Compute smooth ease-in/out EarnEdits zoom
                        zoom = 1.0
                        badge_alpha = 0.0
                        if z_start <= t_loc <= z_end:
                            ramp = 0.48
                            if t_loc < z_start + ramp:
                                p_z = _ease_out_cubic((t_loc - z_start) / ramp)
                            elif t_loc > z_end - ramp:
                                p_z = _ease_out_cubic((z_end - t_loc) / ramp)
                            else:
                                p_z = 1.0
                            zoom = 1.0 + (z_max - 1.0) * p_z
                            badge_alpha = max(0.0, min(1.0, (p_z - 0.35) / 0.65))

                        if zoom > 1.002:
                            cw = W / zoom
                            ch = H / zoom
                            x0 = max(0.0, min(W - cw, fx - cw * 0.5))
                            y0 = max(0.0, min(H - ch, fy - ch * 0.5))
                            im = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.Resampling.BILINEAR)

                        if badge_alpha > 0.05:
                            ov = callout.copy()
                            if badge_alpha < 0.99:
                                alpha_band = ov.getchannel("A").point(lambda a: int(a * badge_alpha))
                                ov.putalpha(alpha_band)
                            rgba = im.convert("RGBA")
                            rgba.alpha_composite(ov)
                            im = rgba.convert("RGB")

                        ff_proc.stdin.write(im.tobytes())
                    dec_proc.stdout.close()
                    dec_proc.terminate()
                    dec_proc.wait()

            browser.close()

        ff_proc.stdin.close()
        ret = ff_proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg video encode failed with code {ret}")

        # 5) Mux H.264 Video + Normalized Stereo AAC Audio into Final MP4
        mp4_out = PRES_DIR / "clauseaudit_demo.mp4"
        subprocess.run(
            [
                FFMPEG, "-y",
                "-i", str(raw_video_mp4),
                "-i", str(mixed_audio),
                "-c:v", "copy", "-c:a", "copy",
                "-shortest", "-movflags", "+faststart",
                str(mp4_out),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # 6) Save Captions, Storyboard, Shots Manifest & 1-Command Human Voiceover Swap Script
        (PRES_DIR / "captions.srt").write_text("\n".join(srt_entries), encoding="utf-8")
        shots_manifest = [
            {
                "shot_index": idx,
                "id": b["id"],
                "label": b["label"],
                "kind": b["kind"],
                "start_sec": round(b["start_t"], 2),
                "end_sec": round(b["end_t"], 2),
                "duration_sec": b["dur"],
                "narration": segs[b["vo_id"]]["text"] if b["vo_id"] else "",
            }
            for idx, b in enumerate(timeline, 1)
        ]
        (PRES_DIR / "shots.json").write_text(
            json.dumps({"duration_sec": round(total_dur, 2), "resolution": "1920x1080", "fps": FPS, "shots": shots_manifest}, indent=2),
            encoding="utf-8",
        )

        sb_lines = [
            "# ClauseAudit — 90-Second EarnEdits Demo Storyboard\n",
            f"- Resolution: `1920x1080` (`16:9`), `{FPS} fps`, H.264 + AAC Stereo\n",
            f"- Total Duration: `{total_dur:.2f} seconds`\n\n",
            "| Shot | Timecode | Duration | Visual | Voiceover |\n",
            "|---|---|---:|---|---|\n",
        ]
        for s in shots_manifest:
            vo_txt = s["narration"] or "*(Chapter transition stinger + whoosh SFX)*"
            sb_lines.append(f"| {s['label']} | `{s['start_sec']:05.2f}s – {s['end_sec']:05.2f}s` | {s['duration_sec']:.2f}s | `{s['kind']}` | {vo_txt} |\n")
        (PRES_DIR / "STORYBOARD.md").write_text("".join(sb_lines), encoding="utf-8")

        swap_ps1 = f"""<#
.SYNOPSIS
Swap your own recorded microphone voiceover (e.g. my_voice.mp3 or .wav) into presentation/clauseaudit_demo.mp4
while keeping the exact 1920x1080 video, SFX transitions, and ducked -22 dB ambient bed.
.EXAMPLE
.\\presentation\\voiceover_swap.ps1 -VoiceFile .\\my_voice.mp3
#>
param(
    [Parameter(Mandatory=$true)]
    [string]$VoiceFile,
    [string]$OutVideo = "presentation\\clauseaudit_demo_custom_vo.mp4"
)

$ffmpeg = "{FFMPEG}"
if (-not (Test-Path $ffmpeg)) {{ $ffmpeg = "ffmpeg" }}
$video = "presentation\\clauseaudit_demo.mp4"
$bed = "presentation\\assets\\sfx_music_bed.wav"

if (-not (Test-Path $VoiceFile)) {{ throw "VoiceFile not found: $VoiceFile" }}
if (-not (Test-Path $video)) {{ throw "Base video not found: $video" }}
if (-not (Test-Path $bed)) {{ throw "SFX/ambient bed not found: $bed" }}

& $ffmpeg -y `
  -i $video `
  -i $VoiceFile `
  -i $bed `
  -filter_complex "[1:a]aresample=44100,aformat=channel_layouts=stereo[vo];[2:a][vo]sidechaincompress=threshold=0.015:ratio=6:attack=35:release=320[ducked];[vo][ducked]amix=inputs=2:duration=longest:weights=1.0 0.72:normalize=0,loudnorm=I=-15.5:TP=-1.5:LRA=7[aout]" `
  -map 0:v:0 -map "[aout]" `
  -c:v copy -c:a aac -b:a 192k -ar 44100 -ac 2 -shortest -movflags +faststart $OutVideo

if ($LASTEXITCODE -eq 0) {{
    Write-Host "Swapped voiceover successfully -> $OutVideo" -ForegroundColor Green
}}
"""
        (PRES_DIR / "voiceover_swap.ps1").write_text(swap_ps1, encoding="utf-8")

        probe = subprocess.run(
            [FFPROBE, "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height,r_frame_rate,duration,channels,sample_rate", "-of", "json", str(mp4_out)],
            check=True,
            capture_output=True,
            text=True,
        )
        return {
            "mp4_path": str(mp4_out),
            "duration_sec": round(total_dur, 2),
            "size_mb": round(mp4_out.stat().st_size / (1024 * 1024), 2),
            "ffprobe": json.loads(probe.stdout),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    print(json.dumps(build_demo_video(), indent=2))
