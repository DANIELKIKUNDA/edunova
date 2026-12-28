"""Render persisted, authorized receipt snapshots. No network or client values."""
from io import BytesIO
from decimal import Decimal
from xml.sax.saxutils import escape

from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer


def render_receipt(receipt, student, institution):
    output = BytesIO()
    doc = SimpleDocTemplate(output, title=receipt.reference)
    styles = getSampleStyleSheet()
    rows = [
        ("Établissement", institution.name),
        ("Référence", receipt.reference),
        ("Étudiant", f"{student.given_names} {student.family_name}"),
        ("Matricule", student.matricule),
        ("Montant", f"{Decimal(receipt.amount_minor) / Decimal(100):.2f} {receipt.currency}"),
        ("Mode", receipt.payment_method),
        ("Date d'émission", receipt.issued_at.isoformat()),
        ("État", "ANNULÉ — ne constitue plus une preuve de paiement" if receipt.reversed else "Enregistré"),
    ]
    story = [Paragraph("Reçu universitaire", styles["Title"]), Spacer(1, 16)]
    for label, value in rows:
        story.extend([Paragraph(f"<b>{label} :</b> {escape(str(value))}", styles["Normal"]), Spacer(1, 12)])
    doc.build(story)
    return output.getvalue()
