# 네이버 쇼핑 상품 ETL

설계는 [상위 README](../README.md)를 참고한다. 현재는 **DB 구축 + 수집(E)** 까지 구현했고, 변환(T)·적재(L)는 보류 상태다.

## 구조
```
etl/
├── main.py            # 흐름 호출: DB 확인 → E → T(보류) → L(보류) → report.json
├── service/
│   └── e.py           # 네이버 쇼핑 검색 API 수집 → outputs/run_<id>/raw.jsonl
├── sql/
│   ├── 01_create_db.sql
│   ├── 02_enable_vector.sql
│   └── 03_schema.sql  # Btable, Ctable, Dtable
├── .env.example
└── requirements.txt
```

## 실행
```bash
pip install -r requirements.txt
cp .env.example .env          # DB 계정, 네이버 API 키 입력

python main.py --init-db                          # 1) DB 구축 (sql/01~03 실행)
python main.py --query "무선 키보드" --max-items 100   # 2) 수집
```

psql을 쓴다면 `--init-db` 대신 아래처럼 직접 실행해도 된다.
```bash
psql -U postgres -d postgres -f sql/01_create_db.sql
psql -U postgres -d adb -f sql/02_enable_vector.sql
psql -U postgres -d adb -f sql/03_schema.sql
```

## 결과 확인
`outputs/run_<실행ID>/`
- `raw.jsonl`: 수집 원본 (상품 1개당 1줄, API 응답 그대로 + payload_sha256)
- `report.json`: `status=extract_only`, steps의 `db`·`extract`=completed, `transform`·`load`=not_run
