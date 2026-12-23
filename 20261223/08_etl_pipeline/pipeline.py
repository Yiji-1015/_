"""8교시: 앞 교시의 실제 모듈을 연결한다. 정답 기능을 이 파일에서 다시 구현하지 않는다."""
from common.database import *
from common.config import module
from common.plotting import *
import shutil

def export_review(out,rows,config,audit,quality,model_key):
    # 모든 기술 검사와 실제 DB/E5·재실행 결과가 확인된 이후에만 후보를 내보낸다.
    require(quality['technical_complete'],'필수 품질검사가 미완료: 최종 Export 차단')
    folder=out/'export_pending'; folder.mkdir(exist_ok=False)
    files=[]
    iris=rows['iris_records']
    if iris:
        write_csv(folder/'iris_candidate.csv',[{k:r[k] for k in FEATURES+['target']} for r in iris],FEATURES+['target'])
        # 동일 측정값(라벨이 서로 달라도)을 같은 그룹으로 묶어 분할 누출 방지.
        write_csv(folder/'split_groups.csv',[{'row_number':i,'duplicate_candidate_group':digest([r[k] for k in MEAS])} for i,r in enumerate(iris,1)],['row_number','duplicate_candidate_group'])
        files+=['iris_candidate.csv','split_groups.csv']
    if rows['structured_records']:
        # 자율 데이터의 Feature/Label은 자동 선정하지 않는다. 명시 Mapping된 검토용 레코드만 전달.
        p=folder/'mapped_records.jsonl';p.write_text(''.join(json.dumps(r,ensure_ascii=False,allow_nan=False)+'\n' for r in rows['structured_records']),encoding='utf-8');files.append(p.name)
    if config.get('bean'):
        from common.transfer import day28
        files.extend(day28(folder,rows['structured_records'],config,audit,'live_review'))
    # 이미지 DB에는 픽셀 대신 파일 경로를 저장한다. 인수인계 묶음에 실제 PNG와 해시를 보존.
    for r in rows['image_assets']:
        src=inside(config['unstructured'],r['relative_path']);dst=inside(folder,r['relative_path']);dst.parent.mkdir(parents=True,exist_ok=True)
        require(sha(src)==r['output_sha256'],'이미지 원본 결과 변경');shutil.copy2(src,dst);files.append(r['relative_path'])
    # 원천 추적을 위한 DB key와 원천 경로는 별도 인수인계 파일. 원천 절대경로/암호 저장 안 함.
    manifest={'quality_status':'review_required','training_approved':False,'features':FEATURES if iris else None,'label':'target' if iris else None,'db':'day04_etl','schema':'day04_lab','model_key':model_key,'input_audit':audit,'split_policy':'동일 측정값 그룹은 함께 분할, Train에만 fit; 12/28 사용 전 검토 필요','image_base':'export_review','image_assets':rows['image_assets'],'files':{name:sha(inside(folder,name)) for name in files}}
    if config.get('bean'):
        from common.transfer import FIELDS
        manifest.update(features=FIELDS,label='target',split_policy='13,611 mapped; keep first of equal pairs only in 12/28 review copy; fit on train only')
    write_json(folder/'dataset_manifest.json',manifest)
    verify_export(folder)
    final=out/'export_review';folder.rename(final)
    return final

def verify_export(folder):
    m=read_json(folder/'dataset_manifest.json')
    require(m['quality_status']=='review_required' and m['training_approved'] is False,'승인 상태 변경 금지')
    files=m.get('files'); counts=m.get('input_audit',{}).get('counts',{})
    require(isinstance(files,dict) and bool(files),'인수인계 Manifest의 파일 목록 누락')
    expected=set()
    if counts.get('iris_records',0): expected.update(('iris_candidate.csv','split_groups.csv'))
    if counts.get('structured_records',0): expected.add('mapped_records.jsonl')
    if m['input_audit'].get('dataset')=='dry_bean':
        from common.transfer import check_day28,FIELDS
        require(m['features']==FIELDS and m['label']=='target','학습 열 명세 확인')
        check_day28(folder/'day28','live_review',m['input_audit'])
        expected.update('day28/'+x for x in ['dry_bean.csv','duplicate_pairs.csv','day28_manifest.json','README.md'])
    assets=m.get('image_assets',[])
    require(len(assets)==counts.get('image_assets',0),'인수인계 이미지 목록 불일치')
    expected.update(r['relative_path'] for r in assets)
    require(set(files)==expected,'필수 전달 파일 누락/목록 불일치')
    actual={p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()}
    require(actual==expected|{'dataset_manifest.json'},'실제 전달 파일 목록 불일치')
    if files:
        check_hashes(folder,m['files'])  # 제공 코드: 최종 전달 파일을 Manifest와 다시 대조
    if counts.get('iris_records',0):
        require(len(read_csv(folder/'iris_candidate.csv'))==counts['iris_records'] and len(read_csv(folder/'split_groups.csv'))==counts['iris_records'],'Iris 전달 행 수 불일치')
    if counts.get('structured_records',0):
        require(len(read_jsonl(folder/'mapped_records.jsonl'))==counts['structured_records'],'Mapped 전달 행 수 불일치')
    if m['input_audit'].get('dataset')=='dry_bean':
        mapped=read_jsonl(folder/'mapped_records.jsonl')
        require(len({r['record_id'] for r in mapped})==13611 and [r['values_json']['sample_id'] for r in mapped]==list(range(1,13612)),'전달 레코드 순번 대조')
        require(all(r['payload_sha256']==digest({k:v for k,v in r.items() if k!='payload_sha256'}) for r in mapped),'전달 레코드 변경')
    for asset in assets:
        require(files[asset['relative_path']]==asset['output_sha256'],'이미지 전달 해시 불일치')
    return True

