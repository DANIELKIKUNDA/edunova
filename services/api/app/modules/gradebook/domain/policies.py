from app.modules.gradebook.domain.model import *


def compute_result(gradebook, components, marks, student_account_id):
 g=gradebook;stu=student_account_id
 marks={m.component_id:m for m in marks if m.state==MarkState.VALIDATED};parts=[];total=0.;complete=True
 for c in components:
  m=marks.get(c.id)
  if not m:complete=False;parts.append(f'{c.title}:pending');continue
  if m.attendance in {AttendanceOutcome.JUSTIFIED_ABSENCE,AttendanceOutcome.EXEMPT}:complete=False;parts.append(f'{c.title}:{m.attendance.value}');continue
  score=0.0 if m.attendance==AttendanceOutcome.ABSENT else m.score
  if score is None:complete=False;parts.append(f'{c.title}:pending');continue
  pct=score/c.max_score*100;total+=pct*c.weight_percent/100;parts.append(f'{c.title}:{score}/{c.max_score}')
 return AcademicResult(g.id,stu,round(total,2),bool(complete and total>=g.pass_percent),complete,tuple(parts),g.state==GradebookState.PUBLISHED)
