"""The deterministic study material drawn from a source: what is produced, how much and how sure."""
import re

MIN_SENTENCE_CHARS=25
FALLBACK_SENTENCE_CHARS=1000
HEADING_CHARS=120
OUTLINE_SECTIONS=40
EXPRESS_SENTENCES=5
EXPRESS_CHARS=1800
# The express summary cites the first page and at most this many following ones.
EXPRESS_PAGE_SPAN=2
DETAILED_SENTENCES=20
EVIDENCE_QUOTE_CHARS=1200
RANKED_CONCEPTS=12
CONCEPT_ASSETS=8
CONCEPT_CONTEXT_CHARS=600
CONCEPT_QUOTE_CHARS=800
FLASHCARDS=12
QUIZ_QUESTIONS=8
ANSWER_CHARS=700
# Retrieval segments overlap: each starts a stride after the previous one.
CHUNK_STRIDE_CHARS=1200
CHUNK_CHARS=1400
MIN_CHUNK_CHARS=80

OUTLINE_CONFIDENCE=.90
EXPRESS_CONFIDENCE=.86
DETAILED_CONFIDENCE=.84
CONCEPT_CONFIDENCE=.78
FLASHCARD_CONFIDENCE=.82
QUIZ_CONFIDENCE=.80
CHUNK_CONFIDENCE=.95


def generate_baseline_assets(pages,requested):
    """Yields (kind, title, payload, first page, last page, quote, confidence) from the source only."""
    alltext=' '.join(p['text'] for p in pages); first=pages[0]; last=pages[-1]; sentences=[s.strip() for s in re.split(r'(?<=[.!?])\s+',alltext) if len(s.strip())>MIN_SENTENCE_CHARS]; sentences=sentences or [alltext[:FALLBACK_SENTENCE_CHARS]]
    if 'outline' in requested:
        heads=[]
        for p in pages:
            line=p['text'].split('. ')[0][:HEADING_CHARS]; heads.append({'title':line or f"Page {p['number']}",'page':p['number']})
        yield 'outline','Plan structuré',{'sections':heads[:OUTLINE_SECTIONS]},first['number'],last['number'],first['text'],OUTLINE_CONFIDENCE
    if 'summary_express' in requested: yield 'summary_express','Résumé express',{'text':' '.join(sentences[:EXPRESS_SENTENCES])[:EXPRESS_CHARS]},first['number'],min(last['number'],first['number']+EXPRESS_PAGE_SPAN),first['text'],EXPRESS_CONFIDENCE
    if 'summary_detailed' in requested: yield 'summary_detailed','Résumé détaillé',{'paragraphs':sentences[:DETAILED_SENTENCES]},first['number'],last['number'],alltext[:EVIDENCE_QUOTE_CHARS],DETAILED_CONFIDENCE
    concepts=[]
    words=re.findall(r"\b[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'-]{5,}\b",alltext); freq={w.lower():words.count(w) for w in set(words)}
    for w,_ in sorted(freq.items(),key=lambda x:(-x[1],x[0]))[:RANKED_CONCEPTS]: concepts.append(w)
    if 'concept' in requested:
        for c in concepts[:CONCEPT_ASSETS]: yield 'concept',c.title(),{'concept':c,'definition_context':next((s for s in sentences if c in s.lower()),sentences[0])[:CONCEPT_CONTEXT_CHARS]},first['number'],last['number'],next((s for s in sentences if c in s.lower()),first['text'])[:CONCEPT_QUOTE_CHARS],CONCEPT_CONFIDENCE
    if 'flashcard' in requested:
        for i,s in enumerate(sentences[:FLASHCARDS]): yield 'flashcard',f'Carte {i+1}',{'front':f'Expliquez le point clé {i+1}.','back':s[:ANSWER_CHARS]},first['number'],last['number'],s,FLASHCARD_CONFIDENCE
    if 'quiz' in requested:
        for i,s in enumerate(sentences[:QUIZ_QUESTIONS]): yield 'quiz',f'Question {i+1}',{'question':f'Quel énoncé résume correctement le point {i+1} ?','answer':s[:ANSWER_CHARS],'explanation':s[:ANSWER_CHARS],'type':'open'},first['number'],last['number'],s,QUIZ_CONFIDENCE
    if 'rag_chunk' in requested:
        for p in pages:
            for j in range(0,len(p['text']),CHUNK_STRIDE_CHARS):
                chunk=p['text'][j:j+CHUNK_CHARS].strip()
                if len(chunk)>MIN_CHUNK_CHARS: yield 'rag_chunk',f"Page {p['number']} · segment {j//CHUNK_STRIDE_CHARS+1}",{'text':chunk,'page':p['number']},p['number'],p['number'],chunk,CHUNK_CONFIDENCE
