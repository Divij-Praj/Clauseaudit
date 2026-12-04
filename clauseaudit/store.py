"""SQLite persistent audit firm store: contracts cache, idempotent runs, decisions, Rule IR state & recovery ledger."""
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


DEFAULT_CLIENTS = [
    ("vedic-naturals", "Vedic Naturals D2C Pvt Ltd", "08AABCV2910M1Z4"),
    ("bharat-auto", "Bharat Precision Auto Components", "27AABCB8821K1Z9"),
]


class AuditStore:
    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self._init_schema()

    def _init_schema(self):
        with self._lock, self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS clients (
                    client_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    gstin TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS contract_cache (
                    contract_sha256 TEXT NOT NULL,
                    mode_key TEXT NOT NULL,
                    ast_json TEXT NOT NULL,
                    latency_ms REAL DEFAULT 0,
                    tokens INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (contract_sha256, mode_key)
                );
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    client_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    response_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_inputs (
                    run_id TEXT PRIMARY KEY,
                    csv_bytes BLOB NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_runs_idemp ON runs(client_id, idempotency_key);
                CREATE TABLE IF NOT EXISTS findings (
                    finding_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    line_id TEXT NOT NULL,
                    human_decision TEXT DEFAULT '',
                    investigation_json TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS traces (
                    trace_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL,
                    ref_id TEXT NOT NULL,
                    step TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    status TEXT NOT NULL,
                    latency_ms REAL DEFAULT 0,
                    tokens INTEGER DEFAULT 0,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            for cid, name, gstin in DEFAULT_CLIENTS:
                self.conn.execute(
                    "INSERT OR IGNORE INTO clients(client_id, name, gstin, created_at) VALUES (?,?,?,?)",
                    (cid, name, gstin, _now()),
                )

    def list_clients(self) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.conn.execute("SELECT client_id, name, gstin FROM clients ORDER BY created_at").fetchall()]

    def get_client(self, client_id: str) -> dict | None:
        with self._lock:
            r = self.conn.execute("SELECT client_id, name, gstin FROM clients WHERE client_id=?", (client_id,)).fetchone()
            return dict(r) if r else None

    def get_cached_contract(self, contract_sha256: str, mode_key: str) -> dict | None:
        with self._lock:
            r = self.conn.execute(
                "SELECT ast_json FROM contract_cache WHERE contract_sha256=? AND mode_key=?",
                (contract_sha256, mode_key),
            ).fetchone()
            return json.loads(r["ast_json"]) if r else None

    def save_cached_contract(self, contract_sha256: str, mode_key: str, ast_dict: dict, latency_ms: float, tokens: int):
        with self._lock, self.conn:
            self.conn.execute(
                """INSERT OR REPLACE INTO contract_cache(contract_sha256, mode_key, ast_json, latency_ms, tokens, created_at)
                   VALUES (?,?,?,?,?,?)""",
                (contract_sha256, mode_key, json.dumps(ast_dict), latency_ms, tokens, _now()),
            )

    def find_idempotent_run(self, client_id: str, idempotency_key: str) -> dict | None:
        if not idempotency_key:
            return None
        with self._lock:
            r = self.conn.execute(
                "SELECT run_id FROM runs WHERE client_id=? AND idempotency_key=? ORDER BY created_at DESC LIMIT 1",
                (client_id, idempotency_key),
            ).fetchone()
            if not r:
                return None
            data = self.load_run(r["run_id"])
            if data:
                data["idempotent_hit"] = True
            return data

    def save_run(self, payload: dict, traces: list[dict], csv_bytes: bytes | None = None):
        run_id = payload["run_id"]
        now = _now()
        with self._lock, self.conn:
            for f in payload.get("findings", []):
                self.conn.execute(
                    """INSERT INTO findings(finding_id, run_id, line_id, human_decision, investigation_json, updated_at)
                       VALUES (?,?,?,?,?,?)""",
                    (
                        f["finding_id"], run_id, f["line_id"],
                        f.get("human_decision") or "",
                        json.dumps(f["investigation"]) if f.get("investigation") else "",
                        now,
                    ),
                )
            for tr in traces:
                self.conn.execute(
                    """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (
                        run_id, tr["ref_id"], tr["step"], tr["actor"], tr["status"],
                        tr.get("latency_ms", 0.0), tr.get("tokens", 0), json.dumps(tr.get("detail", {})), now,
                    ),
                )
            payload["traces"] = self._list_traces_locked(run_id)
            self.conn.execute(
                "INSERT INTO runs(run_id, client_id, idempotency_key, created_at, response_json) VALUES (?,?,?,?,?)",
                (run_id, payload["client"]["client_id"], payload.get("idempotency_key", ""), now, json.dumps(payload)),
            )
            if csv_bytes is not None:
                self.conn.execute(
                    "INSERT OR REPLACE INTO run_inputs(run_id, csv_bytes) VALUES (?,?)",
                    (run_id, csv_bytes),
                )

    def get_run_csv(self, run_id: str) -> bytes | None:
        with self._lock:
            r = self.conn.execute("SELECT csv_bytes FROM run_inputs WHERE run_id=?", (run_id,)).fetchone()
            return bytes(r["csv_bytes"]) if r else None

    def replace_run_payload(self, run_id: str, payload: dict, extra_traces: list[dict] | None = None):
        now = _now()
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM findings WHERE run_id=?", (run_id,))
            for f in payload.get("findings", []):
                self.conn.execute(
                    """INSERT INTO findings(finding_id, run_id, line_id, human_decision, investigation_json, updated_at)
                       VALUES (?,?,?,?,?,?)""",
                    (
                        f["finding_id"], run_id, f["line_id"],
                        f.get("human_decision") or "",
                        json.dumps(f["investigation"]) if f.get("investigation") else "",
                        now,
                    ),
                )
            for tr in extra_traces or []:
                self.conn.execute(
                    """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (
                        run_id, tr["ref_id"], tr["step"], tr["actor"], tr["status"],
                        tr.get("latency_ms", 0.0), tr.get("tokens", 0), json.dumps(tr.get("detail", {})), now,
                    ),
                )
            payload["traces"] = self._list_traces_locked(run_id)
            self.conn.execute("UPDATE runs SET response_json=? WHERE run_id=?", (json.dumps(payload), run_id))

    def _list_traces_locked(self, run_id: str) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM traces WHERE run_id=? ORDER BY trace_id ASC", (run_id,)).fetchall()
        return [
            {
                "trace_id": r["trace_id"],
                "run_id": r["run_id"],
                "ref_id": r["ref_id"],
                "step": r["step"],
                "actor": r["actor"],
                "status": r["status"],
                "latency_ms": r["latency_ms"],
                "tokens": r["tokens"],
                "detail": json.loads(r["detail_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def load_run(self, run_id: str) -> dict | None:
        with self._lock:
            r = self.conn.execute("SELECT response_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not r:
                return None
            data = json.loads(r["response_json"])
            fmap = {
                fr["finding_id"]: dict(fr)
                for fr in self.conn.execute(
                    "SELECT finding_id, human_decision, investigation_json FROM findings WHERE run_id=?", (run_id,)
                ).fetchall()
            }
            for f in data.get("findings", []):
                row = fmap.get(f["finding_id"])
                if row:
                    f["human_decision"] = row["human_decision"] or None
                    f["investigation"] = json.loads(row["investigation_json"]) if row["investigation_json"] else None
            data["traces"] = self._list_traces_locked(run_id)
            return data

    def load_latest_run(self, client_id: str) -> dict | None:
        with self._lock:
            r = self.conn.execute(
                "SELECT run_id FROM runs WHERE client_id=? ORDER BY created_at DESC LIMIT 1", (client_id,)
            ).fetchone()
            return self.load_run(r["run_id"]) if r else None

    def get_finding(self, finding_id: str) -> tuple[dict, dict] | None:
        with self._lock:
            r = self.conn.execute("SELECT run_id FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
            if not r:
                return None
            run = self.load_run(r["run_id"])
            if not run:
                return None
            f = next((x for x in run["findings"] if x["finding_id"] == finding_id), None)
            return (f, run) if f else None

    def save_human_decision(self, finding_id: str, decision: str) -> dict | None:
        with self._lock, self.conn:
            r = self.conn.execute("SELECT run_id, line_id FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
            if not r:
                return None
            self.conn.execute("UPDATE findings SET human_decision=?, updated_at=? WHERE finding_id=?", (decision, _now(), finding_id))
            self.conn.execute(
                """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (r["run_id"], r["line_id"], "HUMAN_DECISION", "HUMAN", decision, 0.0, 0, json.dumps({"finding_id": finding_id}), _now()),
            )
            return {"finding_id": finding_id, "human_decision": decision}

    def save_investigation(self, finding_id: str, investigation: dict, olostep_calls: int = 0, llm_calls: int = 0):
        with self._lock, self.conn:
            r = self.conn.execute("SELECT run_id, line_id FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
            if not r:
                return
            self.conn.execute(
                "UPDATE findings SET investigation_json=?, updated_at=? WHERE finding_id=?",
                (json.dumps(investigation), _now(), finding_id),
            )
            for st in investigation.get("steps", []):
                actor = "OLOSTEP" if "external" in st["tool"] and any(
                    c.get("source") == "olostep" for c in investigation.get("citations", [])
                ) else ("CLAUDE_AGENT" if "llm" in investigation.get("mode", "") else "RULE")
                self.conn.execute(
                    """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (r["run_id"], r["line_id"], f"AGENT:{st['tool']}", actor, "OK", st.get("latency_ms", 0.0), 0, json.dumps({"summary": st.get("summary", "")}), _now()),
                )

    def update_dispute_state(self, run_id: str, dispatch_status: str | None = None, reply_obj: dict | None = None):
        with self._lock, self.conn:
            r = self.conn.execute("SELECT response_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not r:
                return None
            data = json.loads(r["response_json"])
            dp = data.get("dispute_pack")
            if dp:
                if dispatch_status:
                    dp["dispatch_status"] = dispatch_status
                    dp["recovery_stage"] = "SUBMITTED"
                    data["economics"]["recovery_stage"] = "SUBMITTED"
                    self.conn.execute(
                        """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (run_id, dp["dispute_id"], "DISPUTE_DISPATCH", "WEBHOOK" if "WEBHOOK" in dispatch_status else "RULE", dispatch_status, 0.0, 0, "{}", _now()),
                    )
                if reply_obj:
                    dp["reply"] = reply_obj
                    cls = reply_obj["class"]
                    if cls == "CN_ISSUED":
                        rec = float(reply_obj.get("recovered_amount") or 0.0) or dp["total_overcharge"]
                        dp["recovery_stage"] = "CN_ISSUED"
                        dp["cn_issued_amount"] = round(rec, 2)
                        dp["firm_contingency_pending"] = round(rec * 0.20, 2)
                        # Credit note issued != cash realized yet! Wait for settlement utilization.
                        dp["cash_realized_amount"] = 0.0
                        dp["firm_contingency_earned"] = 0.0
                        dp["credit_note_recovered"] = round(rec, 2)
                        dp["dispatch_status"] = f"CN Issued ({reply_obj.get('cn_no') or 'Ref'}) · Pending Settlement"
                    elif cls == "ACCEPTED":
                        rec = float(reply_obj.get("recovered_amount") or 0.0) or dp["total_overcharge"]
                        dp["recovery_stage"] = "VENDOR_ACCEPTED"
                        dp["cn_issued_amount"] = round(rec, 2)
                        dp["firm_contingency_pending"] = round(rec * 0.20, 2)
                        dp["dispatch_status"] = "Vendor Accepted · Awaiting Credit Note"
                    elif cls == "CONTESTED":
                        dp["recovery_stage"] = "SUBMITTED"
                        dp["cn_issued_amount"] = 0.0
                        dp["firm_contingency_pending"] = 0.0
                        dp["cash_realized_amount"] = 0.0
                        dp["firm_contingency_earned"] = 0.0
                        dp["credit_note_recovered"] = 0.0
                        dp["dispatch_status"] = "Contested by Vendor · Partner Escalation"

                    data["economics"]["recovery_stage"] = dp["recovery_stage"]
                    data["economics"]["cn_issued_amount"] = dp["cn_issued_amount"]
                    data["economics"]["cash_realized_amount"] = dp["cash_realized_amount"]
                    data["economics"]["firm_contingency_pending"] = dp["firm_contingency_pending"]
                    data["economics"]["firm_contingency_earned"] = dp["firm_contingency_earned"]
                    data["economics"]["recovered_amount"] = dp["cash_realized_amount"]
                    self.conn.execute(
                        """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (run_id, dp["dispute_id"], "VENDOR_DISPUTE_REPLY", "CLAUDE_AGENT" if "llm" in reply_obj.get("method", "") else "WEBHOOK", cls, 0.0, 0, json.dumps(reply_obj), _now()),
                    )
                self.conn.execute("UPDATE runs SET response_json=? WHERE run_id=?", (json.dumps(data), run_id))
            return self.load_run(run_id)

    def reconcile_credit_note(self, run_id: str, settlement_ref: str = "NEFT-SETTLE-2026-11", realized_amount: float | None = None):
        with self._lock, self.conn:
            r = self.conn.execute("SELECT response_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not r:
                return None
            data = json.loads(r["response_json"])
            dp = data.get("dispute_pack")
            if not dp:
                return None
            amt = float(realized_amount) if realized_amount and realized_amount > 0 else float(
                dp.get("cn_issued_amount") or dp["total_overcharge"]
            )
            amt = round(amt, 2)
            fee = round(amt * 0.20, 2)
            dp["recovery_stage"] = "FEE_EARNED"
            dp["settlement_ref"] = settlement_ref
            dp["cn_issued_amount"] = max(amt, float(dp.get("cn_issued_amount") or 0.0))
            dp["cash_realized_amount"] = amt
            dp["credit_note_recovered"] = amt
            dp["firm_contingency_pending"] = 0.0
            dp["firm_contingency_earned"] = fee
            dp["dispatch_status"] = f"Cash Realized & Settled ({settlement_ref})"

            econ = data["economics"]
            econ["recovery_stage"] = "FEE_EARNED"
            econ["cn_issued_amount"] = dp["cn_issued_amount"]
            econ["cash_realized_amount"] = amt
            econ["recovered_amount"] = amt
            econ["firm_contingency_pending"] = 0.0
            econ["firm_contingency_earned"] = fee

            self.conn.execute(
                """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (run_id, settlement_ref, "CREDIT_NOTE_RECONCILED", "FINANCE_LEDGER", "FEE_EARNED", 0.0, 0,
                 json.dumps({"cash_realized": amt, "firm_fee_20pct": fee}), _now()),
            )
            self.conn.execute("UPDATE runs SET response_json=? WHERE run_id=?", (json.dumps(data), run_id))
            return self.load_run(run_id)
