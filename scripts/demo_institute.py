"""Fill a local database with a fictitious institute, to look at every screen with real work in it.

    EDUNOVA_ENV=development DATABASE_URL=postgresql+psycopg://...@127.0.0.1/edunova_demo \\
        PYTHONPATH=services/api python scripts/demo_institute.py comptes_demo.json

Everything goes through the real commands, so the rules of the application hold here too.
Nobody in it exists. It refuses any database that is not local and named for it.
"""
from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from random import Random
from secrets import token_urlsafe
from urllib.parse import urlparse
from uuid import uuid4

url = urlparse(os.environ.get('DATABASE_URL', ''))
if (os.environ.get('EDUNOVA_ENV') not in {'development', 'test'} or url.hostname not in {'127.0.0.1', 'localhost'}
        or not url.path.startswith('/edunova_demo')):
    raise SystemExit('Le jeu de démonstration exige une base locale nommée edunova_demo.')

from app.modules.campus.domain.model import CampusRole, PeriodKind, UnitKind  # noqa: E402
from app.modules.identity.application.inputs import RegisterInput  # noqa: E402
from app.runtime import runtime as r  # noqa: E402

NOW = datetime.now(UTC)
TODAY = NOW.date()
DAY, HOUR = timedelta(days=1), timedelta(hours=1)
CENTS = 100
chance = Random(2027)
key = uuid4().hex[:6]
secret = token_urlsafe(12)
GIVEN = ('Aline', 'Benoît', 'Chantal', 'David', 'Esther', 'Fabrice', 'Grâce', 'Henri', 'Irène', 'Joël',
         'Kevine', 'Landry', 'Mireille', 'Nathan', 'Odette', 'Patrick', 'Rachel', 'Samuel', 'Thérèse', 'Yves')
FAMILY = ('Kalonji', 'Ilunga', 'Mwamba', 'Kabongo', 'Mutombo', 'Ngalula', 'Kasongo', 'Banza', 'Tshibanda', 'Mbayo')


@contextmanager
def on(commands, when):
    """Lets a command happen in the past: a drawer left open on Monday, a fee paid last month."""
    usual, commands.now = commands.now, lambda: when
    try:
        yield commands
    finally:
        commands.now = usual


def account(name, login):
    email = f'{login}-{key}@example.test'
    person, _ = r.identity_commands.register(RegisterInput(
        display_name=name, password=secret, email=email, device_name='Jeu de démonstration'))
    return person.id, email


