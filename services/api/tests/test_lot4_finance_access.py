import pytest
from app.runtime import runtime
from app.modules.campus.domain.model import CampusRole,MembershipState
from test_student_finance_phase6 import finance_student

def test_finance_roles_and_private_statement():
    a,i,app,s,reg,schedule,charges=finance_student('lot4-roles')
    _,other,other_app,other_student,*_=finance_student('lot4-other')
    for account,role in [('lot4-cashier',CampusRole.CASHIER),('lot4-finance',CampusRole.FINANCE_OFFICER),('lot4-auditor',CampusRole.AUDITOR)]:
        runtime.campus_commands.invite_member(a,i.id,account_id=account,role=role)
        runtime.campus_commands.accept_invitation(account,i.id)
    queries=runtime.student_finance_queries;cmd=runtime.student_finance_commands
    cashier='lot4-cashier';officer='lot4-finance';auditor='lot4-auditor'
    assert {x.id for x in queries.board(officer,i.id)['students']}=={s.id}
    assert queries.board(officer,i.id)['recovery'][s.id]['CDF']['remaining_minor']==300000
    assert queries.my_details(app.account_id,i.id)['student'].id==s.id
    with pytest.raises(PermissionError):queries.board(app.account_id,i.id)
    with pytest.raises((PermissionError,ValueError)):queries.student_detail(cashier,i.id,other_student.id)
    with pytest.raises(PermissionError):queries.board(cashier,other.id)
    with pytest.raises(PermissionError):cmd.create_schedule(cashier,i.id,s.program_unit_id,reg.academic_year_id,'denied')
    with pytest.raises(PermissionError):cmd.open_cash(auditor,i.id)
    cmd.open_cash(cashier,i.id,'CDF',1000)
    with pytest.raises(ValueError,match='confirmation_required'):
        cmd.payment(cashier,i.id,s.id,10000,'CDF','mobile_money','fake')
    receipt=cmd.payment(cashier,i.id,s.id,125000,'CDF','cash','LOT4-CASH')
    assert queries.my_details(app.account_id,i.id)['balances_by_currency']=={'CDF':175000}
    assert queries.student_detail(officer,i.id,s.id)['receipts'][0].id==receipt.id
    assert len(queries.board(cashier,i.id)['cash_sessions'])==1
    with pytest.raises(ValueError,match='variance_reason_required'):cmd.close_cash(cashier,i.id,0)
    closed=cmd.close_cash(cashier,i.id,126000)
    assert closed.variance_minor==0
    assert cmd.payment(cashier,i.id,s.id,125000,'CDF','cash','LOT4-CASH').id==receipt.id
    with pytest.raises(ValueError,match='refund_session_required'):cmd.refund(officer,i.id,receipt.id,'closed drawer')
    m=runtime.campus_repo.membership(i.id,app.account_id)
    runtime.campus_commands.set_member_state(a,i.id,app.account_id,MembershipState.SUSPENDED,m.row_version)
    with pytest.raises(PermissionError):queries.my_details(app.account_id,i.id)

def test_role_grant_finance_only_from_institutional_authority():
    a,i,*_=finance_student('lot4-grant')
    runtime.campus_commands.invite_member(a,i.id,account_id='lot4-academic',role=CampusRole.ACADEMIC_ADMIN)
    runtime.campus_commands.accept_invitation('lot4-academic',i.id)
    with pytest.raises(PermissionError):
        runtime.campus_commands.invite_member('lot4-academic',i.id,account_id='fake-cash',role=CampusRole.CASHIER)

def test_pdf_from_persisted_receipt_and_tenant_permissions():
    import fitz
    a,i,app,s,*_=finance_student('lot4-pdf')
    other_a,other,*_=finance_student('lot4-pdf-other')
    cmd=runtime.student_finance_commands
    queries=runtime.student_finance_queries
    cmd.open_cash(a,i.id,'CDF',0)
    receipt=cmd.payment(a,i.id,s.id,125000,'CDF','cash','LOT4-PDF')
    reference,pdf=queries.receipt_pdf(app.account_id,i.id,receipt.id)
    assert reference==receipt.reference
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        page=''.join(p.get_text() for p in doc)
        assert reference in page and '1250.00 CDF' in page and s.matricule in page
    with pytest.raises((PermissionError,ValueError)):
        queries.receipt_pdf(other_a,other.id,receipt.id)
    cmd.refund(a,i.id,receipt.id,'correction')
    _,pdf=queries.receipt_pdf(app.account_id,i.id,receipt.id)
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        assert 'ANNULÉ' in doc[0].get_text()


def test_plan_requires_one_currency():
    from dataclasses import replace
    from app.modules.student_finance.domain.policies import payment_plan_currency
    from datetime import date
    a,i,app,s,reg,schedule,charges=finance_student('lot4-plan')
    with pytest.raises(ValueError,match='currency_ambiguous'):
        payment_plan_currency([charges[0],replace(charges[0],currency='USD')])
    plan,lines=runtime.student_finance_commands.create_payment_plan(a,i.id,s.id,reg.id,'Échéancier','Motif',[(1,150000,date(2027,10,1)),(2,150000,date(2027,11,1))])
    assert plan.currency=='CDF'
    assert runtime.student_finance_queries.my_details(app.account_id,i.id)['payment_plans'][0]['plan'].currency=='CDF'
