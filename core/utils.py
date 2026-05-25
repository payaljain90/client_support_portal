from django.core.mail import send_mail
from django.conf import settings
import logging

def notify_client_status_change(ticket, old_status, new_status):
    """
    Send email to client when ticket status is changed by developer.
    """
    client_email = ticket.client.email
    if not client_email:
        logging.warning(f"Ticket {ticket.ticket_id} has no client email.")
        return

    subject = f"[Ticket Update] {ticket.ticket_id} - {ticket.title}"
    client_name = ticket.client.get_full_name() or ticket.client.username
    message = (
        f"Hello {client_name},\n\n"
        f"Ticket ID: {ticket.ticket_id}\n"
        f"Title: {ticket.title}\n"
        f"Status changed from {old_status} → {new_status}\n\n"
        f"Regards,\nSupport Team"
    )

    try:
        send_mail(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [client_email],
            fail_silently=False
        )
    except Exception as e:
        logging.error(f"Failed to send status change email for {ticket.ticket_id}: {e}")


def notify_developer_assignment(ticket):
    """
    Send email to developer when ticket is assigned.
    """
    developer_email = ticket.assigned_to.email
    if not developer_email:
        return

    subject = f"[New Ticket Assigned] {ticket.ticket_id} - {ticket.title}"
    developer_name = ticket.assigned_to.get_full_name() or ticket.assigned_to.username
    message = (
        f"Hello {developer_name},\n\n"
        f"You have been assigned a new ticket.\n"
        f"Ticket ID: {ticket.ticket_id}\n"
        f"Title: {ticket.title}\n"
        f"Priority: {ticket.priority}\n"
        f"Due Date: {ticket.due_date.strftime('%d %b %Y')}\n\n"
        f"Please check the dashboard to take action.\n\n"
        f"Regards,\nSupport Team"
    )

    send_mail(
        subject,
        message,
        settings.DEFAULT_FROM_EMAIL,
        [developer_email],
        fail_silently=False
    )