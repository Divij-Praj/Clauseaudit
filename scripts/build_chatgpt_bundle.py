"""Generate a clean ChatGPT-uploadable ZIP bundle + OpenAPI 3.1 schema snapshot for Custom GPT Actions."""
import json
import os
import sys
import tempfile
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EXCLUDE_DIRS = {".venv", "node_modules", "dist", ".git", "__pycache__", ".pytest_cache", "exports"}
EXCLUDE_SUFFIXES = (".db", ".db-shm", ".db-wal", ".pyc", ".tsbuildinfo", ".zip")


def export_openapi_schema(out_path: str) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        os.environ["CLAUSEAUDIT_DB"] = os.path.join(td, "openapi_tmp.db")
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        import api as api_mod

        schema = api_mod.app.openapi()
        try:
            api_mod.store.conn.close()
        except Exception:
            pass
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(schema, fh, indent=2)
    return schema


def build_zip_bundle(out_zip: str, openapi_path: str) -> dict:
    os.makedirs(os.path.dirname(out_zip), exist_ok=True)
    included: list[str] = []
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS and not d.startswith("heldout_")]
            for fn in sorted(filenames):
                if fn.endswith(EXCLUDE_SUFFIXES):
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, ROOT).replace("\\", "/")
                # Keep code, docs, tests, schemas, workflows, benchmarks & contracts; skip huge CSVs in zip if desired?
                # billing.csv is ~140 KB total -> safe and great for ChatGPT verification!
                zf.write(full, arcname=f"clauseaudit/{rel}")
                included.append(rel)
        if os.path.exists(openapi_path):
            zf.write(openapi_path, arcname="clauseaudit/exports/openapi.json")
            included.append("exports/openapi.json")

    return {
        "zip_path": out_zip,
        "files_count": len(included),
        "size_kb": round(os.path.getsize(out_zip) / 1024, 1),
    }


def main():
    openapi_path = os.path.join(ROOT, "exports", "openapi.json")
    zip_path = os.path.join(ROOT, "exports", "clauseaudit_chatgpt_bundle.zip")
    export_openapi_schema(openapi_path)
    info = build_zip_bundle(zip_path, openapi_path)
    print(json.dumps({"openapi_path": openapi_path, **info}, indent=2))


if __name__ == "__main__":
    main()
