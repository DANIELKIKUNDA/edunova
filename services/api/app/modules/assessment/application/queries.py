"""Read side of assessment: never writes."""
from __future__ import annotations
from dataclasses import replace
from datetime import timedelta
from hashlib import sha256
from math import floor
import re
import unicodedata
import xml.etree.ElementTree as ET
from uuid import uuid4
from app.modules.assessment.domain.model import *


class AssessmentQueries:
 def __init__(self,repo,now,audit=None):self.repo=repo;self.now=now;self.audit=audit
 def evaluate_question_quality(self,kind,prompt,choices,correct,explanation,pages,bloom_level,learning_objective,cognitive_steps=(),distractor_rationales=(),clinical_vignette=False):
  kind=QuestionType(kind); bloom=BloomLevel(bloom_level); blocking=[]; warnings=[]; strengths=[]; score=100
  text=prompt.strip()
  if len(text)<20:blocking.append('stem_too_short');score-=25
  if not learning_objective.strip():blocking.append('learning_objective_missing');score-=20
  if not pages:blocking.append('source_pages_missing');score-=15
  if len(explanation.strip())<20:warnings.append('explanation_too_shallow');score-=10
  higher=bloom in {BloomLevel.APPLY,BloomLevel.ANALYZE,BloomLevel.EVALUATE,BloomLevel.CREATE}
  if higher and len(cognitive_steps)<2:warnings.append('higher_order_reasoning_steps_missing');score-=15
  if bloom==BloomLevel.CREATE and kind not in {QuestionType.SHORT,QuestionType.EXERCISE}:blocking.append('create_level_requires_constructed_response');score-=30
  if higher and len(text)<80:warnings.append('higher_order_stem_lacks_context');score-=10
  if clinical_vignette and len(text)<120:warnings.append('clinical_vignette_too_thin');score-=10
  if kind in {QuestionType.SINGLE,QuestionType.MULTIPLE}:
   if len(choices)<3:warnings.append('too_few_options');score-=10
   if len(set(x.strip().casefold() for x in choices))!=len(choices):blocking.append('duplicate_options');score-=20
   if higher and not distractor_rationales:warnings.append('higher_order_distractor_rationales_missing');score-=10
   if distractor_rationales and len(distractor_rationales)!=len(choices):warnings.append('distractor_rationale_coverage');score-=5
   if any(x.strip().casefold() in {'toutes les réponses','aucune réponse','all of the above','none of the above'} for x in choices):warnings.append('meta_option_discouraged');score-=5
  low=text.casefold()
  if any(x in low for x in ('toujours','jamais','évidemment')):warnings.append('absolute_cue_language');score-=5
  if higher:strengths.append('higher_order_cognition')
  if clinical_vignette:strengths.append('authentic_context')
  if len(explanation.strip())>=80:strengths.append('substantive_feedback')
  if pages:strengths.append('source_grounded')
  return QuestionQualityReport(max(0,min(100,score)),bloom.value,higher,tuple(blocking),tuple(warnings),tuple(strengths))
 def fingerprint(self,text):
  x=unicodedata.normalize('NFKD',text.casefold());x=''.join(c for c in x if not unicodedata.combining(c));x=re.sub(r'[^a-z0-9]+',' ',x);return sha256(' '.join(x.split()).encode()).hexdigest()
 def infer_bloom(self,prompt):
  t=prompt.casefold()
  rules=((BloomLevel.CREATE,('concevoir','élaborer','construire','proposer un plan','design','create')),(BloomLevel.EVALUATE,('évaluer','justifier','critiquer','défendre','evaluate','justify')),(BloomLevel.ANALYZE,('analyser','comparer','différencier','interpréter','analyze','compare')),(BloomLevel.APPLY,('appliquer','calculer','résoudre','déterminer','prédire','apply','calculate')),(BloomLevel.UNDERSTAND,('expliquer','résumer','classer','illustrer','explain','summarize')))
  for level,verbs in rules:
   if any(v in t for v in verbs):return level,85
  return BloomLevel.REMEMBER,55
 def variant_specification(self,question_id,target_bloom=None,target_difficulty=None):
  q=self.repo.question(question_id)
  if not q:raise ValueError('question_not_found')
  bloom=BloomLevel(target_bloom) if target_bloom else q.bloom_level
  difficulty=max(1,min(5,int(target_difficulty or q.difficulty)))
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
  eligible=[q for q in questions if (q.approved or not b.approved_only) and q.quality_score>=b.min_quality_score]
  if not b.bloom_distribution:return sorted(eligible,key=lambda q:(q.difficulty,q.id))[:b.question_count]
  selected=[]; used=set(); levels=list(b.bloom_distribution.items())
  quotas={k:floor(b.question_count*v/100) for k,v in levels}
  remaining=b.question_count-sum(quotas.values())
  for k,_ in sorted(levels,key=lambda kv:kv[1],reverse=True):
   if remaining<=0:break
   quotas[k]+=1;remaining-=1
  for level,n in quotas.items():
   pool=sorted((q for q in eligible if q.bloom_level.value==level),key=lambda q:(-q.quality_score,-q.difficulty,q.id))
   if len(pool)<n:raise ValueError(f'insufficient_bloom_questions:{level}:{n}')
   for q in pool[:n]:selected.append(q);used.add(q.id)
  return selected
 def resume(self,account_id,attempt_id):
  a=self.repo.attempt(attempt_id)
  if not a or a.account_id!=account_id:raise ValueError('attempt_not_found')
  return a
