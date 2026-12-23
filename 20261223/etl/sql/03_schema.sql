-- 03. 적재 테이블 생성 (Adb에 접속해서 실행). 여러 번 실행해도 안전하다.

-- Btable: 상품 마스터. 상품 1개당 1행. 잘 바뀌지 않는 정보.
CREATE TABLE IF NOT EXISTS Btable (
    product_id     TEXT PRIMARY KEY,              -- 네이버 쇼핑 productId
    title          TEXT NOT NULL,                 -- HTML 태그 제거한 상품명
    brand          TEXT,
    maker          TEXT,
    mall_name      TEXT,                          -- 판매처(스토어) 이름
    product_type   SMALLINT,                      -- 네이버 상품군 코드
    category1      TEXT,
    category2      TEXT,
    category3      TEXT,
    category4      TEXT,
    link           TEXT NOT NULL,
    image          TEXT,
    first_seen_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Ctable: 수집 스냅샷. 수집할 때마다 가격 상태를 쌓는다.
-- 내용이 같은 스냅샷은 payload_sha256으로 막아 재실행해도 중복이 쌓이지 않는다(멱등성).
CREATE TABLE IF NOT EXISTS Ctable (
    snapshot_id     BIGSERIAL PRIMARY KEY,
    product_id      TEXT NOT NULL REFERENCES Btable(product_id) ON DELETE CASCADE,
    run_id          TEXT NOT NULL,                -- main.py 실행 ID
    search_query    TEXT NOT NULL,                -- 수집에 사용한 검색어
    lprice          INTEGER,                      -- 최저가
    hprice          INTEGER,                      -- 최고가 (없으면 NULL)
    raw_json        JSONB NOT NULL,               -- API 원본 그대로
    payload_sha256  CHAR(64) NOT NULL,
    collected_at    TIMESTAMPTZ NOT NULL,
    UNIQUE (product_id, payload_sha256)
);
CREATE INDEX IF NOT EXISTS ctable_product_time_idx ON Ctable (product_id, collected_at DESC);

-- Dtable: 상품 텍스트 임베딩 (pgvector).
-- model_key로 모델을 구분해 서로 다른 모델의 벡터가 섞이지 않게 한다.
CREATE TABLE IF NOT EXISTS Dtable (
    product_id   TEXT NOT NULL REFERENCES Btable(product_id) ON DELETE CASCADE,
    model_key    TEXT NOT NULL,                   -- 예: intfloat/multilingual-e5-small
    source_text  TEXT NOT NULL,                   -- 임베딩에 사용한 텍스트 (상품명 + 카테고리)
    embedding    vector(384) NOT NULL,            -- E5 small = 384차원
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (product_id, model_key)
);
CREATE INDEX IF NOT EXISTS dtable_embedding_hnsw_idx ON Dtable USING hnsw (embedding vector_cosine_ops);
