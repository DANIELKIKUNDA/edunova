"""Rules shared by the read and write sides of assignments."""


from app.modules.assignments.domain.model import AssignmentState


class AssignmentPolicy:
 storage=None
 scanner=None
 notifier=None
 ai_grader=None
 people=None
 FILE_MAX_BYTES=20*1024*1024
 STUDENT_VISIBLE={AssignmentState.SCHEDULED,AssignmentState.PUBLISHED,AssignmentState.CLOSED,AssignmentState.GRADING,AssignmentState.RESULTS_PUBLISHED}
