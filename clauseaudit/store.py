"""SQLite transactional persistence: UNIQUE idempotency, tenant isolation, append-only 12-stage Decimal recovery ledger."""
import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from .disputes import validate_settlement_ref


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _d(v: float | str | Decimal | None) -> Decimal:
    cleaned = str(v if v is not None else 0).replace(",", "").strip() or "0"
    return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


DEFAULT_CLIENTS = [
    ("vedic-naturals", "Vedic Naturals D2C Pvt Ltd", "08AABCV2910M1Z4"),
    ("bharat-auto", "Bharat Precision Auto Components", "27AABCB8821K1Z9"),
]


class AuditStore:
    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.db_path = db_path
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(db_path, check_same_thread=False, timeout=15.0, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA busy_timeout=5000;")
        self._init_schema()

    def _init_schema(self):
        with self._lock:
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
                    is_demo INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL,
                    response_json TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS uq_runs_client_idemp ON runs(client_id, idempotency_key);
                CREATE TABLE IF NOT EXISTS run_inputs (
                    run_id TEXT PRIMARY KEY,
                    csv_bytes BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS findings (
                    finding_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    line_id TEXT NOT NULL,
                    human_decision TEXT DEFAULT '',
                    investigation_json TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS recovery_events (
                    event_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    client_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    amount_str TEXT NOT NULL,
                    reference_no TEXT NOT NULL,
                    note TEXT DEFAULT '',
                    event_idemp_key TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS uq_recovery_event_idemp ON recovery_events(run_id, event_idemp_key);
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
            # Safe forward migration if inspecting older DB files
            cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(runs)").fetchall()}
            if "is_demo" not in cols:
                self.conn.execute("ALTER TABLE runs ADD COLUMN is_demo INTEGER DEFAULT 0")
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
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                self.conn.execute(
                    """INSERT OR REPLACE INTO contract_cache(contract_sha256, mode_key, ast_json, latency_ms, tokens, created_at)
                       VALUES (?,?,?,?,?,?)""",
                    (contract_sha256, mode_key, json.dumps(ast_dict), latency_ms, tokens, _now()),
                )
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def find_idempotent_run(self, client_id: str, idempotency_key: str) -> dict | None:
        if not idempotency_key:
            return None
        with self._lock:
            r = self.conn.execute(
                "SELECT run_id FROM runs WHERE client_id=? AND idempotency_key=? LIMIT 1",
                (client_id, idempotency_key),
            ).fetchone()
            if not r:
                return None
            data = self.load_run(r["run_id"])
            if data:
                data["idempotent_hit"] = True
            return data

    def save_run(self, payload: dict, traces: list[dict], csv_bytes: bytes | None = None) -> dict:
        run_id = payload["run_id"]
        client_id = payload["client"]["client_id"]
        idemp_key = payload.get("idempotency_key", "") or run_id
        is_demo = 1 if payload.get("is_demo") else 0
        now = _now()
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                # Inside lock, check unique idempotency first
                dup = self.conn.execute(
                    "SELECT run_id FROM runs WHERE client_id=? AND idempotency_key=? LIMIT 1",
                    (client_id, idemp_key),
                ).fetchone()
                if dup:
                    self.conn.execute("ROLLBACK")
                    winner = self.load_run(dup["run_id"])
                    if winner:
                        winner["idempotent_hit"] = True
                        return winner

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
                    "INSERT INTO runs(run_id, client_id, idempotency_key, is_demo, created_at, response_json) VALUES (?,?,?,?,?,?)",
                    (run_id, client_id, idemp_key, is_demo, now, json.dumps(payload)),
                )
                if csv_bytes is not None:
                    self.conn.execute("INSERT OR REPLACE INTO run_inputs(run_id, csv_bytes) VALUES (?,?)", (run_id, csv_bytes))
                self.conn.execute("COMMIT")
            except sqlite3.IntegrityError:
                self.conn.execute("ROLLBACK")
                winner = self.find_idempotent_run(client_id, idemp_key)
                if winner:
                    return winner
                raise
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
        return self.load_run(run_id) or payload

    def reset_demo_runs(self, client_id: str | None = None) -> int:
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                q = "SELECT run_id FROM runs WHERE is_demo=1" + (" AND client_id=?" if client_id else "")
                rids = [r["run_id"] for r in self.conn.execute(q, (client_id,) if client_id else ()).fetchall()]
                for rid in rids:
                    self.conn.execute("DELETE FROM findings WHERE run_id=?", (rid,))
                    self.conn.execute("DELETE FROM recovery_events WHERE run_id=?", (rid,))
                    self.conn.execute("DELETE FROM traces WHERE run_id=?", (rid,))
                    self.conn.execute("DELETE FROM run_inputs WHERE run_id=?", (rid,))
                    self.conn.execute("DELETE FROM runs WHERE run_id=?", (rid,))
                self.conn.execute("COMMIT")
                return len(rids)
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def get_run_csv(self, run_id: str) -> bytes | None:
        with self._lock:
            r = self.conn.execute("SELECT csv_bytes FROM run_inputs WHERE run_id=?", (run_id,)).fetchone()
            return bytes(r["csv_bytes"]) if r else None

    def replace_run_payload(self, run_id: str, payload: dict, extra_traces: list[dict] | None = None):
        now = _now()
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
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
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def _list_traces_locked(self, run_id: str) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM traces WHERE run_id=? ORDER BY trace_id ASC", (run_id,)).fetchall()
        return [
            {
                "trace_id": r["trace_id"], "run_id": r["run_id"], "ref_id": r["ref_id"],
                "step": r["step"], "actor": r["actor"], "status": r["status"],
                "latency_ms": r["latency_ms"], "tokens": r["tokens"],
                "detail": json.loads(r["detail_json"]), "created_at": r["created_at"],
            }
            for r in rows
        ]

    def _list_events_locked(self, run_id: str) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM recovery_events WHERE run_id=? ORDER BY created_at ASC, rowid ASC", (run_id,)).fetchall()
        return [
            {
                "event_id": r["event_id"], "event_type": r["event_type"], "stage": r["stage"],
                "amount": float(_d(r["amount_str"])), "reference_no": r["reference_no"],
                "note": r["note"], "created_at": r["created_at"],
            }
            for r in rows
        ]

    def load_run(self, run_id: str) -> dict | None:
        with self._lock:
            r = self.conn.execute("SELECT response_json, is_demo FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if not r:
                return None
            data = json.loads(r["response_json"])
            data["is_demo"] = bool(r["is_demo"])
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
            if data.get("dispute_pack"):
                data["dispute_pack"]["events"] = self._list_events_locked(run_id)
            return data

    def list_runs(self, client_id: str, include_demo: bool = True) -> list[dict]:
        with self._lock:
            q = "SELECT run_id, created_at, is_demo, response_json FROM runs WHERE client_id=?"
            if not include_demo:
                q += " AND is_demo=0"
            q += " ORDER BY created_at DESC LIMIT 25"
            out = []
            for r in self.conn.execute(q, (client_id,)).fetchall():
                d = json.loads(r["response_json"])
                out.append({
                    "run_id": r["run_id"],
                    "source_label": d.get("source_label"),
                    "is_demo": bool(r["is_demo"]),
                    "created_at": r["created_at"],
                    "counts": d.get("counts"),
                    "economics": d.get("economics"),
                })
            return out

    def load_latest_run(self, client_id: str, mode: str | None = None) -> dict | None:
        with self._lock:
            if mode == "demo":
                r = self.conn.execute("SELECT run_id FROM runs WHERE client_id=? AND is_demo=1 ORDER BY created_at DESC LIMIT 1", (client_id,)).fetchone()
            elif mode == "live":
                r = self.conn.execute("SELECT run_id FROM runs WHERE client_id=? AND is_demo=0 ORDER BY created_at DESC LIMIT 1", (client_id,)).fetchone()
            else:
                r = self.conn.execute("SELECT run_id FROM runs WHERE client_id=? ORDER BY created_at DESC LIMIT 1", (client_id,)).fetchone()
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
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                r = self.conn.execute("SELECT run_id, line_id FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
                if not r:
                    self.conn.execute("ROLLBACK")
                    return None
                self.conn.execute("UPDATE findings SET human_decision=?, updated_at=? WHERE finding_id=?", (decision, _now(), finding_id))
                self.conn.execute(
                    """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (r["run_id"], r["line_id"], "HUMAN_DECISION", "HUMAN", decision, 0.0, 0, json.dumps({"finding_id": finding_id}), _now()),
                )
                self.conn.execute("COMMIT")
                return {"finding_id": finding_id, "human_decision": decision}
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def save_investigation(self, finding_id: str, investigation: dict, olostep_calls: int = 0, llm_calls: int = 0):
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                r = self.conn.execute("SELECT run_id, line_id FROM findings WHERE finding_id=?", (finding_id,)).fetchone()
                if not r:
                    self.conn.execute("ROLLBACK")
                    return
                self.conn.execute("UPDATE findings SET investigation_json=?, updated_at=? WHERE finding_id=?", (json.dumps(investigation), _now(), finding_id))
                for st in investigation.get("steps", []):
                    actor = "OLOSTEP" if "external" in st["tool"] and any(
                        c.get("source") == "olostep" for c in investigation.get("citations", [])
                    ) else ("CLAUDE_AGENT" if "llm" in investigation.get("mode", "") else "RULE")
                    self.conn.execute(
                        """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (r["run_id"], r["line_id"], f"AGENT:{st['tool']}", actor, "OK", st.get("latency_ms", 0.0), 0, json.dumps({"summary": st.get("summary", "")}), _now()),
                    )
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def _sync_econ_from_dp(self, data: dict, dp: dict):
        fee_pct = _d(dp.get("fee_rate_pct", 20.0))
        realized = _d(dp["realized_benefit_amount"])
        cn_issued = _d(dp["cn_issued_amount"])
        pending_base = max(Decimal("0.00"), cn_issued - realized)
        fee_earned = (realized * fee_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        fee_pending = (pending_base * fee_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        dp["cash_realized_amount"] = float(realized)
        dp["credit_note_recovered"] = float(realized)
        dp["firm_contingency_earned"] = float(fee_earned)
        dp["firm_contingency_pending"] = float(fee_pending)

        econ = data["economics"]
        for k in (
            "recovery_stage", "accepted_amount", "cn_issued_amount", "cn_utilized_amount",
            "cash_refund_amount", "realized_benefit_amount", "outstanding_balance",
            "reversed_amount", "fee_invoiced_amount", "fee_paid_amount",
            "cash_realized_amount", "firm_contingency_pending", "firm_contingency_earned",
        ):
            econ[k] = dp[k]
        econ["recovered_amount"] = dp["realized_benefit_amount"]

    def update_dispute_state(self, run_id: str, dispatch_status: str | None = None, reply_obj: dict | None = None):
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                r = self.conn.execute("SELECT client_id, response_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
                if not r:
                    self.conn.execute("ROLLBACK")
                    return None
                data = json.loads(r["response_json"])
                dp = data.get("dispute_pack")
                if not dp:
                    self.conn.execute("ROLLBACK")
                    return None

                if dispatch_status:
                    dp["dispatch_status"] = dispatch_status
                    if dp["recovery_stage"] in ("CLAIM_DETECTED", "CLAIM_VALIDATED"):
                        dp["recovery_stage"] = "SUBMITTED"
                    self.conn.execute(
                        """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (run_id, dp["dispute_id"], "DISPUTE_DISPATCH", "WEBHOOK" if "WEBHOOK" in dispatch_status else "RULE", dispatch_status, 0.0, 0, "{}", _now()),
                    )

                if reply_obj:
                    dp["reply"] = reply_obj
                    cls = reply_obj["class"]
                    amt = _d(reply_obj.get("recovered_amount") or 0.0)
                    claim_total = _d(dp["total_overcharge"])
                    if amt > claim_total:
                        amt = claim_total  # Cap accepted/CN reply at disputed balance
                    if cls == "CN_ISSUED":
                        dp["recovery_stage"] = "CN_ISSUED"
                        if amt > 0:
                            new_cn = min(claim_total, _d(dp.get("cn_issued_amount")) + amt)
                            dp["cn_issued_amount"] = float(new_cn)
                            dp["accepted_amount"] = max(float(_d(dp.get("accepted_amount"))), float(new_cn))
                        dp["dispatch_status"] = f"CN Issued ({reply_obj.get('cn_no') or 'Ref'}) · Pending Utilization"
                        if reply_obj.get("cn_no"):
                            eid = f"evt_{uuid.uuid4().hex[:10]}"
                            ev_key = f"CN_ISSUED:{reply_obj['cn_no']}:{float(amt)}"
                            self.conn.execute(
                                """INSERT OR IGNORE INTO recovery_events
                                   (event_id, run_id, client_id, event_type, stage, amount_str, reference_no, note, event_idemp_key, created_at)
                                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                                (eid, run_id, r["client_id"], "CN_ISSUED", "CN_ISSUED", str(amt), reply_obj["cn_no"], reply_obj.get("summary", ""), ev_key, _now()),
                            )
                    elif cls == "ACCEPTED":
                        dp["recovery_stage"] = "VENDOR_ACCEPTED"
                        if amt > 0:
                            dp["accepted_amount"] = float(min(claim_total, _d(dp.get("accepted_amount")) + amt))
                        dp["dispatch_status"] = "Vendor Accepted · Awaiting Credit Note"
                    elif cls == "ACKNOWLEDGED":
                        if dp["recovery_stage"] in ("CLAIM_DETECTED", "CLAIM_VALIDATED", "SUBMITTED"):
                            dp["recovery_stage"] = "VENDOR_ACKNOWLEDGED"
                        dp["dispatch_status"] = "Vendor Acknowledged Receipt"
                    elif cls == "CONTESTED":
                        dp["dispatch_status"] = "Contested by Vendor · Partner Escalation"
                    else:
                        dp["dispatch_status"] = "Reply Unclear · Partner Review Required"

                    self.conn.execute(
                        """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                           VALUES (?,?,?,?,?,?,?,?,?)""",
                        (run_id, dp["dispute_id"], "VENDOR_DISPUTE_REPLY", "CLAUDE_AGENT" if "llm" in reply_obj.get("method", "") else "WEBHOOK", cls, 0.0, 0, json.dumps(reply_obj), _now()),
                    )

                self._sync_econ_from_dp(data, dp)
                self.conn.execute("UPDATE runs SET response_json=? WHERE run_id=?", (json.dumps(data), run_id))
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
            return self.load_run(run_id)

    def apply_recovery_event(
        self,
        *,
        run_id: str,
        event_type: str,
        amount: float,
        reference_no: str,
        note: str = "",
        idempotency_key: str | None = None,
    ) -> dict:
        """Append-only Decimal recovery state machine enforcing balance caps, duplicate idempotency & reversals."""
        ref_clean = validate_settlement_ref(reference_no)
        amt_d = _d(amount)
        if amt_d <= Decimal("0.00"):
            raise ValueError("Recovery event amount must be strictly greater than zero.")

        valid_events = {
            "CN_ISSUED",
            "CN_UTILIZED",
            "CASH_REFUND_RECEIVED",
            "BENEFIT_RECONCILED",
            "FEE_INVOICED",
            "FEE_PAID",
            "REVERSED",
        }
        if event_type not in valid_events:
            raise ValueError(f"Unsupported recovery event_type '{event_type}'. Allowed: {sorted(valid_events)}")

        ev_idemp = (idempotency_key or f"{event_type}:{ref_clean}:{amt_d}").strip()

        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                r = self.conn.execute("SELECT client_id, response_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
                if not r:
                    self.conn.execute("ROLLBACK")
                    raise KeyError("Audit run not found")

                dup = self.conn.execute(
                    "SELECT event_id FROM recovery_events WHERE run_id=? AND event_idemp_key=? LIMIT 1",
                    (run_id, ev_idemp),
                ).fetchone()
                if dup:
                    self.conn.execute("ROLLBACK")
                    run_now = self.load_run(run_id)
                    return {"idempotent_hit": True, "run": run_now}

                data = json.loads(r["response_json"])
                dp = data.get("dispute_pack")
                if not dp:
                    self.conn.execute("ROLLBACK")
                    raise ValueError("No active dispute pack on run.")

                total_claim = _d(dp["total_overcharge"])
                cn_issued = _d(dp.get("cn_issued_amount"))
                cn_util = _d(dp.get("cn_utilized_amount"))
                cash_ref = _d(dp.get("cash_refund_amount"))
                realized = _d(dp.get("realized_benefit_amount"))
                outstanding = _d(dp.get("outstanding_balance"))
                fee_invoiced = _d(dp.get("fee_invoiced_amount"))
                fee_paid = _d(dp.get("fee_paid_amount"))
                reversed_amt = _d(dp.get("reversed_amount"))
                fee_pct = _d(dp.get("fee_rate_pct", 20.0))

                if event_type == "CN_ISSUED":
                    if cn_issued + amt_d > total_claim:
                        raise ValueError(f"CN issued Rs {float(cn_issued + amt_d):,.2f} would exceed disputed claim Rs {float(total_claim):,.2f}.")
                    dp["cn_issued_amount"] = float(cn_issued + amt_d)
                    dp["accepted_amount"] = max(float(_d(dp.get("accepted_amount"))), dp["cn_issued_amount"])
                    dp["recovery_stage"] = "CN_ISSUED"
                    dp["dispatch_status"] = f"CN Issued ({ref_clean}) · Pending Utilization"
                elif event_type in ("CN_UTILIZED", "BENEFIT_RECONCILED"):
                    avail_cn = max(Decimal("0.00"), cn_issued - cn_util)
                    if cn_issued > 0 and amt_d > avail_cn:
                        raise ValueError(f"Cannot utilize Rs {float(amt_d):,.2f}: only Rs {float(avail_cn):,.2f} unutilized CN remaining.")
                    if amt_d > outstanding:
                        raise ValueError(f"Amount Rs {float(amt_d):,.2f} exceeds remaining outstanding claim balance Rs {float(outstanding):,.2f}.")
                    if cn_issued == 0:
                        dp["cn_issued_amount"] = float(amt_d)
                    dp["cn_utilized_amount"] = float(cn_util + amt_d)
                    dp["realized_benefit_amount"] = float(realized + amt_d)
                    dp["outstanding_balance"] = float(outstanding - amt_d)
                    dp["settlement_ref"] = ref_clean
                    dp["recovery_stage"] = "BENEFIT_RECONCILED" if event_type == "BENEFIT_RECONCILED" else "CN_UTILIZED"
                    dp["dispatch_status"] = f"Benefit Reconciled ({ref_clean})"
                elif event_type == "CASH_REFUND_RECEIVED":
                    if amt_d > outstanding:
                        raise ValueError(f"Cash refund Rs {float(amt_d):,.2f} exceeds outstanding balance Rs {float(outstanding):,.2f}.")
                    dp["cash_refund_amount"] = float(cash_ref + amt_d)
                    dp["realized_benefit_amount"] = float(realized + amt_d)
                    dp["outstanding_balance"] = float(outstanding - amt_d)
                    dp["settlement_ref"] = ref_clean
                    dp["recovery_stage"] = "CASH_REFUND_RECEIVED"
                    dp["dispatch_status"] = f"Cash Refund Received ({ref_clean})"
                elif event_type == "FEE_INVOICED":
                    max_fee = (realized * fee_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    if fee_invoiced + amt_d > max_fee:
                        raise ValueError(f"Fee invoiced Rs {float(fee_invoiced + amt_d):,.2f} exceeds earned fee cap Rs {float(max_fee):,.2f} on realized benefit.")
                    dp["fee_invoiced_amount"] = float(fee_invoiced + amt_d)
                    dp["recovery_stage"] = "FEE_INVOICED"
                elif event_type == "FEE_PAID":
                    if amt_d > fee_invoiced:
                        raise ValueError("Paid fee cannot exceed fee invoiced amount.")
                    if fee_paid + amt_d > fee_invoiced:
                        raise ValueError("Total paid fee exceeds invoiced fee.")
                    dp["fee_paid_amount"] = float(fee_paid + amt_d)
                    dp["recovery_stage"] = "FEE_PAID"
                elif event_type == "REVERSED":
                    if amt_d > realized and amt_d > cn_issued:
                        raise ValueError("Reversal exceeds credited/realized amount.")
                    new_real = max(Decimal("0.00"), realized - amt_d)
                    new_cn_u = max(Decimal("0.00"), cn_util - amt_d)
                    new_cn_i = max(Decimal("0.00"), cn_issued - amt_d)
                    dp["realized_benefit_amount"] = float(new_real)
                    dp["cn_utilized_amount"] = float(new_cn_u)
                    dp["cn_issued_amount"] = float(new_cn_i)
                    dp["reversed_amount"] = float(reversed_amt + amt_d)
                    dp["outstanding_balance"] = float(min(total_claim, total_claim - new_real))
                    dp["recovery_stage"] = "REVERSED"
                    dp["dispatch_status"] = f"Claim Reversed / Disputed ({ref_clean})"

                eid = f"evt_{uuid.uuid4().hex[:10]}"
                self.conn.execute(
                    """INSERT INTO recovery_events
                       (event_id, run_id, client_id, event_type, stage, amount_str, reference_no, note, event_idemp_key, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (eid, run_id, r["client_id"], event_type, dp["recovery_stage"], str(amt_d), ref_clean, note, ev_idemp, _now()),
                )
                self.conn.execute(
                    """INSERT INTO traces(run_id, ref_id, step, actor, status, latency_ms, tokens, detail_json, created_at)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (run_id, ref_clean, f"RECOVERY:{event_type}", "FINANCE_LEDGER", dp["recovery_stage"], 0.0, 0,
                     json.dumps({"amount": float(amt_d), "note": note}), _now()),
                )
                self._sync_econ_from_dp(data, dp)
                self.conn.execute("UPDATE runs SET response_json=? WHERE run_id=?", (json.dumps(data), run_id))
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
        return {"idempotent_hit": False, "run": self.load_run(run_id)}
