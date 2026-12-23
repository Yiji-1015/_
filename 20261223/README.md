# 네이버 스토어 상품 ETL Pipeline 구상

> 8교시(통합 ETL 파이프라인)에서 익힌 구조를 네이버 스토어 상품 수집 프로젝트에 적용한 **구상 문서**다.
> 프롬프트 7번에 따라 아직 스크립트는 작성하지 않았다. 구상이 확정되면 구현한다.

## 0. 작업 프롬프트
1. 지금 나는 python 스크립트로 네이버의 네이버스토어에 있는 상품들을 스크래핑해서 db에 적재하는 ETL의 pipeline을 구축하려고 한다.
2. 먼저 폴더 구조는 이렇게 할 것이다. etl/main.py, etl/service/e.py, etl/service/t.py ....
3. 여기서 우선 수집을 담당하는 e.py를 작성하고 전체 흐름 구조를 호출하는 main.py를 작성한다. 나머지 패키지 및 스크립트는 아직 보류해라.
4. 적재해야 할 db는 postgresql이고 pgvector도 함께 사용할 것이다. db명은 Adb이고 적재할 테이블들은 Btable, Ctable, Dtable이다. 관련된 sql도 작성해라.
5. 즉, db 먼저 구축하고 그다음 네이버 스토어에 있는 웹 상품 내용을 수집하는 파이프라인을 작성한다.
6. 정보가 더 필요하면 나한테 물어봐라.
7. 아직 바로 스크립트 작성하지 말고 현재까지 내용을 토대로 etl pipeline 프로젝트를 구상하라. 구상이 완료되면 그때 구현하겠다.

## 1. 이번 단계 범위
| 구분 | 이번에 함 | 보류 |
|---|---|---|
| DB | Adb 생성, pgvector 활성화, Btable·Ctable·Dtable 생성 SQL | 인덱스 튜닝 |
| E (수집) | `service/e.py` | |
| T (변환) | | `service/t.py` |
| L (적재) | | `service/l.py` |
| 흐름 | `main.py` (E 호출, T·L은 `not_run`으로 표시) | 스케줄링 |

## 2. 폴더 구조
```
etl/
├── main.py              # 전체 흐름 호출 (8교시 run_pipeline 역할)
├── service/
│   ├── __init__.py
│   ├── e.py             # 수집 (이번 단계)
│   ├── t.py             # 변환 (보류)
│   └── l.py             # 적재 (보류)
├── sql/
│   ├── 01_create_db.sql     # CREATE DATABASE Adb
│   ├── 02_enable_vector.sql # CREATE EXTENSION vector
│   └── 03_schema.sql        # Btable, Ctable, Dtable
├── outputs/
│   └── run_<실행ID>/        # 원본 수집 결과(raw.jsonl), report.json
├── .env.example         # DB 접속 정보 (비밀번호는 .env에만)
└── requirements.txt
```

## 3. 8교시에서 가져온 설계 원칙
| 8교시에서 배운 것 | 이 프로젝트에 적용 |
|---|---|
| `run_pipeline`은 각 모듈을 **호출만** 한다 | `main.py`는 `e.extract()`, `t.transform()`, `l.load()`를 순서대로 부르기만 한다 |
| 원천 파일 SHA-256 기록 | 수집 원본을 가공 없이 `raw.jsonl`로 저장하고 해시를 남긴다 |
| 재실행 시 신규 0 (멱등성) | 자연키(`store_id + product_no`)와 `ON CONFLICT DO NOTHING`으로 중복 적재를 막는다 |
| 실행 ID와 단계별 건수 기록 | `run_id`를 모든 산출물·스냅샷에 남기고, 시도·성공·건너뜀 건수를 `report.json`에 기록한다 |
| 실패하면 다음 단계 차단, 실행 안 한 단계는 `not_run` | 수집이 실패하면 적재하지 않는다. 보류된 T·L은 `not_run`으로 표시한다 |
| 임베딩 모델 계약(`model_key`) | Dtable에 모델명·차원을 함께 저장해 다른 모델 벡터와 섞이지 않게 한다 |

## 4. DB 설계 (안)
- DB: `Adb`, 확장: `vector` (pgvector)
- PostgreSQL은 따옴표 없는 이름을 소문자로 바꾸므로 실제 이름은 `adb`, `btable`처럼 소문자로 쓴다.

