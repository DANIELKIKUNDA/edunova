"""Read side of assessment: never writes."""
from __future__ import annotations
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
import re
import unicodedata
import xml.etree.ElementTree as ET
from uuid import uuid4
from app.modules.assessment.domain.model import *
from app.modules.assessment.domain.quality import assess_question_quality, clamp_difficulty, infer_bloom_level


class AssessmentQueries:
 def __init__(self,repo,now,audit=None):self.repo=repo;self.now=now;self.audit=audit
 def evaluate_question_quality(self,kind,prompt,choices,correct,explanation,pages,bloom_level,learning_objective,cognitive_steps=(),distractor_rationales=(),clinical_vignette=False):
  return assess_question_quality(kind,prompt,choices,correct,explanation,pages,bloom_level,learning_objective,cognitive_steps,distractor_rationales,clinical_vignette)
 def fingerprint(self,text):
  x=unicodedata.normalize('NFKD',text.casefold());x=''.join(c for c in x if not unicodedata.combining(c));x=re.sub(r'[^a-z0-9]+',' ',x);return sha256(' '.join(x.split()).encode()).hexdigest()
 def infer_bloom(self,prompt):
  return infer_bloom_level(prompt)
 def variant_specification(self,question_id,target_bloom=None,target_difficulty=None):
  q=self.repo.question(question_id)
  if not q:raise ValueError('question_not_found')
  bloom=BloomLevel(target_bloom) if target_bloom else q.bloom_level
  difficulty=clamp_difficulty(int(target_difficulty or q.difficulty))
  return VariantSpecification(q.id,bloom.value,difficulty,q.learning_objective,('scenario','surface_values','option_order'),('learning_objective','source_grounding','cognitive_demand','correct_principle'),('verbatim_copy','answer_leakage','unsupported_fact','difficulty_reduction'))
 def export_gift(self,question_ids):
  out=[]
  for qid in question_ids:
   q=self.repo.question(qid)
   if not q:continue
   if q.kind==QuestionType.TRUE_FALSE:body='TRUE' if q.correct and q.correct[0].casefold() in ('vrai','true') else 'FALSE'
   elif q.kind in {QuestionType.SINGLE,QuestionType.MULTIPLE}:body=' '.join(('=' if c in q.correct else '~')+c for c in q.choices)
   else:continue
   out.append(f'::{q.id}::{q.prompt} {{{body}}}')
  return '\n\n'.join(out)
 def export_moodle_xml(self,question_ids):
  root=ET.Element('quiz')
  for qid in question_ids:
   q=self.repo.question(qid)
   if not q:continue
   typ='truefalse' if q.kind==QuestionType.TRUE_FALSE else 'multichoice' if q.kind in {QuestionType.SINGLE,QuestionType.MULTIPLE} else 'shortanswer' if q.kind==QuestionType.SHORT else 'essay'
   n=ET.SubElement(root,'question',type=typ);name=ET.SubElement(n,'name');ET.SubElement(name,'text').text=q.id;qt=ET.SubElement(n,'questiontext',format='html');ET.SubElement(qt,'text').text=q.prompt
   for c in q.choices:
    a=ET.SubElement(n,'answer',fraction='100' if c in q.correct else '0');ET.SubElement(a,'text').text=c
  return ET.tostring(root,encoding='unicode')
 def select_questions(self,b,questions):
  return b.select_questions(questions)
 def resume(self,account_id,attempt_id):
  a=self.repo.attempt(attempt_id)
  if not a or a.account_id!=account_id:raise ValueError('attempt_not_found')
  return a
