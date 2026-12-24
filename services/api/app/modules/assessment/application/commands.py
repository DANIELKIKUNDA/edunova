"""Write side of assessment: each command is one transaction."""
from __future__ import annotations
from app.shared.application.ports.unit_of_work import transactional
from datetime import timedelta
from hashlib import sha256
from math import floor
import re
import unicodedata
import xml.etree.ElementTree as ET
from uuid import uuid4
from app.modules.assessment.domain.model import *


class AssessmentCommands:
 def __init__(self, queries, unit_of_work, repo,now,audit=None):self.queries=queries;self.unit_of_work=unit_of_work;self.repo=repo;self.now=now;self.audit=audit
 def _save_origin(self,q,source_document_id,source_format,external_id,original_text,bloom,confidence):
  fp=self.queries.fingerprint(original_text);dup=False
  if hasattr(self.repo,'origin_by_fingerprint'):dup=self.repo.origin_by_fingerprint(fp) is not None
  if dup:return None,True
  o=QuestionOrigin(uuid4().hex,q.id,source_document_id,ImportFormat(source_format),external_id,original_text,sha256(original_text.encode()).hexdigest(),fp,bloom,confidence,ReviewStatus.NEEDS_REVIEW)
  if hasattr(self.repo,'save_origin'):self.repo.save_origin(o)
  return o,False
 def import_gift(self,bank_id,course_id,source_document_id,text,chapter_id=None):
  ids=[];dups=reject=0;warnings=[]
  # Industrial subset: title optional, single/multiple choice and true/false. Unsupported blocks fail visibly.
  blocks=[b.strip() for b in re.split(r'\n\s*\n',text) if b.strip() and not b.lstrip().startswith('//')]
  for block in blocks:
   try:
    accepted=None
    with self.unit_of_work.transaction():
     title=None;m=re.match(r'::([^:]+)::(.*)',block,re.S)
     if m:title,block=m.group(1).strip(),m.group(2).strip()
     mm=re.match(r'(.+?)\s*\{(.*)\}\s*$',block,re.S)
     if not mm:reject+=1;warnings.append('unsupported_gift_block');continue
     prompt,ans=mm.group(1).strip(),mm.group(2).strip();choices=[];correct=[]
     if ans.upper() in ('T','TRUE','F','FALSE'):
      kind=QuestionType.TRUE_FALSE;choices=['Vrai','Faux'];correct=['Vrai' if ans.upper() in ('T','TRUE') else 'Faux']
     else:
      tokens=re.findall(r'([~=])([^~=]+)',ans);choices=[v.strip() for _,v in tokens];correct=[v.strip() for sig,v in tokens if sig=='='];kind=QuestionType.MULTIPLE if len(correct)>1 else QuestionType.SINGLE
     if not correct:raise ValueError('gift_answer_missing')
     bloom,conf=self.queries.infer_bloom(prompt);q=self.create_question(bank_id,course_id,chapter_id,kind,prompt,choices,correct,'Importé depuis questionnaire historique — explication à enrichir avant approbation.',(),block,False,1,max(1,min(5,1+list(BloomLevel).index(bloom)//2)),bloom,f'Évaluer: {prompt[:120]}',(),(),False)
     origin,dup=self._save_origin(q,source_document_id,ImportFormat.GIFT,title,block,bloom,conf)
     if dup:
      dups+=1
      # imported duplicate must not pollute the usable bank
      if hasattr(self.repo,'delete_question'):self.repo.delete_question(q.id)
     else:accepted=q.id
    if accepted:ids.append(accepted)
   except Exception as e:reject+=1;warnings.append(f'gift_rejected:{type(e).__name__}')
  return QuestionImportReport(source_document_id,'gift',len(ids),dups,reject,tuple(ids),tuple(warnings))
 def import_moodle_xml(self,bank_id,course_id,source_document_id,text,chapter_id=None):
  ids=[];dups=reject=0;warnings=[]
  try:root=ET.fromstring(text)
  except ET.ParseError:raise ValueError('invalid_moodle_xml')
  for node in root.findall('.//question'):
   typ=node.get('type','');
   if typ=='category':continue
   try:
    accepted=None
    with self.unit_of_work.transaction():
     prompt=''.join(node.findtext('questiontext/text','')).strip();name=node.findtext('name/text')
     answers=node.findall('answer');choices=[];correct=[]
     for a in answers:
      value=(a.findtext('text') or '').strip();choices.append(value)
      if float(a.get('fraction','0'))>0:correct.append(value)
     if typ=='truefalse':kind=QuestionType.TRUE_FALSE
     elif typ=='multichoice':kind=QuestionType.MULTIPLE if len(correct)>1 else QuestionType.SINGLE
     elif typ in ('shortanswer','essay'):kind=QuestionType.SHORT if typ=='shortanswer' else QuestionType.EXERCISE
     else:reject+=1;warnings.append(f'unsupported_moodle_type:{typ}');continue
     if kind in {QuestionType.SHORT,QuestionType.EXERCISE} and not correct:correct=['manual_review_required']
     bloom,conf=self.queries.infer_bloom(prompt);original=ET.tostring(node,encoding='unicode')
     q=self.create_question(bank_id,course_id,chapter_id,kind,prompt,choices,correct,'Importé depuis Moodle XML — correction éditoriale requise.',(),original,False,1,2,bloom,f'Évaluer: {prompt[:120]}')
     origin,dup=self._save_origin(q,source_document_id,ImportFormat.MOODLE_XML,name,original,bloom,conf)
     if dup:
      dups+=1
      if hasattr(self.repo,'delete_question'):self.repo.delete_question(q.id)
     else:accepted=q.id
    if accepted:ids.append(accepted)
   except Exception as e:reject+=1;warnings.append(f'moodle_rejected:{type(e).__name__}')
  return QuestionImportReport(source_document_id,'moodle_xml',len(ids),dups,reject,tuple(ids),tuple(warnings))
 @transactional
 def create_question(self,bank_id,course_id,chapter_id,kind,prompt,choices,correct,explanation,pages,source_text,approved=True,points=1,difficulty=2,bloom_level=BloomLevel.UNDERSTAND,learning_objective='',cognitive_steps=(),distractor_rationales=(),clinical_vignette=False):
  kind=ExamQuestion.ensure_well_formed(kind,prompt,choices,correct)
  report=self.queries.evaluate_question_quality(kind,prompt,choices,correct,explanation,pages,bloom_level,learning_objective,cognitive_steps,distractor_rationales,clinical_vignette)
  # Legacy/editorial drafts remain ingestible; approval for industrial profiles is enforced by blueprint quality gates.
  q=ExamQuestion(uuid4().hex,bank_id,course_id,chapter_id,kind,prompt.strip(),tuple(choices),tuple(correct),explanation.strip(),tuple(sorted(set(pages))),sha256(source_text.encode()).hexdigest(),difficulty,approved,points,BloomLevel(bloom_level),learning_objective.strip(),tuple(cognitive_steps),tuple(distractor_rationales),report.score,clinical_vignette);self.repo.save_question(q);return q
 @transactional
 def create_blueprint(self,title,course_id,duration_minutes,question_count,pass_percent=60,shuffle=True,bloom_distribution=None,min_quality_score=0):
  b=ExamBlueprint.create(uuid4().hex,title,course_id,duration_minutes,question_count,pass_percent,shuffle,bloom_distribution,min_quality_score);self.repo.save_blueprint(b);return b
 @transactional
 def start(self,account_id,blueprint_id):
  b=self.repo.blueprint(blueprint_id)
  if not b:raise ValueError('blueprint_not_found')
  qs=self.queries.select_questions(b,self.repo.questions_for_course(b.course_id))
  if len(qs)<b.question_count:raise ValueError('insufficient_approved_questions')
  now=self.now();a=ExamAttempt(uuid4().hex,account_id,b.id,tuple(q.id for q in qs),now,now+timedelta(minutes=b.duration_minutes));self.repo.save_attempt(a);return a
 @transactional
 def answer(self,account_id,attempt_id,question_id,values,marked,row_version):
  a=self.repo.attempt(attempt_id)
  if not a or a.account_id!=account_id:raise ValueError('attempt_not_found')
  x=a.with_answer(question_id,values,marked,row_version,self.now());self.repo.save_attempt(x);return x
 @transactional
 def submit(self,account_id,attempt_id,row_version):
  a=self.repo.attempt(attempt_id)
  if not a or a.account_id!=account_id:raise ValueError('attempt_not_found')
  a.ensure_open(row_version)
  x,res=a.grade(self.repo.blueprint(a.blueprint_id),{qid:self.repo.question(qid) for qid in a.question_ids},self.now())
  if hasattr(self.repo,'save_graded_attempt_result'):
   self.repo.save_graded_attempt_result(x,res)
  else:  # non-SQL adapters retain the existing repository protocol
   self.repo.save_attempt(x);self.repo.save_result(res)
  return res
