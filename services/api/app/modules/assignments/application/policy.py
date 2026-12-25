"""Rules shared by the read and write sides of assignments."""


from app.modules.assignments.domain.model import MAX_ATTACHMENT_BYTES, STUDENT_VISIBLE_STATES


class AssignmentPolicy:
 storage=None
 scanner=None
 notifier=None
 ai_grader=None
 people=None
 FILE_MAX_BYTES=MAX_ATTACHMENT_BYTES
 STUDENT_VISIBLE=STUDENT_VISIBLE_STATES