def run_pipeline(config,out,report,offline=False):
    ex=module(1,'extractor'); sm=module(2,'schema_manager'); tr=module(3,'transformer'); loader=module(3,'relational_loader'); enc=module(4,'embedding'); vec=module(5,'vector_loader'); inc=module(6,'incremental_loader'); val=module(7,'validator')
    print('[01] Input inspection');ex.audit_inputs(config,out)
    rows,audit=tr.prepare(config);report['input_audit']=audit;write_json(out/'input_audit.json',audit)
    plan=inc.plan_incremental(rows);write_json(out/'incremental_plan.json',plan);plot_incremental(out/'figures/incremental_plan.png',plan)
    if offline:
        # DB/모델 미실행을 성공으로 처리하지 않는다. Export도 수행하지 않는다.
        q=val.quality_report(rows,audit);write_json(out/'quality_report.json',q);report.update(status='offline_only',quality=q);return report
    print('[02] Database schema')
    with connect() as conn:
        report['db']=sm.prepare_schema(conn,out);report['db_status']='connected'
        print('[03] Relational loading')
        # TODO 20261223-B-08-01 · 앞서 완성한 관계형 Loader 호출 [필수]
        # 입력과 수행 · loader.load_relational에 conn, rows, 설정의 level을 순서대로 주고 반환값을 rel에 담으세요.
        # 판단 기준 · 3교시의 검증된 적재 함수를 재사용하면 실행 이력과 건수 증빙을 같은 규격으로 수집합니다.
        # 확인 · rel에 실행 ID와 테이블별 적재 통계가 있습니다.
        # BEGIN 20261223-B-08-01
        rel=loader.load_relational(conn,rows,config['level'])
        # END 20261223-B-08-01
        report['relational']=rel;report['db_status']='loaded_review_only';write_json(out/'relational_report.json',rel);plot_loading(out/'figures/load_counts.png',rel['stats'])
        # DB에 저장된 관계형 단계는 이 시점에 commit 완료. 이후 모델 실패 시 성공한 관계형 단계를 숨기지 않는다.
        print('[04] E5 model and preview')
        model,contract,key=enc.load_model(config['batch_size']);report['model_key']=key;report['model_contract']=contract
        report['preview']=enc.preview(rows,config,out,(model,contract,key));report['embedding_status']='preview_only'
        print('[05] Vector loading and actual search')
        # TODO 20261223-B-08-02 · 실제 모델과 앞 교시 Vector Loader 연결 [필수]
        # 입력과 수행 · vec.load_embeddings에 conn, rows, model, contract, key와 설정의 batch_size를 주고 반환값을 embedding에 담으세요.
        # 판단 기준 · 같은 모델 계약을 5교시와 공유해야 정확한 기존 키를 찾고 검색 결과를 재검증할 수 있습니다.
        # 확인 · 저장 대상은 문서 청크이며 콩 측정값은 포함하지 않습니다.
        # BEGIN 20261223-B-08-02
        embedding=vec.load_embeddings(conn,rows,model,contract,key,config['batch_size'])
        # END 20261223-B-08-02
        report['embedding']=embedding;report['embedding_status']='loaded_review_only';write_json(out/'vector_loading_report.json',embedding)
        hits=vec.search(conn,rows,model,contract,key,config.get('query','How do I configure nginx?'));report['search_count']=len(hits);write_json(out/'search_results.json',hits);plot_search(out/'figures/search_distance.png',hits)
        print('[06] Incremental processing and replay')
        if config['level']=='advanced': write_json(out/'change_policy.json',inc.change_evidence(rows,key))
        isolated=inc.isolated_incremental(conn,rows);plot_incremental(out/'figures/incremental_comparison.png',isolated,True)
        before_vectors=vec.vector_fingerprint(conn,rows,key)
        repeat_rel=loader.load_relational(conn,rows,config['level']);repeat_vec=vec.load_embeddings(conn,rows,model,contract,key,config['batch_size']);replay=inc.assert_replay(repeat_rel,repeat_vec)
        require(before_vectors==vec.vector_fingerprint(conn,rows,key),'재실행 후 실제 벡터 변경')
        report['replay']={'relational':repeat_rel,'embedding':repeat_vec,'isolated':isolated,'passed':replay,'vector_fingerprint':before_vectors};write_json(out/'incremental_report.json',report['replay'])
        print('[07] Quality checks and rollback fixture')
        q=val.quality_report(rows,audit,conn,key,contract,replay,(rel,embedding,repeat_rel,repeat_vec));write_json(out/'quality_report.json',q);report['quality']=q
        report['transaction_test']=val.rollback_probe(conn);write_json(out/'transaction_test.json',report['transaction_test'])
        write_csv(out/'validation_results.csv',q['checks'],['rule_id','status','evidence'])
        report['verified_counts']=q['verified_db_counts']
    # 작업 중 원천 변경을 마지막에 재검사하고, 같은 스냅샷일 때만 전달한다.
    final_rows,final_audit=tr.prepare(config);require(final_rows==rows and final_audit==audit,'실행 중 입력 변경: Export 차단')
    print('[08] Export review candidates');folder=export_review(out,rows,config,audit,q,key);verify_export(folder)
    report.update(status='completed',db_status='verified_review_only',embedding_status='verified_review_only',quality_status='review_required',training_approved=False,export_dir=folder.name,export_manifest_sha256=sha(folder/'dataset_manifest.json'))
    return report
