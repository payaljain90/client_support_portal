from core.models import TicketHistory


def log_history(ticket, action, user, old_value=None, new_value=None):
    TicketHistory.objects.create(
        ticket=ticket,
        action=action,
        old_value=str(old_value) if old_value is not None else None,
        new_value=str(new_value) if new_value is not None else None,
        performed_by=user
    )