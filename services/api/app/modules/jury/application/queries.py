"""Read side of the jury: nothing here writes."""
from app.modules.student_holds.application.contracts import Process
from app.modules.student_holds.application.ports import StudentHolds
from app.modules.access_control.application.contracts import Permission as P
from app.modules.jury.application.access import holds, may_sit, require_right, require_session
from app.modules.jury.application.roster import Roster
from app.modules.jury.application.transcripts import Transcripts
from app.modules.jury.domain.lmd import grid_columns, ranked
from app.modules.jury.domain.model import must_take_again
from app.modules.jury.domain.policies import (complete_files, ensure_evidence_current, files_waiting, session_registrations, ensure_curriculum_governs_cohort, is_jury_student, is_published_session)


class JuryQueries:
    def __init__(self, repo, campus, students=None, academic=None, results=None, renderers=None,
                 holds: StudentHolds | None = None, resits=None):
        self.holds = holds
        self.resits = resits
        self.repo = repo
        self.campus = campus
        self.students = students
        self.academic = academic
        self.transcripts = Transcripts(students, academic, results, resits)
        self.roster = Roster(repo, students)
        self.renderers = renderers or {}

    def get(self, actor, institution, session_id, permission=P.JURY_VIEW):
        require_right(self.campus, institution, actor, permission)
        session = require_session(self.repo, institution, session_id)
        require_right(self.campus, institution, actor, permission, session.cohort_id)
        return session

    def outcomes(self, actor, institution, session_id):
        self.get(actor, institution, session_id)
        return self.repo.outcomes(session_id)

    def sessions(self, actor, institution):
        require_right(self.campus,institution,actor,P.JURY_VIEW)
        member=self.campus.active_member(institution,actor)
        return [x for x in self.repo.list_sessions(institution) if holds(self.campus,institution,member,P.JURY_VIEW,x.cohort_id)]

    def listing(self, actor, institution):
        """Sessions often share a name: the promotion and the year tell them apart."""
        found = []
        for session in self.sessions(actor, institution):
            cohort = self.campus.cohort_label(institution, session.cohort_id)
            year = self.campus.period_label(institution, session.academic_year_id)
            found.append({'session': session, 'cohort_name': cohort.name if cohort else '', 'year_name': year.name if year else ''})
        return found

    def options(self,actor,institution):
        require_right(self.campus,institution,actor,P.JURY_CREATE)
        member=self.campus.active_member(institution,actor)
        options={}
        for st in self.students.list_by_institution(institution):
            cohort=self.campus.cohort(institution,st.cohort_id)
            curriculum=self.academic.curriculum(institution,st.curriculum_id)
            binding=self.academic.binding_for_cohort(institution,st.cohort_id)
            if not cohort or not curriculum or not holds(self.campus,institution,member,P.JURY_CREATE,st.cohort_id):continue
            year=curriculum.effective_academic_year_id
            try:ensure_curriculum_governs_cohort(binding,curriculum,curriculum.id,year,cohort)
            except ValueError:continue
            c=self.campus.cohort_label(institution,st.cohort_id)
            y=self.campus.period_label(institution,year)
            options[st.cohort_id]={'cohort_id':st.cohort_id,'curriculum_id':curriculum.id,'academic_year_id':year,
                'cohort_name':c.name if c else '', 'year_name':y.name if y else '', 'curriculum_name':curriculum.title,
                'after_resits':bool(self.resits and self.resits.has_resits(institution,st.cohort_id,year))}
        return list(options.values())

    def board(self,actor,institution,session_id):
        session=self.get(actor,institution,session_id)
        outcomes={o.student_id:o for o in self.repo.outcomes(session_id)}
        students=[];expected={s.id for s in self.roster.expected(session)}
        for st in self.students.list_by_institution(institution):
            if st.id not in outcomes and st.id not in expected:continue
            students.append({'student_id':st.id,'name':f'{st.given_names} {st.family_name}'.strip(),'matricule':st.matricule,
                'outcome':outcomes.get(st.id),'votes':self.repo.votes(session_id,st.id),
                'missing':self.transcripts.missing(session,st.id) if session.is_open else [],
                'again':self._again(session,outcomes.get(st.id))})
        members=self.repo.members(session_id)
        def name(account):
            person=self.people(institution,account) if getattr(self,'people',None) else {}
            return person.get('display_name') or 'Nom non renseigné'
        return {'session':session,'students':students,'waiting':files_waiting(outcomes.values(),expected),'members':[{'member':m,'name':name(m.account_id),'active':may_sit(self.campus,institution,self.campus.active_member(institution,m.account_id),session.cohort_id)} for m in members],
                'eligible_members':[{'account_id':m.account_id,'name':name(m.account_id)} for m in self.campus.active_members(institution) if may_sit(self.campus,institution,m,session.cohort_id) and m.account_id not in {x.account_id for x in members}],
                'resits_ready':bool(self.resits and session.rules and is_published_session(session) and any(s['again'] for s in students)
                    and not self.resits.opened_from(session_id)),
                'minutes':self.repo.minutes(session_id)}

    def _again(self, session, outcome):
        """Titles of the courses this decision sends back to an examination."""
        if not session.rules or not outcome or not must_take_again(outcome.decision):
            return []
        return [c.course_title for c, _ in self.transcripts.to_take_again(session, outcome.student_id)]

    def grid(self, actor, institution, session_id):
        """Every student of the session with marks, units, credits and proposed decision."""
        session = self.get(actor, institution, session_id)
        session.ensure_rules()
        # Once locked, the grid is that of the students judged, whatever they became since.
        outcomes = self.repo.outcomes(session_id)
        judged = None if session.is_open else {o.student_id for o in complete_files(outcomes)}
        postponed = {o.student_id for o in outcomes} - judged if judged is not None else set()
        rows, waiting = [], []
        for student in self.students.list_by_institution(institution):
            if not session_registrations(session, self.students.registrations(student.id)):
                continue
            if student.id in postponed:
                waiting.append(f'{student.family_name} {student.given_names}'.strip() + f' ({student.matricule})')
            if judged is not None and student.id not in judged:
                continue
            rows.append({'student_id': student.id, 'matricule': student.matricule,
                         'name': f'{student.family_name} {student.given_names}'.strip(),
                         'transcript': self.transcripts.of_student(session, student.id)})
        cohort = self.campus.cohort_label(institution, session.cohort_id)
        year = self.campus.period_label(institution, session.academic_year_id)
        house = self.campus.public_institution(institution)
        return {'session': session, 'postponed': sorted(waiting), 'students': list(ranked(rows)), 'courses': grid_columns(row['transcript'] for row in rows),
                'cohort_name': cohort.name if cohort else '', 'year_name': year.name if year else '',
                'institution_name': house.name if house else ''}

    def document(self, actor, institution, session_id, kind):
        """The honours list is official: it exists only once the session is locked."""
        session = self.get(actor, institution, session_id, P.JURY_DOCUMENTS)
        session.ensure_document_allowed(kind)
        if not session.is_open:
            ensure_evidence_current(complete_files(self.repo.outcomes(session_id)),
                                    lambda student_id: self.transcripts.evidence(session, student_id))
        return self.renderers[kind](self.grid(actor, institution, session_id))

    def student_decisions(self,actor,institution):
        member=self.campus.active_member(institution,actor)
        if not member or not is_jury_student(member.role):
            raise PermissionError('jury_student_required')
        student=self.students.by_account(institution,actor)
        if not student:return []
        if self.holds:self.holds.ensure_clear(institution,student.id,Process.MARKS)
        return [{'session':s,'outcome':o} for s,o in self.repo.published_decisions(institution,student.id)]
