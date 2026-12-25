"""HTTP robot: call every route with plausible values and list the crashes.

Runs in its own process (see tests/test_robot_routes.py) because it really
writes. Each write is sent twice with the same Idempotency-Key.
"""
import collections
import sys
import traceback
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]
import conftest  # noqa: F401  (test environment and throwaway database)
from fastapi.testclient import TestClient
from app.main import app
from app.runtime import runtime
from app.modules.identity.api.router import current_auth
from app.modules.identity.application.auth_context import AuthContext
from test_gradebook_jury_transaction import _locked_gradebook
admin,inst,appl,student,cohort,book=_locked_gradebook('robot')
ids={'iid':inst.id,'institution_id':inst.id,'cohort_id':cohort.id,'sid':student.id,'student_id':student.id,'gid':book.id,'oid':book.offering_id,'offering_id':book.offering_id,
 'program_unit_id':student.program_unit_id,'unit_id':student.program_unit_id,'curriculum_id':student.curriculum_id,'academic_year_id':cohort.academic_period_id,'academic_period_id':cohort.academic_period_id,
 'account_id':appl.account_id,'student_account_id':appl.account_id,'aid':student.application_id,'application_id':student.application_id}
spec=app.openapi()
def value(name,s,depth=0):
    if name in ids: return ids[name]
    if '$ref' in s: s=spec['components']['schemas'][s['$ref'].split('/')[-1]]
    if 'anyOf' in s: s=next((x for x in s['anyOf'] if x.get('type')!='null'),{})
    if 'enum' in s: return s['enum'][0]
    t=s.get('type')
    if t=='object' or 'properties' in s: return {k:value(k,v,depth+1) for k,v in s.get('properties',{}).items()} if depth<3 else {}
    if t=='array': return [value(name,s.get('items',{}),depth+1)] if depth<3 else []
    if t=='integer': return max(1,int(s.get('minimum',1)))
    if t=='number': return max(1,s.get('minimum',1))
    if t=='boolean': return True
    if s.get('format')=='date-time': return '2027-03-01T10:00:00Z'
    if s.get('format')=='date': return '2027-03-01'
    if name in ('currency',): return 'CDF'
    if name=='country_code': return 'CD'
    if 'email' in name: return 'a@b.cd'
    return ('robot-'+name+'-'*20)[:max(s.get('minLength',0),len(name)+6)]
who={'id':admin}
runtime.authenticator.authenticate=lambda token:AuthContext(account_id=who['id'])
app.dependency_overrides[current_auth]=lambda:AuthContext(account_id=who['id'])
client=TestClient(app,raise_server_exceptions=True)
try:
    from app.shared.infrastructure.write_requests import WriteRequestMiddleware  # noqa: F401
except ImportError:
    raise SystemExit('write_requests_missing')
from uuid import uuid4
stats=collections.Counter(); crashes={}; replayed=0
for actor in (admin,appl.account_id):
    who['id']=actor
    for path,ops in spec['paths'].items():
        for method,op in ops.items():
            url=path; query={}
            for p in op.get('parameters',[]):
                if p['in']=='path': url=url.replace('{%s}'%p['name'],str(value(p['name'],p.get('schema',{}))))
                elif p['in']=='query' and p.get('required'): query[p['name']]=value(p['name'],p.get('schema',{}))
            kw={'params':query}
            content=op.get('requestBody',{}).get('content',{})
            if 'application/json' in content: kw['json']=value('body',content['application/json']['schema'])
            elif 'multipart/form-data' in content:
                body=value('body',content['multipart/form-data']['schema'])
                kw['files']={k:('a.pdf',b'%PDF-1.4 x','application/pdf') for k in body if 'file' in k}; kw['data']={k:v for k,v in body.items() if 'file' not in k}
            attempts = 1 if method == 'get' else 2
            if attempts == 2:
                kw['headers'] = {'Authorization': 'Bearer robot', 'Idempotency-Key': uuid4().hex}
            try:
                for _ in range(attempts):
                    r=client.request(method.upper(),url,**kw); stats[r.status_code]+=1
                    replayed+=r.headers.get('idempotent-replayed')=='true'
                    if r.status_code>=500: crashes[(method.upper(),path)]=r.text[:160]
            except Exception as e:
                stats['exception']+=1
                tb=traceback.extract_tb(e.__traceback__); where=[f for f in tb if '/services/api/app/' in f.filename]
                f=where[-1] if where else tb[-1]
                crashes[(method.upper(),path)]=f'{type(e).__name__}: {str(e)[:120]} @ {f.filename.split("services/api/")[-1]}:{f.lineno}'
print('ROUTES',sum(len(o) for o in spec['paths'].values()),'STATS',dict(stats))
for k,v in sorted(crashes.items()): print('CRASH',*k,'|',v)
print('REPLAYED', replayed)
sys.exit(1 if crashes or not replayed else 0)
