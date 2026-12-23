# 8교시 · 통합 ETL 파이프라인 정리

> 1~7교시에서 만든 모듈(추출 → 스키마 → 관계형 적재 → 임베딩 → 벡터 적재 → 증분 → 검증)을
> 하나의 `run_pipeline()`으로 연결하고, 모든 검사를 통과한 경우에만 학습 후보 데이터를 내보낸다.

## 1. 목표
- 앞 교시의 함수를 **다시 구현하지 않고 호출만** 해서 전체 흐름을 완성한다.
- 실패하거나 오프라인 모드면 **최종 Export를 하지 않는다**.
- 결과물은 항상 `quality_status=review_required`, `training_approved=false` 상태로 넘긴다. (사람의 승인 전까지 학습 사용 금지)

## 2. 파일 구성
| 파일 | 역할 |
|---|---|
| `main.py` | 실행 진입점 (`common.cli.main('run')` 호출) |
| `pipeline.py` | `run_pipeline()` 전체 흐름, `export_review()`, `verify_export()` |
| `bean_export.py` | Dry Bean 학습용 CSV 머리글 생성 |
| `verify_outputs.py` | 실행이 끝난 뒤 파일·실제 DB·벡터를 다시 검증 |

## 3. 파이프라인 단계 (`run_pipeline`)
| 단계 | 내용 | 사용 모듈 |
|---|---|---|
| [01] Input inspection | 입력 파일 검사, 행 준비, 증분 계획 수립 | 1교시 `extractor`, 3교시 `transformer`, 6교시 `incremental_loader` |
| (offline) | DB·모델 없이 품질 리포트만 만들고 `status=offline_only`로 종료 | 7교시 `validator` |
| [02] Database schema | DB 연결, 스키마 준비 | 2교시 `schema_manager` |
| [03] Relational loading | 관계형 테이블 적재 → **TODO 08-01** | 3교시 `relational_loader` |
| [04] E5 model and preview | 임베딩 모델 로드, 미리보기 | 4교시 `embedding` |
| [05] Vector loading | 문서 청크 벡터 적재 → **TODO 08-02**, 실제 검색 실행 | 5교시 `vector_loader` |
| [06] Incremental & replay | 같은 데이터를 다시 적재해도 결과(벡터 지문)가 그대로인지 확인 (멱등성) | 6교시 |
| [07] Quality checks | 품질 검사, 롤백 테스트, `validation_results.csv` 작성 | 7교시 `validator` |
| [08] Export | 입력이 실행 중 바뀌지 않았는지 재확인 → `export_review/` 생성 및 검증 | `pipeline.export_review` |

### Export 안전장치
1. `quality['technical_complete']`가 아니면 차단
2. `export_pending/`에 먼저 쓰고, `verify_export()` 통과 후에만 `export_review/`로 이름 변경
3. `dataset_manifest.json`에 모든 전달 파일의 SHA-256을 기록하고 다시 대조
4. Dry Bean은 `mapped_records.jsonl` 13,611행, `sample_id`가 1~13,611 순서인지 확인

## 4. 구현한 TODO
```python
# 08-01 · pipeline.py : 3교시 관계형 Loader 재사용
rel = loader.load_relational(conn, rows, config['level'])

# 08-02 · pipeline.py : 4교시 모델 계약(contract, key)을 5교시 Vector Loader와 공유
embedding = vec.load_embeddings(conn, rows, model, contract, key, config['batch_size'])

# 08-03 · bean_export.py : 입력 목록을 바꾸지 않고 새 목록 맨 뒤에 target 추가 (16 + 1 = 17열)
def header(fields):
    return [*fields, 'target']
```
- 08-03에서 `fields.append('target')`을 쓰면 원본 `FIELDS`가 바뀌어 다른 곳의 검증이 깨진다 → 새 목록을 만든다.
- `sample_id`와 원래 `Class`는 넣지 않는다. 정답이 입력 열로 새지 않게 하기 위해서다.

## 5. 실행 순서
```bash
# 0) 진행 상황 확인 (1~7교시 TODO가 먼저 완료돼야 실제 실행 가능)
python check_progress.py --through 8

# 1) Iris 먼저: 실행 → 검증
python 08_etl_pipeline/main.py --confirm-use-rights
python 08_etl_pipeline/verify_outputs.py --confirm-use-rights

# 2) Dry Bean: 실행 → 검증 (Iris와 순서를 섞지 않기)
python 08_etl_pipeline/main.py --config project.drybean.json --confirm-use-rights
python 08_etl_pipeline/verify_outputs.py --config project.drybean.json --confirm-use-rights

# DB/E5가 준비되지 않은 경우: 파일 기반 예행연습
python day04_demo.py run --offline --config project.drybean.json
python dry_bean.py preview
python dry_bean.py verify
```

## 6. 결과 확인
1. `08_etl_pipeline/outputs/latest_attempt.json`의 `folder`로 이동
2. `etl_report.json`에서 다음 세 가지 확인
   - `status = completed`
   - `quality.technical_complete = true`
   - `replay.passed = true`
3. `export_review/` 안의 전달 파일
   - `mapped_records.jsonl` (13,611행)
   - `day28/dry_bean.csv`, `day28/duplicate_pairs.csv`, `day28/day28_manifest.json`, `day28/README.md`
   - `dataset_manifest.json`
4. 원본 13,611행과 학습 후보 13,543행의 차이(68행)는 `duplicate_pairs.csv`로 설명한다.

## 7. 자주 틀리는 부분
- 최신 실행이 실패했다면 먼저 그 실행의 `etl_report.json`을 확인한다.
- 파일만 검사한 결과(`--files-only`, offline)를 실제 DB 적재 성공으로 적지 않는다. 실행하지 않은 단계는 `not_run`으로 남긴다.
- 문서(`reports/dataset_handover.docx`)의 수치·상태·실행 ID를 실제 `etl_report.json`과 맞춘다.
