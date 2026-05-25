from django.core.mail import send_mail
from django.conf import settings

from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode
from django.utils.encoding import force_bytes
from django.urls import reverse

def send_email(to_user, subject, message):
    if not to_user or not to_user.email:
        return

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[to_user.email],
        fail_silently=True
    )


def build_ticket_message(ticket, extra_message=""):
    return f"""
Ticket Update

Ticket ID: {ticket.ticket_id}
Title: {ticket.title}
Project: {ticket.project.name}

{extra_message}
"""


def build_project_message(project, extra_message=""):
    return f"""
Project Update

Project Code: {project.project_code}
Project Name: {project.name}

{extra_message}
"""

# -------------------- TICKET EMAILS --------------------

def email_ticket_created(ticket):
    users = []

    pm = ticket.project.get_pm()
    if pm:
        users.append(pm)

    users.append(ticket.created_by)

    for user in users:
        send_email(
            user,
            "New Ticket Created",
            build_ticket_message(ticket, "A new ticket has been created.")
        )


def email_assignment(ticket):
    if ticket.assigned_to:
        send_email(
            ticket.assigned_to,
            "Ticket Assigned",
            build_ticket_message(ticket, "You have been assigned a ticket.")
        )


def email_status_change(ticket, old_status):
    users = [
        ticket.created_by,
        ticket.project.get_client()
    ]

    for user in users:
        if user:
            send_email(
                user,
                "Ticket Status Updated",
                build_ticket_message(
                    ticket,
                    f"Status changed from {old_status} → {ticket.status}"
                )
            )


def email_reopen(ticket):
    send_email(
        ticket.created_by,
        "Ticket Reopened",
        build_ticket_message(ticket, "Your ticket has been reopened.")
    )


# -------------------- PROJECT EMAIL --------------------

def email_project_status_change(project, old_status):
    users = []

    pm = project.get_pm()
    client = project.get_client()

    if pm:
        users.append(pm)

    if client:
        users.append(client)

    for user in users:
        send_email(
            user,
            "Project Status Updated",
            build_project_message(
                project,
                f"Status changed from {old_status} → {project.status}"
            )
        )



def email_account_created(user, request):
    if not user.email:
        return

    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)

    reset_path = reverse('password_reset_confirm', kwargs={
        'uidb64': uid,
        'token': token
    })

    reset_link = f"{request.scheme}://{request.get_host()}{reset_path}"

    subject = "Your Account Has Been Created"

    message = f"""
Hello {user.first_name},

Your account has been created.

Login Email: {user.email}

Please set your password using the link below:

{reset_link}

If you did not expect this, please ignore.

Thanks,
Support Team
"""

    send_email(user, subject, message)