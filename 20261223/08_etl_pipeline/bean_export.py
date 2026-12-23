"""Dry Bean · 8교시. 난이도 폴더에서 지정한 명령으로 실행합니다."""
from common.storage import require


def header(fields):
    # TODO 20261223-B-08-03 · 학습용 사본의 머리글 작성 [필수]
    # 입력과 수행 · fields의 순서를 유지한 새 목록 맨 뒤에 target을 추가해 반환하세요. 입력 목록은 수정하지 마세요.
    # 판단 기준 · 학습 코드가 정답을 target으로 찾습니다. sample_id와 원래 Class를 제외해 정답이 입력에 노출되지 않게 합니다.
    # 확인 · 총 17열이며 마지막 한 열만 정답입니다.
    # BEGIN 20261223-B-08-03
    return [*fields, 'target']
    # END 20261223-B-08-03
