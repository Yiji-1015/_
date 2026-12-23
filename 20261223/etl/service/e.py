"""E (Extract): 네이버 쇼핑 검색 Open API로 상품을 수집한다.

- 공식 API(https://developers.naver.com/docs/serviceapi/search/shopping/shopping.md)를 사용한다.
  스마트스토어 페이지를 직접 긁지 않으므로 robots.txt·이용약관 문제가 없다.
- 이 단계는 원본을 가공하지 않고 raw.jsonl로 저장만 한다. 정제는 t.py, 적재는 l.py가 맡는다.
- DB에는 쓰지 않는다.
"""
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://openapi.naver.com/v1/search/shop.json"
MAX_DISPLAY = 100    # API가 한 번에 주는 최대 개수
MAX_START = 1000     # API가 허용하는 start 최댓값
REQUEST_INTERVAL = 0.2  # 초. 요청 사이 대기 (API 호출 한도 보호)
RETRIES = 3


def _credentials():
    cid = os.environ.get("NAVER_CLIENT_ID")
    secret = os.environ.get("NAVER_CLIENT_SECRET")
    if not cid or not secret:
        raise RuntimeError(".env에 NAVER_CLIENT_ID, NAVER_CLIENT_SECRET을 설정하세요 (developers.naver.com에서 발급)")
    return cid, secret


def fetch_page(query, start, display=MAX_DISPLAY, sort="sim"):
    """검색 결과 한 페이지를 받아 JSON(dict)으로 반환한다. 일시적 오류는 재시도한다."""
    cid, secret = _credentials()
    params = urllib.parse.urlencode({"query": query, "start": start, "display": display, "sort": sort})
    req = urllib.request.Request(f"{API_URL}?{params}", headers={
        "X-Naver-Client-Id": cid,
        "X-Naver-Client-Secret": secret,
    })
    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            # 429(호출 한도), 5xx(서버 오류)만 재시도한다. 401·400 등은 설정 문제라서 바로 중단한다.
            if e.code not in (429, 500, 502, 503, 504) or attempt == RETRIES:
                raise RuntimeError(f"네이버 API 오류 {e.code}: {e.read().decode('utf-8', 'replace')[:200]}") from e
        except urllib.error.URLError as e:
            if attempt == RETRIES:
                raise RuntimeError(f"네이버 API 연결 실패: {e.reason}") from e
        time.sleep(2 ** attempt)  # 1차 2초, 2차 4초 대기 후 재시도


def to_record(item, query, run_id, collected_at):
    """API 항목 1개를 수집 레코드로 감싼다. 원본(raw)은 그대로 보존한다."""
    raw = dict(item)
    return {
        "product_id": str(item["productId"]),
        "search_query": query,
        "run_id": run_id,
        "collected_at": collected_at,
        "raw": raw,
        "payload_sha256": hashlib.sha256(json.dumps(raw, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest(),
    }


def save_raw(records, out_dir):
    """레코드를 raw.jsonl로 저장하고 파일 SHA-256을 반환한다."""
    path = Path(out_dir) / "raw.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def extract(query, run_id, out_dir, max_items=100, sort="sim"):
    """수집 진입점. 검색어로 최대 max_items개를 모아 raw.jsonl로 저장하고 요약을 반환한다."""
    if not query or not query.strip():
        raise ValueError("검색어가 비어 있습니다")
    max_items = max(1, min(max_items, MAX_START + MAX_DISPLAY - 1))
    collected_at = datetime.now(timezone.utc).isoformat()
    records, seen, total = [], set(), None
    start = 1
    while len(records) < max_items and start <= MAX_START:
        display = min(MAX_DISPLAY, max_items - len(records))
        data = fetch_page(query, start, display, sort)
        total = data.get("total", 0)
        items = data.get("items", [])
        for item in items:
            pid = str(item.get("productId", ""))
            if pid and pid not in seen:  # 페이지 사이 중복 상품 제거
                seen.add(pid)
                records.append(to_record(item, query, run_id, collected_at))
        if len(items) < display:  # 마지막 페이지
            break
        start += display
        time.sleep(REQUEST_INTERVAL)

    path, file_sha = save_raw(records, out_dir)
    return {
        "status": "completed",
        "query": query,
        "api_total": total,
        "collected": len(records),
        "raw_file": path.name,
        "raw_sha256": file_sha,
        "collected_at": collected_at,
    }
