"""Read side of the jury: nothing here writes."""
from app.modules.jury.application.access import require_officer, require_session
from app.modules.jury.application.transcripts import Transcripts
from app.modules.jury.domain.lmd import grid_columns, ranked
from app.modules.jury.domain.policies import (ensure_evidence_current, eligible_jury_member, ensure_student_in_scope, session_registrations, ensure_curriculum_governs_cohort, is_jury_student)


class JuryQueries:
    def __init__(self, repo, campus, students=None, academic=None, results=None, renderers=None):
        self.repo = repo
        self.campus = campus
        self.students = students
        self.academic = academic
        self.transcripts = Transcripts(students, academic, results)
        self.renderers = renderers or {}

    def get(self, actor, institution, session_id):
        require_officer(self.campus, institution, actor)
        return require_session(self.repo, institution, session_id)

    def outcomes(self, actor, institution, session_id):
        self.get(actor, institution, session_id)
        return self.repo.outcomes(session_id)

    def sessions(self, actor, institution):
        require_officer(self.campus,institution,actor)
        return self.repo.list_sessions(institution)

    def options(self,actor,institution):
        require_officer(self.campus,institution,actor)
        options={}
        for st in self.students.list_by_institution(institution):
            cohort=self.campus.cohort(institution,st.cohort_id)
            curriculum=self.academic.curriculum(institution,st.curriculum_id)
            binding=self.academic.binding_for_cohort(institution,st.cohort_id)
            if not cohort or not curriculum:continue
            year=curriculum.effective_academic_year_id
            try:ensure_curriculum_governs_cohort(binding,curriculum,curriculum.id,year,cohort)
            except ValueError:continue
            c=self.campus.cohort_label(institution,st.cohort_id)
            y=self.campus.period_label(institution,year)
            options[st.cohort_id]={'cohort_id':st.cohort_id,'curriculum_id':curriculum.id,'academic_year_id':year,
                'cohort_name':c.name if c else '', 'year_name':y.name if y else '', 'curriculum_name':curriculum.title}
        return list(options.values())

    def board(self,actor,institution,session_id):
        session=self.get(actor,institution,session_id)
        outcomes={o.student_id:o for o in self.repo.outcomes(session_id)}
        students=[]
        for st in self.students.list_by_institution(institution):
            try:ensure_student_in_scope(st,session,institution)
            except ValueError:
                if st.id not in outcomes:continue
            if st.id not in outcomes and not session_registrations(session,self.students.registrations(st.id)):continue
            students.append({'student_id':st.id,'name':f'{st.given_names} {st.family_name}'.strip(),'matricule':st.matricule,
                'outcome':outcomes.get(st.id),'votes':self.repo.votes(session_id,st.id)})
        members=self.repo.members(session_id)
        def name(account):
            person=self.people(institution,account) if getattr(self,'people',None) else {}
            return person.get('display_name') or 'Nom non renseigné'
        return {'session':session,'students':students,'members':[{'member':m,'name':name(m.account_id),'active':eligible_jury_member(self.campus.active_member(institution,m.account_id))} for m in members],
                'eligible_members':[{'account_id':m.account_id,'name':name(m.account_id)} for m in self.campus.active_members(institution) if eligible_jury_member(m) and m.account_id not in {x.account_id for x in members}],
                'minutes':self.repo.minutes(session_id)}

    def grid(self, actor, institution, session_id):
        """Every student of the session with marks, units, credits and proposed decision."""
        session = self.get(actor, institution, session_id)
        session.ensure_rules()
        # Once locked, the grid is that of the students judged, whatever they became since.
        judged = None if session.is_open else {o.student_id for o in self.repo.outcomes(session_id)}
        rows = []
        for student in self.students.list_by_institution(institution):
            if not session_registrations(session, self.students.registrations(student.id)):
                continue
            if judged is not None and student.id not in judged:
                continue
            rows.append({'student_id': student.id, 'matricule': student.matricule,
                         'name': f'{student.family_name} {student.given_names}'.strip(),
                         'transcript': self.transcripts.of_student(session, student.id)})
        cohort = self.campus.cohort_label(institution, session.cohort_id)
        year = self.campus.period_label(institution, session.academic_year_id)
        house = self.campus.public_institution(institution)
        return {'session': session, 'students': list(ranked(rows)), 'courses': grid_columns(row['transcript'] for row in rows),
                'cohort_name': cohort.name if cohort else '', 'year_name': year.name if year else '',
                'institution_name': house.name if house else ''}

    def document(self, actor, institution, session_id, kind):
        """The honours list is official: it exists only once the session is locked."""
        session = self.get(actor, institution, session_id)
        session.ensure_document_allowed(kind)
        if not session.is_open:
            ensure_evidence_current(self.repo.outcomes(session_id),
                                    lambda student_id: self.transcripts.evidence(session, student_id))
        return self.renderers[kind](self.grid(actor, institution, session_id))

    def student_decisions(self,actor,institution):
        member=self.campus.active_member(institution,actor)
        if not member or not is_jury_student(member.role):
            raise PermissionError('jury_student_required')
        student=self.students.by_account(institution,actor)
        if not student:return []
        return [{'session':s,'outcome':o} for s,o in self.repo.published_decisions(institution,student.id)]