| 테이블 | 역할 (안) | 주요 컬럼 |
|---|---|---|
| **Btable** | 상품 마스터 (상품당 1행) | `product_id` PK(`store_id:product_no`), `store_id`, `product_no`, `name`, `category`, `url`, `first_seen_at` |
| **Ctable** | 수집 스냅샷 (수집할 때마다 가격·리뷰 상태 기록) | `snapshot_id` PK, `product_id` FK→Btable, `run_id`, `price`, `sale_price`, `review_count`, `rating`, `stock_status`, `raw_json` JSONB, `payload_sha256`, `collected_at`, UNIQUE(`product_id`,`payload_sha256`) |
| **Dtable** | 상품 텍스트 임베딩 (pgvector) | `product_id` FK→Btable, `model_key`, `source_text`, `embedding vector(384)`, PK(`product_id`,`model_key`), HNSW 인덱스(cosine) |

- Btable·Ctable을 나눈 이유: 상품 정보는 잘 바뀌지 않고 가격·리뷰 수는 자주 바뀐다. 나눠 두면 같은 상품을 다시 수집해도 마스터는 그대로 두고 변화만 쌓을 수 있다.
- Dtable의 384차원은 8교시에서 쓴 E5(`intfloat/multilingual-e5-small`) 기준이다. 모델이 바뀌면 차원도 바뀐다.

## 5. `service/e.py` 설계
| 함수 | 하는 일 |
|---|---|
| `extract(config, run_id, out_dir)` | 진입점. 목록 수집 → 상세 수집 → 원본 저장, 결과 요약을 반환 |
| `fetch_product_list(target, page)` | 스토어 또는 검색 결과에서 상품 목록(상품번호·URL)을 수집 |
| `fetch_product_detail(product)` | 상품명·가격·카테고리·리뷰 수 등 상세 정보를 수집 |
| `save_raw(records, out_dir)` | 가공하지 않은 원본을 `raw.jsonl`로 저장하고 SHA-256 계산 |

- 출력 규약: 레코드마다 `store_id`, `product_no`, `url`, `collected_at`, `raw`(원본 그대로)를 넣는다. 정제는 t.py에서 한다.
- 안정성: 요청 사이 대기(rate limit), 재시도(최대 3회), 타임아웃, 실패한 상품 목록을 따로 기록한다.
- E 단계는 **DB에 쓰지 않는다**. 적재는 l.py에서만 한다.

## 6. `main.py` 흐름
```
1. 설정 읽기 (.env, 수집 대상) → run_id 생성, outputs/run_<id>/ 생성
2. [DB 확인]  Adb 연결, vector 확장과 Btable·Ctable·Dtable 존재 확인 → 없으면 중단
3. [E]  e.extract() → raw.jsonl, 수집 건수
4. [T]  not_run (보류)
5. [L]  not_run (보류)
6. report.json 기록: run_id, 단계별 status, 건수, 원본 해시
```

## 7. 구현 순서
1. `sql/01~03` 작성 후 실행 → `\dt`로 테이블 3개, `\dx`로 vector 확장 확인
2. `service/e.py` 작성 → 상품 몇 개만 수집해서 `raw.jsonl` 확인
3. `main.py` 작성 → 전체 실행 후 `report.json` 확인 (E=completed, T·L=not_run)
4. 확정 후 t.py, l.py 단계로 진행

## 8. 수집 방식 검토 (주의)
- 네이버 스마트스토어 페이지는 `robots.txt`와 이용약관에서 자동 수집을 제한하고, 상품 정보 대부분을 JavaScript로 렌더링한다.
- 대안: **네이버 쇼핑 검색 Open API**(developers.naver.com)는 공식 경로라서 약관 문제가 없고, 상품명·가격·판매처·카테고리·링크를 JSON으로 준다.
- 권장: API로 먼저 구현하고, API에 없는 필드가 꼭 필요할 때만 허용 범위 안에서 스크래핑을 검토한다.

## 9. 결정 사항 (구현 반영)
| 질문 | 결정 |
|---|---|
| 수집 대상 | 검색 키워드 (`--query`) |
| 수집 방식 | 네이버 쇼핑 검색 Open API (공식) |
| 테이블 역할 | Btable 상품 마스터 / Ctable 수집 스냅샷 / Dtable 임베딩 |
| 임베딩 | 상품명 + 카테고리, E5 small 384차원 (t·l 단계에서 구현 예정) |
| 규모 | 1회 기본 100개, 최대 1,099개 (API 한도) |
| DB | 로컬 PostgreSQL, DB명 `Adb`(실제 `adb`) |

## 10. 구현 결과
- 코드: [`etl/`](etl/) · 실행 방법은 [`etl/README.md`](etl/README.md)
- 확인한 것
  - `python main.py --init-db`: DB·pgvector·테이블 3개 생성. 두 번 실행해도 오류 없이 건너뜀
  - 수집 로직: 가짜 API 응답으로 페이지 넘김(100개씩), 최대 개수 제한, 중복 상품 제거 확인
  - 실제 API 수집은 `NAVER_CLIENT_ID/SECRET` 발급 후 실행
