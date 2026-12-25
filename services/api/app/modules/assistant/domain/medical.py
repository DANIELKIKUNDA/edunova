"""Medicine is taught, never practised: no diagnosis or treatment for a person."""

MEDICAL_DOMAINS = frozenset({"medicine", "medical", "médecine"})


def is_medical_domain(subject_domain: str) -> bool:
    return subject_domain.casefold() in MEDICAL_DOMAINS


def looks_like_personal_medical_advice(question: str) -> bool:
    q = " ".join(question.casefold().split())
    patterns = (
        "mes symptômes", "mon symptôme", "je souffre", "j'ai mal", "jai mal",
        "quel médicament dois-je", "quel medicament dois-je", "que dois-je prendre",
        "diagnostique-moi", "quel traitement pour moi", "est-ce que j'ai", "est ce que j'ai",
    )
    return any(p in q for p in patterns)