class Institute:
    def __init__(self):
        self.owner, owner_email = account('Jeanne Mukendi', 'responsable')
        self.logins = {'Responsable': owner_email}
        self.id = r.campus_commands.create_institution(
            self.owner, name='Institut supérieur Lumière (exemple fictif)', slug=f'lumiere-{key}', city='Lubumbashi').id
        add = lambda kind, name, code, parent=None: r.campus_commands.add_unit(
            self.owner, self.id, kind=kind, name=name, code=code, parent_id=parent)
        self.health = add(UnitKind.FACULTY, 'Sciences de la santé', 'SANTE')
        self.tech = add(UnitKind.FACULTY, 'Sciences et technologies', 'TECH')
        self.programmes = {'MED': add(UnitKind.PROGRAM, 'Médecine', 'MED', self.health.id),
                           'INFO': add(UnitKind.PROGRAM, 'Informatique', 'INFO', self.tech.id),
                           'BIO': add(UnitKind.PROGRAM, 'Biologie', 'BIO', self.health.id)}
        start = TODAY.year if TODAY.month >= 9 else TODAY.year - 1
        year = lambda first: r.campus_commands.add_period(
            self.owner, self.id, kind=PeriodKind.ACADEMIC_YEAR, name=f'{first}-{first + 1}',
            starts_on=date(first, 9, 1), ends_on=date(first + 1, 8, 31))
        self.year, self.next_year = year(start), year(start + 1)

    def member(self, name, login, role, label, unit=None):
        person, email = account(name, login)
        r.campus_commands.invite_member(self.owner, self.id, account_id=person, role=role, unit_id=unit)
        r.campus_commands.accept_invitation(person, self.id)
        if label:
            self.logins[label] = email
        return person

    def promotion(self, programme, name, courses, level='BAC1'):
        """A published curriculum, a promotion that follows it, and a campaign to enter it."""
        unit = self.programmes[programme]
        catalog, by_code = r.academic_catalog_commands, {}
        plan = catalog.create(self.owner, self.id, program_unit_id=unit.id, effective_academic_year_id=self.year.id,
                              code=programme, title=f'Programme {unit.name}')
        for ue, code, title, credits in courses:
            by_code[code] = catalog.add_course(self.owner, self.id, plan.id, semester=1, ue_code=ue, code=code,
                                               title=title, credits=credits, total_hours=credits * 15)
        version = r.academic_catalog_repo.curriculum(self.id, plan.id).row_version
        catalog.publish(self.owner, self.id, plan.id, version)
        cohort = r.campus_commands.create_cohort(self.owner, self.id, program_unit_id=unit.id,
                                                 academic_period_id=self.year.id, name=name, level=level)
        catalog.bind_cohort(self.owner, self.id, plan.id, cohort.id)
        campaigns = r.admission_campaign_commands
        campaign = campaigns.create(
            self.owner, self.id, program_unit_id=unit.id, academic_year_id=self.year.id, curriculum_id=plan.id,
            slug=f'admission-{programme.lower()}', title=f'Admission en {unit.name}', summary='',
            opens_at=NOW - 30 * DAY, closes_at=NOW + 30 * DAY)
        campaigns.add_requirement(self.owner, self.id, campaign.id, code='DIPLOME', label='Diplôme d’État',
                                  required=True, document_required=True)
        campaigns.publish(self.owner, self.id, campaign.id, 1)
        return {'plan': plan, 'cohort': cohort, 'campaign': campaign, 'courses': by_code, 'unit': unit, 'students': []}

    def apply(self, promotion, given, family, login, sent):
        person, email = account(f'{given} {family}', login)
        desk = r.applications_commands
        file = desk.create(person, promotion['campaign'].id, given_names=given, family_name=family)
        paper = desk.upload(person, file.id, 'DIPLOME', 'diplome.pdf', 'application/pdf', b'%PDF-1.4\nexemple fictif')
        desk.accept_consent(person, file.id, 'privacy', '2026-10', 'privacy')
        desk.accept_consent(person, file.id, 'application_declaration', '2026-10', 'declaration')
        with on(desk, sent):
            file = desk.submit(person, file.id, file.row_version)
        return person, email, file, paper

    def enrol(self, promotion, given, family, login):
        person, email, file, paper = self.apply(promotion, given, family, login, NOW - 20 * DAY)
        desk = r.admission_center_commands
        review = desk.intake(self.owner, self.id, file.id)
        desk.review_document(self.owner, self.id, review.id, paper.id, 'accepted')
        review = desk.mark_complete(self.owner, self.id, review.id, review.row_version)
        review = desk.decide(self.owner, self.id, review.id, review.row_version, 'admitted')
        student = r.student_record_commands.matriculate(self.owner, self.id, review.id, promotion['cohort'].id)
        promotion['students'].append((student, person))
        return student, person, email


def open_course(school, promotion, code, teacher):
    subject, teaching = promotion['courses'][code], r.teaching_commands
    course = teaching.create_course(school.owner, school.id, code=code, title=subject.title)
    offering = teaching.create_offering(school.owner, school.id, course_id=course.id, cohort_id=promotion['cohort'].id,
                                        academic_period_id=school.year.id, label=subject.title)
    r.academic_delivery_commands.bind_offering(school.owner, school.id, offering.id, subject.id)
    if teacher:
        teaching.assign_teacher(school.owner, school.id, offering.id, teacher_account_id=teacher)
        offering = teaching.publish_offering(teacher, school.id, offering.id, offering.row_version)
    return offering


def lesson(school, teacher, offering, title, start, hours=2):
    return r.teaching_commands.add_session(teacher, school.id, offering.id, title=title, starts_at=start,
                                           ends_at=start + hours * HOUR)


