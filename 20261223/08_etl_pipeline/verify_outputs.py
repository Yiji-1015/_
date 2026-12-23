"""최종 인수인계 전 파일·실제 DB·동일 모델 계약을 다시 검사한다."""
from pathlib import Path
import sys,argparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common.database import *
from common.config import module,output_root,use_rights_confirmed

def main():
    p=argparse.ArgumentParser();p.add_argument('--config',default=str(ROOT/'project.json'));p.add_argument('--run-folder',help='검증할 명시 실행 폴더');p.add_argument('--files-only',action='store_true')
    p.add_argument('--confirm-use-rights', action='store_true', default=use_rights_confirmed())
    a=p.parse_args()
    parent=output_root(8)
    if a.run_folder:
        folder=Path(a.run_folder).resolve()
    else:
        pointer=read_json(parent/'latest_attempt.json');folder=inside(parent,pointer['folder']);require(sha(folder/'etl_report.json')==pointer['report_sha256'],'최신 실행 기록 변조')
    report=read_json(folder/'etl_report.json');require(report['status']=='completed' and report.get('step')=='run' and report.get('run_id')==folder.name,'지정한 통합 실행이 완료되지 않음/실행 ID 불일치')
    require(report['quality']['technical_complete'] and report['quality_status']=='review_required' and report['training_approved'] is False,'검증/승인 상태 오류')
    config=read_config(a.config);rows,audit=module(3,'transformer').prepare(config);require(audit==report['input_audit'],'선행 입력/설정 변경')
    require(sha(folder/'export_review/dataset_manifest.json')==report['export_manifest_sha256'],'인수인계 Manifest 변경')
    module(8,'pipeline').verify_export(folder/'export_review')
    if a.files_only:
        print('파일만 확인. 실제 DB 재검증 not_run');return
    require_rights(a.confirm_use_rights)
    with connect() as conn:
        check_db(conn);check_schema(conn)
        counts=module(7,'validator').verify_db(conn,rows,report['model_key'],report['model_contract']);require(counts==report['verified_counts'],'실제 DB 결과 불일치')
        require(module(5,'vector_loader').vector_fingerprint(conn,rows,report['model_key'])==report['replay']['vector_fingerprint'],'실제 벡터 내용 변경')
        for result in [report['relational'],report['embedding'],report['replay']['relational'],report['replay']['embedding']]:
            module(7,'validator').verify_completed_run(conn,result)
    print('실제 DB 및 전달 파일 검증 완료 · review_required')
if __name__=='__main__':
    try: main()
    except Exception as e:
        print('검증 실패:',str(e) if type(e) is ValueError else type(e).__name__,file=sys.stderr);raise SystemExit(1)
