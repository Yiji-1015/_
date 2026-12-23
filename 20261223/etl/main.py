"""네이버 쇼핑 상품 ETL 진입점. 각 단계 모듈을 순서대로 호출만 한다.

사용법 (etl 폴더에서 실행)
    python main.py --init-db                 # 1) DB·확장·테이블 생성 (sql/01~03 실행)
    python main.py --query "무선 키보드"      # 2) 수집 실행 (E). T·L은 아직 보류(not_run)
"""
import argparse
import json
import os
import secrets
import sys
from datetime import datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from service import e

BASE = Path(__file__).resolve().parent
SQL_DIR = BASE / "sql"
OUTPUT_DIR = BASE / "outputs"
TABLES = ("btable", "ctable", "dtable")


def db_params(dbname=None):
    return {
        "host": os.environ.get("PGHOST", "127.0.0.1"),
        "port": os.environ.get("PGPORT", "5432"),
        "user": os.environ.get("PGUSER"),
        "password": os.environ.get("PGPASSWORD") or None,
        "dbname": dbname or os.environ.get("PGDATABASE", "adb"),
    }


def init_db():
    """sql/01~03을 순서대로 실행한다. 이미 있는 DB·테이블은 건너뛴다."""
    target = db_params()["dbname"]
    with psycopg.connect(**db_params("postgres"), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (target,)).fetchone()
        if exists:
            print(f"[01] DB {target} 이미 존재 · 건너뜀")
        else:
            conn.execute((SQL_DIR / "01_create_db.sql").read_text(encoding="utf-8"))
            print(f"[01] DB {target} 생성")
    with psycopg.connect(**db_params()) as conn:
        conn.execute((SQL_DIR / "02_enable_vector.sql").read_text(encoding="utf-8"))
        print("[02] pgvector 확장 활성화")
        conn.execute((SQL_DIR / "03_schema.sql").read_text(encoding="utf-8"))
        print("[03] Btable, Ctable, Dtable 생성")
    check_db()
    print("DB 준비 완료")


def check_db():
    """Adb 연결, vector 확장, 테이블 3개가 모두 있는지 확인한다. 하나라도 없으면 중단한다."""
    with psycopg.connect(**db_params()) as conn:
        ext = conn.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name = ANY(%s)",
            (list(TABLES),),
        ).fetchall()
    found = sorted(r[0] for r in rows)
    if ext is None or found != sorted(TABLES):
        raise RuntimeError(f"DB 준비 안 됨 (vector={ext is not None}, tables={found}). 먼저 python main.py --init-db 실행")
    return {"status": "connected", "vector": ext[0], "tables": found}


def run(query, max_items, sort):
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S_") + secrets.token_hex(2)
    out = OUTPUT_DIR / f"run_{run_id}"
    out.mkdir(parents=True)
    report = {"run_id": run_id, "status": "running",
              "steps": {"db": "not_run", "extract": "not_run", "transform": "not_run", "load": "not_run"}}
    try:
        print("[1/4] DB 확인")
        report["db"] = check_db(); report["steps"]["db"] = "completed"

        print(f"[2/4] 수집(E) · 검색어={query!r}, 최대 {max_items}개")
        report["extract"] = e.extract(query, run_id, out, max_items, sort); report["steps"]["extract"] = "completed"
        print(f"      수집 {report['extract']['collected']}개 → {out / 'raw.jsonl'}")

        # 아래 단계는 아직 보류. 실행하지 않은 단계를 성공으로 표시하지 않는다.
        print("[3/4] 변환(T) · 보류 (not_run)")
        print("[4/4] 적재(L) · 보류 (not_run)")
        report["status"] = "extract_only"
    except Exception as exc:
        report["status"] = "failed"
        report["error"] = str(exc)
        print(f"실행 중단: {exc}", file=sys.stderr)
    finally:
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"상태: {report['status']} · 결과: {out}")
    return 0 if report["status"] != "failed" else 1


def main():
    load_dotenv(BASE / ".env")
    p = argparse.ArgumentParser(description="네이버 쇼핑 상품 ETL")
    p.add_argument("--init-db", action="store_true", help="DB·pgvector·테이블 생성")
    p.add_argument("--query", help="검색어")
    p.add_argument("--max-items", type=int, default=100, help="최대 수집 개수 (기본 100, 최대 1099)")
    p.add_argument("--sort", default="sim", choices=["sim", "date", "asc", "dsc"], help="정렬: 정확도/날짜/가격오름/가격내림")
    a = p.parse_args()
    if a.init_db:
        init_db()
        return 0
    if not a.query:
        p.error("--query 또는 --init-db 중 하나가 필요합니다")
    return run(a.query, a.max_items, a.sort)


if __name__ == "__main__":
    raise SystemExit(main())