def at(days, hour):
    return (NOW + days * DAY).replace(hour=hour, minute=0, second=0, microsecond=0)


def marks(school, promotion, teacher, offering, *, publish, exam_ended, forget=0):
    """A gradebook with one test and one exam; `forget` students have no mark for the test yet."""
    g, mine = r.gradebook_commands, (teacher, school.id)
    book = g.create(*mine, offering.id)
    test = g.add_component(*mine, book.id, title='Interrogation', kind='test', weight_percent=40, max_score=20)
    exam = g.add_component(*mine, book.id, title='Examen', kind='exam', weight_percent=60, max_score=20)
    g.create_exam_session(*mine, book.id, exam.id, kind='regular', starts_at=exam_ended - 3 * HOUR,
                          ends_at=exam_ended, room='Auditoire A')
    version = lambda: r.gradebook_repo.gradebook(school.id, book.id).row_version
    g.open(*mine, book.id, version())
    students = promotion['students']
    for _, person in students[:len(students) - forget]:
        g.set_mark(*mine, book.id, test.id, person, score=chance.randint(7, 19))
    if publish:
        for _, person in students:
            g.set_mark(*mine, book.id, exam.id, person, score=chance.randint(8, 18))
        g.lock(*mine, book.id, version())
        g.publish(*mine, book.id, version())


def teaching(school, medicine, computing, rose, paul):
    anatomy = open_course(school, medicine, 'ANAT', rose)
    histology = open_course(school, medicine, 'HISTO', rose)
    open_course(school, medicine, 'CHIM', None)
    algorithms = open_course(school, computing, 'ALGO', paul)
    algebra = open_course(school, computing, 'ALGB', paul)
    lesson(school, rose, anatomy, 'Les os du membre supérieur', NOW - HOUR)
    lesson(school, rose, histology, 'Les épithéliums', at(1, 8))
    lesson(school, rose, anatomy, 'Les muscles de l’épaule', at(3, 10))
    lesson(school, paul, algorithms, 'Les boucles', at(1, 13))
    for days in (3, 10, 17):
        lesson(school, rose, histology, f'Travaux pratiques, séance {20 - days}', at(-days, 8))
    lesson(school, paul, algebra, 'Espaces vectoriels', at(-12, 8))

    work = lambda teacher, offering, title, due: r.assignments_commands.create(
        teacher, school.id, offering.id, title=title, instructions='Répondez en quelques lignes.', due_at=due)
    for teacher, offering, promotion, title, due, hand_in in (
            (rose, histology, medicine, 'TP 1 : reconnaître un épithélium', NOW + 2 * DAY, 7),
            (rose, anatomy, medicine, 'Schéma de l’humérus', NOW - DAY, 11),
            (paul, algorithms, computing, 'Exercices sur les boucles', NOW + 5 * DAY, 4)):
        given = work(teacher, offering, title, due)
        r.assignments_commands.publish(teacher, school.id, given.id, given.row_version)
        for _, person in promotion['students'][1:hand_in + 1]:  # the first student still has to hand in
            r.assignments_commands.submit(person, school.id, given.id, text_content='Réponse fictive de l’étudiant.')

    marks(school, medicine, rose, anatomy, publish=True, exam_ended=NOW - 15 * DAY)
    marks(school, medicine, rose, histology, publish=False, exam_ended=NOW - 6 * DAY, forget=3)
    marks(school, computing, paul, algorithms, publish=True, exam_ended=NOW - 12 * DAY)
    marks(school, computing, paul, algebra, publish=False, exam_ended=NOW + 9 * DAY)


