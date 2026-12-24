"""Read side of campus_services: never writes."""
from __future__ import annotations
from datetime import UTC
from app.modules.campus_services.application.time_values import utc
from app.modules.campus_services.domain.policies import (booking_cancellation_is_recent, cancelled_event_is_recent,
    event_is_soon, loan_alert_kind, prioritised_alerts)


class CampusAlertsQueries:
    def __init__(self, repo, campus_services, now):
        self.repo, self.services, self.now = repo, campus_services, now
    def for_account(self, account, institution):
        self.services.member(account, institution)
        now = utc(self.now())
        loans, bookings, events = self.repo.evidence(institution, account)
        alerts = []

        def emit(kind, reference, level, title, message, when):
            alerts.append({
                'id': f'{kind}:{reference}', 'kind': kind, 'reference_id': reference,
                'level': level, 'title': title, 'message': message,
                'occurs_at': utc(when).isoformat(),
            })

        for identifier, due in loans:
            deadline = utc(due)
            kind = loan_alert_kind(deadline, now)
            if kind == 'library_overdue':
                emit('library_overdue', identifier, 'urgent', 'Livre en retard',
                     'Veuillez contacter la bibliothèque pour restituer votre exemplaire.', deadline)
            elif kind == 'library_due':
                emit('library_due', identifier, 'warning', 'Retour de livre prochain',
                     'Votre emprunt arrive bientôt à échéance.', deadline)

        for identifier, ends, changed in bookings:
            if booking_cancellation_is_recent(utc(ends), utc(changed), now):
                emit('booking_maintenance', identifier, 'warning', 'Réservation annulée',
                     'Cette réservation a été annulée en raison d’une maintenance.', changed)

        for identifier, starts, ends, state in events:
            start = utc(starts)
            if state == 'cancelled':
                if cancelled_event_is_recent(utc(ends), now):
                    emit('event_cancelled', identifier, 'warning', 'Événement annulé',
                         'Un événement auquel vous êtes inscrit a été annulé.', start)
            elif event_is_soon(start, now):
                emit('event_soon', identifier, 'info', 'Événement prochain',
                     'Un événement auquel vous êtes inscrit commence bientôt.', start)

        return prioritised_alerts(alerts)
