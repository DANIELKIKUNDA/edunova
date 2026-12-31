"""Fictitious test-only fixture; uses real application commands and PostgreSQL."""
import json, os, sys
from datetime import datetime, UTC, date, timedelta
from uuid import uuid4
from urllib.parse import urlparse

url = urlparse(os.environ.get("DATABASE_URL", ""))
if os.environ.get("EDUNOVA_ENV") != "test" or url.hostname not in {"127.0.0.1", "localhost"} or not url.scheme.startswith("postgresql") or url.path != "/edunova_robot":
    raise SystemExit("Lot4 fixture requires isolated local PostgreSQL edunova_robot in test mode.")

from app.runtime import runtime
from app.modules.identity.application.inputs import RegisterInput
from app.modules.campus.domain.model import CampusRole, UnitKind, PeriodKind

key=uuid4().hex[:12]
def account(role):
    email=f"lot4-{role}-{key}@example.test"; password=f"Fictitious-Lot4-{key}!"
    a,_=runtime.identity_commands.register(RegisterInput(display_name=f"Robot {role}",password=password,email=email,device_name="Fixture Lot 4"))
    return {"role":role,"email":email,"password":password,"id":a.id}

owner,cashier,student,officer,registrar=[account(r) for r in ("owner","cashier","student","finance_officer","registrar")]
a=owner["id"]; st=student["id"]; t=cashier["id"]
c=runtime.campus_commands; ac=runtime.academic_catalog_commands
i=c.create_institution(a,name="Institut financier fictif",slug=f"lot4-{key}",city="Lubumbashi")
f=c.add_unit(a,i.id,kind=UnitKind.FACULTY,name="Sciences fictives",code="SCI")
p=c.add_unit(a,i.id,kind=UnitKind.PROGRAM,name="Informatique fictive",code="INFO",parent_id=f.id)
y=c.add_period(a,i.id,kind=PeriodKind.ACADEMIC_YEAR,name="Année de recette",starts_on=date(2026,9,1),ends_on=date(2027,8,31))
cur=ac.create(a,i.id,program_unit_id=p.id,effective_academic_year_id=y.id,code="INFO",title="Programme de recette")
course=ac.add_course(a,i.id,cur.id,semester=1,ue_code="UE1",code="ALG",title="Algèbre fictive",credits=3,total_hours=30)
cur=ac.publish(a,i.id,cur.id,runtime.academic_catalog_repo.curriculum(i.id,cur.id).row_version)
co=c.create_cohort(a,i.id,program_unit_id=p.id,academic_period_id=y.id,name="Promotion de recette",level="BAC1")
ac.bind_cohort(a,i.id,cur.id,co.id)
now=datetime.now(UTC); ca=runtime.admission_campaign_commands
campaign=ca.create(a,i.id,program_unit_id=p.id,academic_year_id=y.id,curriculum_id=cur.id,slug="admissions",title="Admissions fictives",summary="",opens_at=now-timedelta(days=1),closes_at=now+timedelta(days=10))
ca.add_requirement(a,i.id,campaign.id,code="DIPLOME",label="Diplôme fictif",required=True,document_required=True)
campaign=ca.publish(a,i.id,campaign.id,1)
app=runtime.applications_commands
x=app.create(st,campaign.id,given_names="Élève",family_name="FICTIF")
d=app.upload(st,x.id,"DIPLOME","fictif.pdf","application/pdf",b"%PDF-1.4\nfixture")
app.accept_consent(st,x.id,"privacy","2026-10","privacy")
app.accept_consent(st,x.id,"application_declaration","2026-10","declaration")
x=app.submit(st,x.id,x.row_version)
r=runtime.admission_center_commands
review=r.intake(a,i.id,x.id)
r.review_document(a,i.id,review.id,d.id,"accepted")
review=r.mark_complete(a,i.id,review.id,review.row_version)
review=r.decide(a,i.id,review.id,review.row_version,"admitted")
record=runtime.student_record_commands.matriculate(a,i.id,review.id,co.id)
for user,role in [(cashier,CampusRole.CASHIER),(officer,CampusRole.FINANCE_OFFICER),(registrar,CampusRole.REGISTRAR)]:
    c.invite_member(a,i.id,account_id=user["id"],role=role)
    c.accept_invitation(user["id"],i.id)
finance=runtime.student_finance_commands
reg=runtime.student_record_repo.registrations(record.id)[0]
schedule=finance.create_schedule(a,i.id,p.id,y.id,"Barème de recette","CDF")
finance.add_fee(a,i.id,schedule.id,"INS","Inscription fictive",100000,due_on=date(2026,9,15))
finance.add_fee(a,i.id,schedule.id,"MIN","Minerval fictif",200000,due_on=date(2026,10,15))
finance.publish(a,i.id,schedule.id)
finance.assess(a,i.id,schedule.id,record.id,reg.id)
intent=runtime.payment_gateway_commands.initiate(st,i.id,record.id,10000,"CDF","sandbox","+243810000000","lot4-"+key)
other=c.create_institution(a,name="Autre institut fictif",slug=f"lot4-other-{key}")
out={"owner":owner,"cashier":cashier,"student":student,"officer":officer,"registrar":registrar,"institution":{"id":i.id,"name":i.name},"other":other.id,"student_record":record.id,"matricule":record.matricule,"intent":intent.id,"academic_year":y.id,"registration":reg.id}
with open(sys.argv[1],"w",encoding="utf-8") as target:json.dump(out,target)
