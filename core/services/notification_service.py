from core.models import Notification
from .email_service import (
    email_ticket_created,
    email_assignment,
    email_status_change,
    email_reopen,
    email_project_status_change
)


# -------------------- COMMON --------------------
def create_notification(
    user,
    message,
    notification_type,
    ticket=None,
    project=None,
    comment=None,
    attachment=None,
    created_by=None
):
    if user is None:
        return

    Notification.objects.create(
        user=user,
        message=message,
        notification_type=notification_type,
        ticket=ticket,
        project=project,
        comment=comment,
        attachment=attachment,
        created_by=created_by
    )



#notify_project_member_added()
def notify_project_member_added(project, user, role, added_by):
    create_notification(
        user=user,
        message=f"You have been added to project '{project.name}' as {role}",
        notification_type='PROJECT_MEMBER_ADDED',
        project=project,
        created_by=added_by
    )

    pm = project.get_pm()
    if pm and pm != user:
        create_notification(
            user=pm,
            message=f"{user.get_full_name()} added to project '{project.name}' as {role}",
            notification_type='PROJECT_MEMBER_ADDED',
            project=project,
            created_by=added_by
        )





#
# -------------------- TICKET CREATED --------------------
def notify_ticket_created(ticket):
    project = ticket.project
    creator = ticket.created_by

    pm = project.get_pm()

    if pm and pm != creator:
        create_notification(
            user=pm,
            message=f"New Ticket Created: {ticket.title}",
            notification_type='TICKET_CREATED',
            ticket=ticket,
            project=project,
            created_by=creator
        )




# -------------------- STATUS CHANGE --------------------
def notify_status_change(ticket, old_status):

    project = ticket.project

    recipients = set()

    if ticket.assigned_to:
        recipients.add(ticket.assigned_to)

    pm = project.get_pm()
    if pm:
        recipients.add(pm)

    client = project.get_client()
    if client:
        recipients.add(client)

    for user in recipients:
        create_notification(
            user=user,
            message=f"Ticket {ticket.ticket_id} status changed from {old_status} to {ticket.status}",
            notification_type='STATUS_CHANGED',
            ticket=ticket,
            project=project,
            created_by=ticket.created_by
        )

    #  EMAIL
    email_status_change(ticket, old_status)


#
# -------------------- ASSIGNMENT --------------------
def notify_assignment(ticket, assigned_by=None, role=None):

    if not ticket.assigned_to:
        return

    user = ticket.assigned_to

    role_text = role if role else "User"

    create_notification(
        user=user,
        message=f"You have been assigned as {role_text} to Ticket : {ticket.title} - {ticket.ticket_id}",
        notification_type='TICKET_ASSIGNED',
        ticket=ticket,
        project=ticket.project,
        created_by=assigned_by
    )


#
# -------------------- REOPEN --------------------
def notify_reopen(ticket):

    recipients = set()

    # Notify only PM (same as ticket creation logic)
    pm = ticket.project.get_pm()

    if pm and pm != ticket.created_by:
        recipients.add(pm)

    for user in recipients:
        create_notification(
            user=user,
            message=f"Ticket {ticket.ticket_id} has been REOPENED and needs reassignment",
            notification_type='REOPENED',
            ticket=ticket,
            project=ticket.project,
            created_by=ticket.created_by
        )


#
# -------------------- COMMENT --------------------
def notify_comment(ticket, comment, sender):
    receiver = ticket.assigned_to if sender == ticket.created_by else ticket.created_by

    if receiver:
        create_notification(
            user=receiver,
            message=f"New comment on Ticket {ticket.ticket_id}",
            notification_type='COMMENT_ADDED',
            ticket=ticket,
            project=ticket.project,
            comment=comment,
            created_by=sender
        )


#
# -------------------- ATTACHMENT --------------------
def notify_attachment(ticket, attachment, sender):
    receiver = ticket.assigned_to if sender == ticket.created_by else ticket.created_by

    if receiver:
        create_notification(
            user=receiver,
            message=f"New attachment added to Ticket {ticket.ticket_id}",
            notification_type='ATTACHMENT_ADDED',
            ticket=ticket,
            project=ticket.project,
            attachment=attachment,
            created_by=sender
        )


#
# -------------------- PROJECT STATUS --------------------
def notify_project_status_change(project, old_status):

    recipients = set()

    # CLIENT
    client = project.get_client()
    if client:
        recipients.add(client)

    # TEAM
    recipients.update(project.get_developers())
    recipients.update(project.get_testers())

    for user in recipients:
        create_notification(
            user=user,
            message=f"Project status changed from {old_status} to {project.status}",
            notification_type='PROJECT_STATUS_CHANGED',
            project=project,
            created_by=project.created_by
        )