def money(school, promotions, cashier, colleague, officer):
    f, i = r.student_finance_commands, school.id
    for promotion, total in zip(promotions, (900, 600)):
        fees = f.create_schedule(school.owner, i, promotion['unit'].id, school.year.id,
                                 f'Frais {promotion["cohort"].name}', 'USD')
        for code, label, share, days in (('INSCR', 'Inscription', 2, -100), ('MIN1', 'Minerval, tranche 1', 4, -40),
                                         ('MIN2', 'Minerval, tranche 2', 4, 60)):
            f.add_fee(school.owner, i, fees.id, code, label, total * share * CENTS // 10, due_on=TODAY + days * DAY)
        f.publish(school.owner, i, fees.id)
        for student, _ in promotion['students'][:-2]:  # the last two were registered but never charged
            registration = r.student_record_repo.registrations(student.id)[0]
            f.assess(school.owner, i, fees.id, student.id, registration.id)
    f.create_schedule(school.owner, i, promotions[0]['unit'].id, school.year.id, 'Frais de stage', 'USD')

    def pay(who, promotion, students, share, total):
        for student, _ in promotion['students'][students]:
            f.payment(who, i, student.id, total * share * CENTS // 10, 'USD', 'cash', f'DEMO-{uuid4().hex[:10]}')
    medicine, computing = promotions
    for days, who, promotion, students, share, total, missing in (
            (45, cashier, medicine, slice(0, 8), 2, 900, 0), (20, cashier, medicine, slice(1, 6), 4, 900, 0),
            (4, colleague, computing, slice(0, 6), 2, 600, 5)):
        with on(f, NOW - days * DAY):
            f.open_cash(who, i, 'USD', 50 * CENTS)
            pay(who, promotion, students, share, total)
        with on(f, NOW - days * DAY + 8 * HOUR):
            received = len(promotion['students'][students]) * total * share * CENTS // 10
            f.close_cash(who, i, 50 * CENTS + received - missing * CENTS, 'Erreur de monnaie' if missing else None)
    with on(f, NOW - 3 * DAY):  # never closed
        f.open_cash(colleague, i, 'USD', 50 * CENTS)
    with on(f, NOW - 2 * HOUR):
        f.open_cash(cashier, i, 'USD', 50 * CENTS)
        pay(cashier, computing, slice(1, 4), 4, 600)


def jury(school, promotion, dean, secretary):
    """A session opened too early on purpose: it shows who still waits for marks."""
    j = r.jury_commands
    session = j.create(school.owner, school.id, promotion['cohort'].id, school.year.id, promotion['plan'].id,
                       'Première session', 0, 1, {'eliminatory_mark': 7})
    j.add_member(school.owner, school.id, session.id, dean, 'president')
    j.add_member(school.owner, school.id, session.id, secretary, 'secretary')
    j.evaluate_all(school.owner, school.id, session.id, 'Résultats officiels vérifiés')


def judged(school, promotion, marks_by_course, teacher, rules, credits):
    """Every mark published, then a jury that decides and publishes."""
    g, j, mine = r.gradebook_commands, r.jury_commands, (school.owner, school.id)
    for code, scores in marks_by_course.items():
        offering = open_course(school, promotion, code, teacher)
        book = g.create(*mine, offering.id)
        exam = g.add_component(*mine, book.id, title='Examen', kind='exam', weight_percent=100, max_score=20)
        version = lambda: r.gradebook_repo.gradebook(school.id, book.id).row_version
        g.open(*mine, book.id, version())
        for (_, person), score in zip(promotion['students'], scores, strict=True):
            g.set_mark(*mine, book.id, exam.id, person, score=score)
        g.lock(*mine, book.id, version())
        g.publish(*mine, book.id, version())
    session = j.create(*mine, promotion['cohort'].id, school.year.id, promotion['plan'].id, 'Première session', credits, 1, rules)
    j.add_member(*mine, session.id, school.owner, 'president')
    j.evaluate_all(*mine, session.id, 'Résultats officiels vérifiés')
    j.adopt_all(*mine, session.id, 'Conforme aux cotes')
    j.lock(*mine, session.id, session.row_version)
    j.generate_minutes(*mine, session.id)
    j.publish(*mine, session.id, session.row_version + 1)
    return session


def second_session(school, teacher):
    """A small promotion already judged once: its resits are open, and one student waits for a second chance."""
    promotion = school.promotion('BIO', 'Bac 1 Biologie', (
        ('UE1', 'PHYSIO', 'Physiologie', 15), ('UE2', 'BIOCH', 'Biochimie', 15)))
    for n, given in enumerate(GIVEN[:4]):
        *_, email = school.enrol(promotion, given, FAMILY[n + 3], f'bio{n + 1}')
    school.logins['Étudiant au rattrapage'] = email
    mine = school.owner, school.id
    session = judged(school, promotion, {'PHYSIO': (14, 12, 8, 6), 'BIOCH': (13, 7.5, 12, 9)}, teacher,
                     {'compensate_in_semester': False}, 30)
    r.resit_commands.open(*mine, session.id, 'Rattrapage de septembre')
    for version, name, level, courses in ((2, 'Bac 2 Biologie', 'BAC2', ('GENET', 'ECOL')),
                                          (3, 'Bac 1 Biologie', 'BAC1', ('PHYSIO', 'BIOCH'))):
        catalog = r.academic_catalog_commands
        plan = catalog.create(*mine, program_unit_id=promotion['unit'].id, effective_academic_year_id=school.next_year.id,
                              code='BIO', title=f'Programme {name}', version=version)
        for code in courses:
            catalog.add_course(*mine, plan.id, semester=1, ue_code=f'UE-{code}', code=code, title=code.title(), credits=15,
                               total_hours=225)
        catalog.publish(*mine, plan.id, r.academic_catalog_repo.curriculum(school.id, plan.id).row_version)
        cohort = r.campus_commands.create_cohort(*mine, program_unit_id=promotion['unit'].id,
                                                 academic_period_id=school.next_year.id, name=name, level=level)
        catalog.bind_cohort(*mine, plan.id, cohort.id)


def finalists(school):
    """The last year of a programme whose first two years were made on paper, before EduNova."""
    unit = r.campus_commands.add_unit(school.owner, school.id, kind=UnitKind.PROGRAM, name='Nutrition', code='NUT',
                                      parent_id=school.health.id)
    school.programmes['NUT'] = unit
    promotion = school.promotion('NUT', 'Bac 3 Nutrition', (
        ('UE5', 'DIET', 'Diététique clinique', 30), ('UE6', 'SPUB', 'Santé publique', 30)), level='BAC3')
    for n, given in enumerate(GIVEN[10:15]):
        *_, email = school.enrol(promotion, given, FAMILY[n], f'nut{n + 1}')
        if not n:
            school.logins['Finaliste'] = email
    judged(school, promotion, {'DIET': (16, 13, 12, 14.5, 9), 'SPUB': (15, 14, 11, 16, 7)}, None,
           {'semesters': (1,), 'compensate_in_semester': False, 'honours': 'distinction'}, 60)


def masters(school):
    """Next year, the graduates of the institute may go on."""
    catalog, mine, unit = r.academic_catalog_commands, (school.owner, school.id), school.programmes['NUT']
    plan = catalog.create(*mine, program_unit_id=unit.id, effective_academic_year_id=school.next_year.id, code='MNUT',
                          title='Programme Master Nutrition', version=2)
    for semester, code, title, level in ((1, 'NCLIN', 'Nutrition clinique', 'M1'), (2, 'RECH', 'Méthodes de recherche', 'M1'),
                                         (3, 'POLNUT', 'Politiques nutritionnelles', 'M2'), (4, 'MEM', 'Mémoire', 'M2')):
        catalog.add_course(*mine, plan.id, semester=semester, ue_code=f'UE-{code}', code=code, title=title, credits=30,
                           total_hours=450, level=level)
    catalog.publish(*mine, plan.id, r.academic_catalog_repo.curriculum(school.id, plan.id).row_version)
    cohort = r.campus_commands.create_cohort(*mine, program_unit_id=unit.id, academic_period_id=school.next_year.id,
                                             name='Master 1 Nutrition', level='M1')
    catalog.bind_cohort(*mine, plan.id, cohort.id)


def offices(school, medicine, computing):
    desk = r.service_desk_commands
    for (student, person), kind, subject, days in zip(
            medicine['students'], ('attestation', 'admin_correction', 'transcript', 'appeal', 'other'),
            ('Attestation de fréquentation', 'Mon prénom est mal écrit', 'Relevé du premier semestre',
             'Recours sur la cote d’anatomie', 'Changer de groupe de TP'), (1, 2, 4, 6, 9)):
        with on(desk, NOW - days * DAY):
            request = desk.create(person, school.id, student.id, kind, subject, 'Demande fictive.')
        if kind in ('transcript', 'appeal'):
            desk.transition(school.owner, school.id, request.id, 'in_review', 1)
        if kind == 'appeal':
            desk.transition(school.owner, school.id, request.id, 'action_required', 2, 'Joignez votre copie.')
    for (student, _), category, severity, why in zip(
            medicine['students'][3:] + computing['students'][2:3], ('attendance', 'academic', 'engagement'),
            ('high', 'medium', 'low'), ('Quatre absences de suite', 'Deux cotes sous la moitié', 'Aucun travail remis')):
        r.student_success_commands.create(school.owner, school.id, student.id, category, severity, why)
    for n, days in enumerate((8, 5, 2, 1)):
        school.apply(medicine if n % 2 else computing, GIVEN[n + 12], 'Kitenge', f'candidat{n + 1}', NOW - days * DAY)
    r.student_hold_commands.place(school.owner, school.id, medicine['students'][0][0].id,
                                  'Photocopie du diplôme à remettre', ['diploma'])


def main(target):
    school = Institute()
    medicine = school.promotion('MED', 'Bac 1 Médecine', (
        ('UE1', 'ANAT', 'Anatomie générale', 6), ('UE1', 'HISTO', 'Histologie générale', 4),
        ('UE2', 'CHIM', 'Chimie générale', 4)))
    computing = school.promotion('INFO', 'Bac 1 Informatique', (
        ('UE1', 'ALGO', 'Algorithmique', 6), ('UE2', 'ALGB', 'Algèbre linéaire', 4)))
    people = {
        'rector': ('Pr Élie Kayembe', 'recteur', CampusRole.RECTOR, 'Recteur'),
        'secretary': ('Claire Mujinga', 'secretaire', CampusRole.ACADEMIC_ADMIN, 'Secrétaire académique'),
        'dean': ('Dr Marc Kazadi', 'doyen', CampusRole.FACULTY_ADMIN, 'Doyen (santé)', school.health.id),
        'registrar': ('Sylvie Bukasa', 'appariteur', CampusRole.REGISTRAR, 'Apparitorat'),
        'cashier': ('Junior Lukusa', 'caissier', CampusRole.CASHIER, 'Caisse'),
        'colleague': ('Nadine Mpoyi', 'caissier2', CampusRole.CASHIER, None),
        'officer': ('Hervé Katumba', 'finances', CampusRole.FINANCE_OFFICER, 'Responsable des finances'),
        'rose': ('Dr Rose Kabeya', 'enseignant', CampusRole.TEACHER, 'Enseignante', medicine['unit'].id),
        'paul': ('Ir Paul Mutamba', 'enseignant2', CampusRole.TEACHER, None, computing['unit'].id)}
    staff = {role: school.member(*who) for role, who in people.items()}
    for promotion, size in ((medicine, 14), (computing, 10)):
        for n in range(size):
            code = promotion['cohort'].name.split()[-1][:3].lower()
            *_, email = school.enrol(promotion, GIVEN[n], FAMILY[(n * 3 + size) % len(FAMILY)], f'{code}{n + 1}')
            if promotion is medicine and n == 0:
                school.logins['Étudiante'] = email
    teaching(school, medicine, computing, staff['rose'], staff['paul'])
    money(school, (medicine, computing), staff['cashier'], staff['colleague'], staff['officer'])
    jury(school, medicine, staff['dean'], staff['secretary'])
    offices(school, medicine, computing)
    second_session(school, staff['rose'])
    finalists(school)
    masters(school)
    with open(target, 'w', encoding='utf-8') as file:
        json.dump({'institution': school.id, 'mot_de_passe': secret, 'comptes': school.logins}, file,
                  ensure_ascii=False, indent=2)
    print(f'Institut fictif prêt. Comptes écrits dans {target}.')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'comptes_demo.json')
