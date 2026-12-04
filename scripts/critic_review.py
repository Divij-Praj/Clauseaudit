"""Automated Red-Team Critic & Prompt Packet Generator for OpenAI / ChatGPT analysis of ClauseAudit."""
import argparse
import json
import os
import sys

import httpx

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

KEY_SOURCE_FILES = [
    "clauseaudit/ast_schema.py",
    "clauseaudit/gst_engine.py",
    "clauseaudit/compiler.py",
    "clauseaudit/verifier.py",
    "clauseaudit/auditor.py",
    "clauseaudit/cbic_verify.py",
    "clauseaudit/disputes.py",
    "clauseaudit/store.py",
    "clauseaudit/pipeline.py",
    "api.py",
    "scripts/evaluate.py",
    "results/benchmark_summary.json",
]

SYSTEM_PROMPT = (
    "You are a ruthless FinTech Staff Engineer, Indian Chartered Accountant (CBIC GST specialist), "
    "Enterprise CFO buyer, and Homingo Hackathon Judge. Zero flattery. Cite exact files, functions, "
    "edge cases, security gaps, Indian GST nuances (SAC 996511 vs 996812, 2025-09-22 GTA reform), "
    "statistical validation gaps, and prioritize actionable P0/P1 fixes."
)


def build_critic_packet(root: str = ROOT, max_chars_per_file: int = 14000) -> str:
    sections = [
        "# ClauseAudit Red-Team Review Packet\n",
        "Inspect the code and benchmarks below carefully and produce a prioritized technical, tax, security, and commercial critique.\n",
    ]
    for rel in KEY_SOURCE_FILES:
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            continue
        txt = open(path, encoding="utf-8", errors="replace").read()
        if len(txt) > max_chars_per_file:
            txt = txt[:max_chars_per_file] + "\n... [truncated]"
        ext = "json" if rel.endswith(".json") else "python"
        sections.append(f"## File: `{rel}`\n```{ext}\n{txt}\n```\n")
    return "\n".join(sections)


def call_openai_critic(packet: str, model: str, api_key: str) -> str:
    resp = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": packet},
            ],
        },
        timeout=90.0,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def main():
    parser = argparse.ArgumentParser(description="Run OpenAI red-team critic or dump ChatGPT review packet.")
    parser.add_argument("--model", default=os.environ.get("OPENAI_CRITIC_MODEL", "gpt-4.1"))
    parser.add_argument("--dump-prompt", action="store_true", help="Write full packet to results/chatgpt_review_packet.md without calling OpenAI API.")
    parser.add_argument("--out", default=os.path.join(ROOT, "results", "critic_review.md"))
    args = parser.parse_args()

    packet = build_critic_packet(ROOT)
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()

    if args.dump_prompt or not api_key:
        out_pkt = os.path.join(ROOT, "results", "chatgpt_review_packet.md")
        os.makedirs(os.path.dirname(out_pkt), exist_ok=True)
        with open(out_pkt, "w", encoding="utf-8") as fh:
            fh.write(f"### SYSTEM PROMPT\n{SYSTEM_PROMPT}\n\n---\n\n{packet}")
        print(json.dumps({"mode": "packet_dumped", "path": out_pkt, "bytes": len(packet)}, indent=2))
        if not api_key and not args.dump_prompt:
            print("Note: OPENAI_API_KEY not set — wrote offline packet to results/chatgpt_review_packet.md.", file=sys.stderr)
        return

    review = call_openai_critic(packet, args.model, api_key)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(review)
    print(f"Saved OpenAI critic review ({args.model}) to {args.out}")


if __name__ == "__main__":
    main()
