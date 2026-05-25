from datetime import date, datetime, timedelta, time as dt_time
from pdb import pm
from pdb import pm
import time
from django.db import models
from django.utils import timezone
from django.utils.timezone import now
from django.utils.dateparse import parse_datetime

from django.http import JsonResponse

from django.core.paginator import Paginator
from django.db.models import Q, Count

from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages

from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login
from django.contrib.auth.views import PasswordChangeView, PasswordResetView
from django.contrib.auth.decorators import login_required
from core.decorators import role_required, session_timeout

from core.models import Notification, Profile, Project, Technology, Ticket, Comment, Attachment, TicketHistory, UserHistory, ProjectMembership, ProjectHistory, ProjectTechnology

from core.services.email_service import build_project_message, email_account_created, send_email
from core.services.project_history_service import log_project_history
from core.services.user_history_service import log_user_history
from core.services.history_service import log_history
from core.services.notification_service import notify_project_member_added, notify_ticket_created, create_notification, notify_assignment, notify_attachment, notify_comment, notify_reopen
from core.services.notification_service import  notify_project_status_change
# Create your views here.


def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')   # email used as username
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            if not user.is_active:
                 messages.error(request, "Account is inactive. Contact admin.")
                 return redirect('login')
            
            login(request, user)

            # reset session timer
            request.session['last_activity'] = int(time.time())

            # ROLE-BASED REDIRECT
            role = user.profile.role

            if role == 'HR':
                return redirect('hr_dashboard')
            elif role == 'CLIENT':
                return redirect('client_dashboard')
            elif role == 'DEVELOPER':
                return redirect('dev_dashboard')
            elif role == 'TESTER':
                return redirect('tester_dashboard')
            elif role == 'PM':
                return redirect('pm_dashboard')
            elif role == 'ADMIN':
                return redirect('admin_dashboard')

        else:
            messages.error(request, "Invalid email or password")
            return redirect('login')

    return render(request, 'common/login.html')


class CustomPasswordResetView(PasswordResetView):
    template_name = 'common/forgot_password.html'
    email_template_name = 'registration/password_reset_email.html'
    success_url = '/forgot-password/'

    def form_valid(self, form):
        email = form.cleaned_data.get('email')

        # CHECK IF EMAIL EXISTS
        if not User.objects.filter(email=email).exists():
            messages.error(self.request, "Email not registered with us.")
            return self.form_invalid(form)

        # IF EXISTS → SEND EMAIL
        messages.success(self.request, "Password reset link sent to your email.")
        return super().form_valid(form)


@login_required
@session_timeout
def about_view(request):
    return render(request, 'common/about.html')

@login_required
@session_timeout
def profile_view(request):
    user = request.user
    profile = user.profile

    if request.method == 'POST':

        old_email = user.email
        old_phone = profile.phone
        old_status = profile.availability_status

        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')

        new_email = request.POST.get('email')

        if new_email and old_email != new_email:
            log_user_history(
                user,
                'EMAIL_CHANGED',
                request.user,
                old_email,
                new_email
            )
            user.email = new_email
            user.username = new_email

        profile.phone = request.POST.get('phone')
        profile.availability_status = request.POST.get('availability_status')

        if old_phone != profile.phone:
            log_user_history(
                user,
                'UPDATED',
                request.user,
                old_phone,
                profile.phone
            )

        if old_status != profile.availability_status:
            log_user_history(
                user,
                'UPDATED',
                request.user,
                old_status,
                profile.availability_status
            )

        if profile.role != 'CLIENT':
            skills_ids = request.POST.getlist('skills')
            profile.skills.set(skills_ids)

        user.save()
        profile.save()

        return redirect('profile')
    
    return render(request, 'common/profile.html', {
        'profile': profile,
        'technologies': Technology.objects.all()
    })


class CustomPasswordChangeView(PasswordChangeView):
    template_name = 'common/change_password.html'
    success_url = '/profile/'

    def form_valid(self, form):
        # Success toast
        messages.success(self.request, "Password updated successfully!")
        return super().form_valid(form)

    def form_invalid(self, form):
        # Push all form errors as toast messages
        for field, errors in form.errors.items():
            for error in errors:
                messages.error(self.request, f"{field}: {error}")
        return super().form_invalid(form)
    


@login_required
@session_timeout
@role_required('HR')
# -------------------- HR DASHBOARD --------------------
def hr_dashboard(request):

    today = now().date()
    last_7_days = today - timedelta(days=7)

    users = User.objects.all()
    profiles = Profile.objects.all()

    # ---- STATS ----
    total_users = users.count()
    active_users = users.filter(is_active=True).count()
    inactive_users = users.filter(is_active=False).count()
    new_users = users.filter(date_joined__date__gte=last_7_days).count()

    # ---- TODAY GLANCE ----
    today_users = users.filter(date_joined__date=today).count()
    today_updated = profiles.filter(updated_at__date=today).count()

    #  deactivation tracking via history 
    today_deactivated = 0

    # ---- ROLE WISE ----
    role_counts = profiles.values('role').annotate(count=Count('role')).order_by('role')

    # ---- RECENT USERS ----
    recent_users = users.order_by('-date_joined')[:5]

    # ---- AVAILABILITY ----
    availability = profiles.values('availability_status').order_by('availability_status')

    context = {
        'total_users': total_users,
        'active_users': active_users,
        'inactive_users': inactive_users,
        'new_users': new_users,

        'today_users': today_users,
        'today_updated': today_updated,
        'today_deactivated': today_deactivated,

        'role_counts': role_counts,
        'availability': availability,
        'recent_users': recent_users,
    }

    return render(request, 'hr/dashboard.html', context)


# -------------------- HR USER LIST --------------------
@login_required
@session_timeout
def all_users(request):

    search = request.GET.get('search')
    role = request.GET.get('role')

    users = Profile.objects.select_related('user').all().order_by('-created_at')

    # SEARCH
    if search:
        users = users.filter(
            Q(user__first_name__icontains=search) |
            Q(user__last_name__icontains=search) |
            Q(user__email__icontains=search)
        )

    # FILTER BY ROLE
    if role:
        users = users.filter(role=role)

    # PAGINATION (5 per page)
    paginator = Paginator(users, 5)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'roles': Profile.ROLE_CHOICES
    }

    return render(request, 'hr/all_users.html', context)



# -------------------- HR ADD USER --------------------
@login_required
@session_timeout
def add_user(request):

    if request.method == 'POST':

        email = request.POST.get('email')

        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already exists")
            return redirect('hr_add_user')
        
        user = User.objects.create(
            username=email,
            email=email,
            first_name=request.POST.get('first_name'),
            last_name=request.POST.get('last_name'),
            is_active=True
        )

        user.set_unusable_password()
        user.save()

        profile = Profile.objects.create(
            user=user,
            role=request.POST.get('role'),
            phone=request.POST.get('phone'),
            availability_status=request.POST.get('availability_status')
        )

        if profile.role == 'CLIENT':
            profile.company_name = request.POST.get('company_name')
        else:
            profile.designation = request.POST.get('designation')
            profile.experience_years = request.POST.get('experience_years')

        profile.save()

        skills_ids = request.POST.getlist('skills')
        profile.skills.set(skills_ids)

        log_user_history(
            user=user,
            action='CREATED',
            performed_by=request.user,
            new_value="User created by HR"
        )

        email_account_created(user, request)

        messages.success(request, "User created and email sent!")
        return redirect('hr_all_users')

    context = {
        'technologies': Technology.objects.all()
    }

    return render(request, 'hr/add_user.html', context)


# -------------------- HR USER DETAIL --------------------
@login_required
@session_timeout
def view_user(request, user_id):

    user_obj = User.objects.get(id=user_id)
    profile = user_obj.profile

    history = user_obj.history.all().order_by('-created_at')

    context = {
        'user_obj': user_obj,
        'profile': profile,
        'history': history
    }

    return render(request, 'hr/view_user.html', context)


# -------------------- HR EDIT USER --------------------
@login_required
@session_timeout
def edit_user(request, user_id):

    user = User.objects.get(id=user_id)
    profile = user.profile

    if request.method == 'POST':

        user.first_name = request.POST.get('first_name')
        user.last_name = request.POST.get('last_name')

        new_email = request.POST.get('email')

        if User.objects.exclude(id=user.id).filter(email=new_email).exists():
            messages.error(request, "Email already exists")
            return redirect('hr_edit_user', user_id=user.id)
        
        old_email = user.email

        if old_email != new_email:
            log_user_history(
                user,
                'EMAIL_CHANGED',
                request.user,
                old_email,
                new_email
            )

        user.email = new_email
        user.username = new_email   

        old_phone = profile.phone
        if old_phone != request.POST.get('phone'):
            log_user_history(
                user,
                'UPDATED',
                request.user,
                old_phone,
                request.POST.get('phone')
            )

        profile.phone = request.POST.get('phone')
        profile.availability_status = request.POST.get('availability_status')

        if profile.role == 'CLIENT':
            profile.company_name = request.POST.get('company_name')
        else:
            skills_ids = request.POST.getlist('skills')
            profile.skills.set(skills_ids)

        user.save()
        profile.save()

        messages.success(request, "User updated successfully!")
        return redirect('hr_all_users')

    return render(request, 'hr/edit_user.html', {
        'user_obj': user,
        'profile': profile,
        'technologies': Technology.objects.all()
    })



# -------------------- HR TOGGLE USER --------------------
@login_required
@session_timeout
def toggle_user(request, user_id):

    user = User.objects.get(id=user_id)

    if user.is_active:
        user.is_active = False
        action = 'DEACTIVATED'
    else:
        user.is_active = True
        action = 'ACTIVATED'

    user.save()

    log_user_history(user, action, request.user)

    messages.success(request, "User status updated!")
    return redirect('hr_all_users')


#-------------------------------------------------------
# -------------------- TECHNOLOGIES --------------------
def technologies(request):
    search = request.GET.get('search')

    tech_list = Technology.objects.all().order_by('created_at')

    if search:
        tech_list = tech_list.filter(name__icontains=search)

    paginator = Paginator(tech_list, 5)  # 5 per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'hr/technologies.html', {
        'page_obj': page_obj,
        'search': search
    })


# -------------------- ADD TECHNOLOGY --------------------
def add_technology(request):
    if request.method == 'POST':
        name = request.POST.get('name')

        if Technology.objects.filter(name__iexact=name).exists():
            messages.error(request, "Technology already exists")
            return redirect('hr_technologies')

        Technology.objects.create(name=name)

        messages.success(request, "Technology added successfully!")
        return redirect('hr_technologies')

    return redirect('hr_technologies')


# -------------------- EDIT TECHNOLOGY --------------------
def edit_technology(request, id):
    tech = get_object_or_404(Technology, id=id)

    if request.method == 'POST':
        new_name = request.POST.get('name')

        if Technology.objects.exclude(id=id).filter(name__iexact=new_name).exists():
            messages.error(request, "Technology already exists")
            return redirect('hr_technologies')

        tech.name = new_name
        tech.save()

        messages.success(request, "Technology updated!")
        return redirect('hr_technologies')

    return redirect('hr_technologies')


# -------------------- TOGGLE TECHNOLOGY --------------------
def toggle_technology(request, id):
    tech = get_object_or_404(Technology, id=id)

    tech.is_active = not tech.is_active
    tech.save()

    messages.success(request, "Technology status updated!")
    return redirect('hr_technologies')




# --------------------------------------------------------
# -------------------- CREATE TICKET --------------------
@login_required
@session_timeout
def create_ticket(request):

    if request.user.profile.role == 'CLIENT':
        projects = Project.objects.filter(client=request.user)
    else:
        projects = Project.objects.all()

    project_id = request.GET.get('project_id')

    if project_id and not projects.filter(id=project_id).exists():
        project_id = None

    if request.method == 'POST':
        project = get_object_or_404(Project, id=request.POST.get('project'))

        expected_due = parse_datetime(request.POST.get('expected_due_date') or '')

        ticket = Ticket.objects.create(
            title=request.POST.get('title'),
            description=request.POST.get('description'),
            project=project,
            created_by=request.user,
            type=request.POST.get('type'),
            priority=request.POST.get('priority'),
            expected_due_date=expected_due,
        )

        # Assignment
        if request.user.profile.role in ['PM', 'ADMIN']:
            assigned_user_id = request.POST.get('assigned_to')

            member = ProjectMembership.objects.filter(
                project=project,
                user_id=assigned_user_id
            ).first()

            if member:
                ticket.assigned_to = member.user
                ticket.assigned_at = now()
                ticket.save(update_fields=['assigned_to', 'assigned_at'])

                log_history(ticket, 'ASSIGNED', request.user, new_value=member.user.username)

        log_history(ticket, 'CREATED', request.user, new_value="Ticket created")

        notify_ticket_created(ticket)

        if ticket.assigned_to:
            notify_assignment(ticket)

        return redirect('created_tickets')

    return render(request, 'tickets/create_ticket.html', {
        'projects': projects,
        'selected_project_id': project_id
    })


@login_required
def get_project_members(request, project_id):
    members = ProjectMembership.objects.filter(
        project_id=project_id
    ).select_related('user')

    data = []

    for member in members:
        if member.role != 'CLIENT':
            data.append({
                'id': member.user.id,
                'name': member.user.username,
                'role': member.role
            })

    return JsonResponse({'members': data})



# -------------------- MY Created TICKETS --------------------
@login_required
@session_timeout
def created_tickets(request):
    user = request.user

    tickets = Ticket.objects.filter(
        created_by=user
    ).select_related('project', 'assigned_to')

    # ---------------- FILTERS ----------------
    search = request.GET.get('search')
    status = request.GET.get('status')
    priority = request.GET.get('priority')
    project_id = request.GET.get('project') 
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')
    sort = request.GET.get('sort', '-created_at')

    # -------- PROJECT FILTER --------
    if project_id:
        tickets = tickets.filter(project_id=project_id)

    # -------- SEARCH --------
    if search:
        tickets = tickets.filter(
            Q(ticket_id__icontains=search) |
            Q(title__icontains=search) |
            Q(project__name__icontains=search)
        )

    # -------- STATUS --------
    if status:
        tickets = tickets.filter(status=status)

    # -------- PRIORITY --------
    if priority:
        tickets = tickets.filter(priority=priority)

    # -------- DATE FILTER --------
    if from_date:
        tickets = tickets.filter(created_at__date__gte=from_date)

    if to_date:
        tickets = tickets.filter(created_at__date__lte=to_date)

    # ---------------- SORTING ----------------
    allowed_sorts = [
        'created_at', '-created_at',
        'ticket_id', '-ticket_id'
    ]

    if sort not in allowed_sorts:
        sort = '-created_at'

    tickets = tickets.order_by(sort)

    # ---------------- PAGINATION ----------------
    paginator = Paginator(tickets, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    return render(request, 'tickets/created_tickets.html', {
        'page_obj': page_obj,
        'status_choices': Ticket.STATUS_CHOICES,
        'priority_choices': Ticket.PRIORITY_CHOICES,
        'filters': request.GET,
        'current_sort': sort,
        'selected_project_id': project_id,   #
    })


# -------------------- VIEW TICKET --------------------
@login_required
@session_timeout
def view_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # -------- COMMENT ADD --------
    if request.method == 'POST' and 'comment' in request.POST:
        comment_text = request.POST.get('comment')

        comment = Comment.objects.create(
            ticket=ticket,
            user=request.user,
            comment_text=comment_text
        )

        # HISTORY
        TicketHistory.objects.create(
            ticket=ticket,
            action='COMMENT_ADDED',
            new_value=comment_text,
            performed_by=request.user
        )

        # NOTIFICATION
        notify_comment(ticket, comment, request.user)

        return redirect('view_ticket', ticket_id=ticket.ticket_id)

    # -------- ATTACHMENT ADD --------
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES.get('file')

        attachment = Attachment.objects.create(
            ticket=ticket,
            file=file,
            uploaded_by=request.user
        )

        # HISTORY
        TicketHistory.objects.create(
            ticket=ticket,
            action='ATTACHMENT_ADDED',
            new_value=attachment.file.name,
            performed_by=request.user
        )

        # NOTIFICATION
        notify_attachment(ticket, attachment, request.user)

        return redirect('view_ticket', ticket_id=ticket.ticket_id)

    return render(request, 'tickets/view_ticket.html', {
        'ticket': ticket,
        'comments': ticket.comments.all().order_by('created_at'),
        'attachments': ticket.attachments.all().order_by('-created_at'),
        'history': ticket.history.all().order_by('-timestamp')
    })


# -------------------- EDIT TICKET --------------------
@login_required
@session_timeout
def edit_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # Only creator can edit
    if request.user != ticket.created_by:
        return redirect('created_tickets')

    # Only allow edit if OPEN
    if ticket.status != 'OPEN':
        return redirect('view_ticket', ticket_id=ticket.ticket_id)

    if request.method == 'POST':

        old_title = ticket.title
        old_desc = ticket.description
        old_type = ticket.type
        old_priority = ticket.priority
        old_due = ticket.expected_due_date

        # Update fields
        ticket.title = request.POST.get('title')
        ticket.description = request.POST.get('description')
        ticket.type = request.POST.get('type')
        ticket.priority = request.POST.get('priority')
        ticket.expected_due_date = parse_datetime(
            request.POST.get('expected_due_date') or ''
        )

        ticket.save()

        # -------- HISTORY TRACKING --------
        if old_title != ticket.title:
            log_history(ticket, 'UPDATED', request.user, old_title, ticket.title)

        if old_desc != ticket.description:
            log_history(ticket, 'UPDATED', request.user, "Description changed", "Updated")

        if old_type != ticket.type:
            log_history(ticket, 'UPDATED', request.user, old_type, ticket.type)

        if old_priority != ticket.priority:
            log_history(ticket, 'UPDATED', request.user, old_priority, ticket.priority)

        if old_due != ticket.expected_due_date:
            log_history(ticket, 'DUE_DATE_CHANGED', request.user, old_due, ticket.expected_due_date)

        return redirect('view_ticket', ticket_id=ticket.ticket_id)

    return render(request, 'tickets/edit_ticket.html', {
        'ticket': ticket
    })


# -------------------- CANCEL TICKET --------------------
@login_required
@session_timeout
def cancel_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # Only creator can cancel
    if request.user != ticket.created_by:
        return redirect('created_tickets')

    # Only allow cancel if OPEN
    if ticket.status != 'OPEN':
        return redirect('view_ticket', ticket_id=ticket.ticket_id)

    old_status = ticket.status

    # Update status
    ticket.status = 'CANCELLED'
    ticket.save(update_fields=['status'])

    # Log history
    log_history(
        ticket,
        'STATUS_CHANGED',
        request.user,
        old_value=old_status,
        new_value='CANCELLED'
    )

    return redirect('created_tickets')


# -------------------- REOPEN TICKET --------------------
@login_required
@session_timeout
def reopen_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # Only creator can reopen
    if request.user != ticket.created_by:
        return redirect('created_tickets')

    # Only CLOSED tickets can be reopened
    if ticket.status != 'CLOSED':
        return redirect('view_ticket', ticket_id=ticket.ticket_id)

    old_status = ticket.status

    # -------- UPDATE --------
    ticket.status = 'REOPENED'
    ticket.assigned_to = None   #  reset assignment
    ticket.reopened_count += 1
    ticket.save(update_fields=['status', 'assigned_to', 'reopened_count'])

    # -------- HISTORY --------
    log_history(
        ticket,
        'REOPENED',
        request.user,
        old_value=old_status,
        new_value='REOPENED'
    )

    # -------- NOTIFICATION --------
    notify_reopen(ticket)   

    return redirect('view_ticket', ticket_id=ticket.ticket_id)



# --------------------------------------------------------
# -------------------- NOTIFICATIONS --------------------
@login_required
@session_timeout
def notifications_view(request):
    notifications = Notification.objects.filter(
        user=request.user
    ).order_by('-created_at')

    # Mark all as read
    notifications.filter(is_read=False).update(is_read=True)

    return render(request, 'notifications/list.html', {
        'notifications': notifications
    })


@login_required
@session_timeout
def mark_notifications_read(request):
    Notification.objects.filter(
        user=request.user,
        is_read=False
    ).update(is_read=True)

    return redirect('client_notifications')




# -------------------- CLIENT VIEWS --------------------
# -------------------- Dashboard --------------------
@login_required
@session_timeout
@role_required('CLIENT')
def client_dashboard(request):
    user = request.user

    today = timezone.now().date()
    today_start = timezone.make_aware(timezone.datetime.combine(today, timezone.datetime.min.time()))
    today_end = timezone.make_aware(timezone.datetime.combine(today, timezone.datetime.max.time()))

    # ---------------- TICKETS ----------------
    client_projects = Project.objects.filter(client=user)

    tickets = Ticket.objects.filter(project__in=client_projects)

    total_tickets = tickets.count()

    open_tickets = tickets.filter(status='OPEN').count()
    in_progress = tickets.filter(status='IN_PROGRESS').count()
    closed = tickets.filter(status='CLOSED').count()

    # ---------------- TODAY GLANCE ----------------
    today_created = tickets.filter(created_at__range=(today_start, today_end)).count()

    today_closed = tickets.filter(closed_at__range=(today_start, today_end)).count()

    today_due = tickets.filter(due_date__date=today).exclude(status='CLOSED').count()

    # ---------------- RECENT TICKETS ----------------
    recent_tickets = tickets.order_by('-created_at')[:5]

    # ---------------- PROJECTS ----------------
    projects = client_projects.order_by('-created_at')[:5]

    # ---------------- ACTIVITY (MERGED) ----------------
    ticket_activity = TicketHistory.objects.filter(
        ticket__project__client=user
    ).select_related('performed_by', 'ticket')[:5]

    project_activity = ProjectHistory.objects.filter(
        project__client=user
    ).select_related('performed_by', 'project')[:5]

    context = {
        # today glance
        "today_created": today_created,
        "today_closed": today_closed,
        "today_due": today_due,

        # ticket stats
        "total_tickets": total_tickets,
        "open_tickets": open_tickets,
        "in_progress": in_progress,
        "closed": closed,

        # tables
        "recent_tickets": recent_tickets,
        "projects": projects,

        # activity
        "ticket_activity": ticket_activity,
        "project_activity": project_activity,
    }

    return render(request, "client/dashboard.html", context)



# -------------------- MY PROJECTS --------------------
@login_required
@session_timeout
def projects_lists(request):

    projects = Project.objects.filter(client=request.user).order_by('-created_at')

    # ---------------- SEARCH ----------------
    search = request.GET.get('search')
    if search:
        projects = projects.filter(
            Q(name__icontains=search) |
            Q(project_code__icontains=search)
        )

    # ---------------- FILTERS ----------------
    status = request.GET.get('status')
    phase = request.GET.get('phase')
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')

    if status:
        projects = projects.filter(status=status)

    if phase:
        projects = projects.filter(phase=phase)

    if from_date:
        projects = projects.filter(start_date__gte=from_date)

    if to_date:
        projects = projects.filter(start_date__lte=to_date)

    # ---------------- PAGINATION ----------------
    paginator = Paginator(projects, 10)  # 10 per page
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # ---------------- DELAY CALCULATION ----------------
    today = date.today()

    for project in page_obj:
        if project.actual_end_date:
            project.is_delayed = (
                project.predicted_end_date and
                project.actual_end_date > project.predicted_end_date
            )
        else:
            project.is_delayed = (
                project.predicted_end_date and
                today > project.predicted_end_date
            )

    return render(request, 'client/projects_list.html', {
        'projects': page_obj,
    })


# -------------------- PROJECT DETAIL --------------------
@login_required
@session_timeout
def project_detail(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    tickets = Ticket.objects.filter(project=project)

    # ---------------- TICKET STATS ----------------
    total = tickets.count()
    open_count = tickets.filter(status='OPEN').count()
    in_progress = tickets.filter(status='IN_PROGRESS').count()
    testing = tickets.filter(status='TESTING').count()
    closed = tickets.filter(status='CLOSED').count()

    # ---------------- PHASE SCORE ----------------
    phase_map = {
        'NOT_STARTED': 0,
        'PLANNING': 10,
        'DESIGN': 25,
        'DEVELOPMENT': 55,
        'TESTING': 75,
        'DEPLOYMENT': 90,
        'MAINTENANCE': 100,
    }

    phase_progress_percent = phase_map.get(project.phase, 0)

    # ---------------- TICKET PROGRESS ----------------
    total = tickets.count()

    if total > 0:
        ticket_progress_percent = round((closed / total) * 100, 2)
    else:
        ticket_progress_percent = 100  # no tickets = no pending work

    # ---------------- FINAL PROGRESS (WEIGHTED) ----------------
    if total == 0:
        # No tickets → use only phase progress
        progress = phase_progress_percent
    else:
        # Use weighted formula
        progress = round(
            (phase_progress_percent * 0.8) +
            (ticket_progress_percent * 0.2),
            2
        )

    # clamp safety
    progress = max(0, min(progress, 100))

    # ---------------- CONTEXT ----------------
    context = {
        "project": project,
        "pm": project.get_pm(),

        "progress": progress,
        "phase_progress_percent": phase_progress_percent,
        "ticket_progress_percent": ticket_progress_percent,

        "start": project.start_date,
        "expected": project.predicted_end_date,
        "actual": project.actual_end_date,
        "delay_reason": project.reason_for_delay,
        "status_note": project.status_note,

        "total_tickets": total,
        "open_tickets": open_count,
        "in_progress_tickets": in_progress,
        "testing_tickets": testing,
        "closed_tickets": closed,

        "history": ProjectHistory.objects.filter(project=project).order_by('-timestamp'),
    }

    return render(request, "client/project_detail.html", context)





# -------------------- Dev VIEWS --------------------
# -------------------- Dashboard --------------------
@login_required
def dev_dashboard(request):
    user = request.user
    today = timezone.now().date()

    # ================= BASE QUERY =================
    tickets = Ticket.objects.filter(assigned_to=user)

    # ================= 1. TODAY'S GLANCE =================
    assigned_today = tickets.filter(assigned_at__date=today).count()

    completed_today = tickets.filter(
        dev_completed=True,
        updated_at__date=today
    ).count()

    due_today = tickets.filter(
        due_date__date=today,
        status__in=['OPEN', 'IN_PROGRESS', 'REOPENED']
    )

    overdue = tickets.filter(
        due_date__lt=timezone.now()
    ).exclude(status='CLOSED')

    # ================= 2. OVERALL WORK =================
    total_tickets = tickets.count()

    completed = tickets.filter(dev_completed=True).count()

    pending = tickets.filter(
        status='IN_PROGRESS',
        dev_completed=False
    ).count()

    # ================= 3. TABLE DATA =================
    due_today_tickets = due_today.select_related('project')[:5]

    overdue_tickets = overdue.select_related('project')[:5]

    # ================= 4. PROJECT OVERVIEW =================
    projects = Project.objects.filter(
        memberships__user=user,
        memberships__role='DEVELOPER'
    ).distinct()

    active_projects = projects.filter(status='ACTIVE').count()

    completed_projects = projects.filter(status='COMPLETED').count()

    on_hold_projects = projects.filter(status='ON_HOLD').count()

    maintenance_projects = projects.filter(phase='MAINTENANCE').count()

    # ================= 5. RECENT ACTIVITY =================
    recent_activity = TicketHistory.objects.filter(
        ticket__assigned_to=user
    ).select_related('ticket', 'performed_by').order_by('-timestamp')[:10]

    context = {
        # Section 1
        'assigned_today': assigned_today,
        'completed_today': completed_today,
        'due_today': due_today,
        'overdue': overdue,

        # Section 2
        'total_tickets': total_tickets,
        'completed': completed,
        'pending': pending,

        # Section 3
        'due_today_tickets': due_today_tickets,
        'overdue_tickets': overdue_tickets,

        # Section 4
        'active_projects': active_projects,
        'completed_projects': completed_projects,
        'on_hold_projects': on_hold_projects,
        'maintenance_projects': maintenance_projects,

        # Section 5
        'recent_activity': recent_activity,
    }

    return render(request, 'developer/dashboard.html', context)


# -------------------- MY ASSIGNED PROJECTS --------------------
@login_required
def dev_assigned_projects(request):

    # ---------------- BASE QUERY ----------------
    projects = Project.objects.filter(
        memberships__user=request.user,
        memberships__role='DEVELOPER'
    ).select_related('client').distinct().order_by('-created_at')

    # ---------------- FILTERS ----------------
    search = request.GET.get('search', '').strip()
    status = request.GET.get('status', '').strip()
    phase = request.GET.get('phase', '').strip()
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')

    if search:
        projects = projects.filter(
            Q(name__icontains=search) |
            Q(project_code__icontains=search) |
            Q(client__first_name__icontains=search) |
            Q(client__last_name__icontains=search) |
            Q(client__username__icontains=search)
        )

    if status:
        projects = projects.filter(status=status)

    if phase:
        projects = projects.filter(phase=phase)

    if from_date:
        projects = projects.filter(start_date__gte=from_date)

    if to_date:
        projects = projects.filter(predicted_end_date__lte=to_date)

    # ---------------- PAGINATION ----------------
    paginator = Paginator(projects, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # ---------------- CONTEXT ----------------
    context = {
        'page_obj': page_obj,
        'filters': {
            'search': search,
            'status': status,
            'phase': phase,
            'from_date': from_date,
            'to_date': to_date,
        },
        'status_choices': Project.STATUS_CHOICES,
        'phase_choices': Project.PHASE_CHOICES,
    }

    return render(request, 'developer/assigned_projects.html', context)



# -------------------- MY ASSIGNED PROJECT DETAIL --------------------
@login_required
def dev_assigned_project_detail(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    # SECURITY (very important)
    if not ProjectMembership.objects.filter(
        project=project,
        user=request.user,
        role='DEVELOPER'
    ).exists():
        return redirect('dev_assigned_projects')

    # MY TICKETS
    my_tickets = Ticket.objects.filter(
        project=project,
        assigned_to=request.user
    ).order_by('-created_at')

    # STATS
    total_tickets = project.tickets.count()
    my_total = my_tickets.count()
    completed = my_tickets.filter(dev_completed=True).count()
    pending = my_total - completed

    # TEAM
    team_members = project.memberships.select_related('user', 'user__profile')

    # TECHNOLOGIES
    technologies = project.project_technologies.select_related('technology')

    context = {
        'project': project,
        'my_tickets': my_tickets[:1],  # show limited
        'total_tickets': total_tickets,
        'my_total': my_total,
        'completed': completed,
        'pending': pending,
        'team_members': team_members,
        'technologies': technologies,
    }

    return render(request, 'developer/assigned_project_detail.html', context)


# -------------------- DEV assigned TICKETS --------------------
@login_required
def dev_assigned_tickets(request, project_id=None):
    user = request.user

    # BASE QUERY
    tickets = Ticket.objects.filter(
        assigned_to=user
    ).select_related('project')

    project_obj = None

    # ================= PROJECT FILTER =================
    if project_id:
        project_obj = get_object_or_404(Project, id=project_id)
        tickets = tickets.filter(project=project_obj)

    # ALSO support ?project= (important)
    project_param = request.GET.get('project')
    if project_param:
        tickets = tickets.filter(project_id=project_param)

    # ================= FILTERS =================
    search = request.GET.get('search')
    status = request.GET.get('status')
    priority = request.GET.get('priority')
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')
    dev_done = request.GET.get('dev_done')

    if search:
        tickets = tickets.filter(
            Q(ticket_id__icontains=search) |
            Q(title__icontains=search) |
            Q(project__name__icontains=search)
        )

    if status:
        tickets = tickets.filter(status=status)

    if priority:
        tickets = tickets.filter(priority=priority)

    if from_date:
        tickets = tickets.filter(created_at__date__gte=from_date)

    if to_date:
        tickets = tickets.filter(created_at__date__lte=to_date)

    if dev_done == '1':
        tickets = tickets.filter(dev_completed=True)

    # ================= SORT =================
    sort = request.GET.get('sort', '-created_at')
    tickets = tickets.order_by(sort)

    # ================= PAGINATION =================
    paginator = Paginator(tickets, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    projects = Project.objects.filter(
        memberships__user=user,
        memberships__role='DEVELOPER'
    ).distinct()

    context = {
        'page_obj': page_obj,
        'projects': projects,
        'filters': request.GET,
        'priority_choices': Ticket.PRIORITY_CHOICES,
        'current_sort': sort,
        'project': project_obj,
    }

    return render(request, 'developer/assigned_tickets.html', context)


@login_required
def dev_mark_ticket_done(request, ticket_id):
    ticket = get_object_or_404(
        Ticket,
        ticket_id=ticket_id,
        assigned_to=request.user
    )

    if ticket.status == 'IN_PROGRESS' and not ticket.dev_completed:

        ticket.dev_completed = True
        ticket.save()

        dev_name = request.user.first_name or request.user.username

        #  HISTORY (FIXED)
        log_history(
            ticket=ticket,
            action='DEV_COMPLETED',
            user=request.user,
            new_value=f"{dev_name} marked as done"
        )

        project = ticket.project
        pm = project.get_pm()
        creator = ticket.created_by

        #  Notify PM
        if pm:
            create_notification(
                user=pm,
                message=f"{dev_name} completed development for ticket {ticket.ticket_id}",
                notification_type='STATUS_CHANGED',
                ticket=ticket,
                project=project,
                created_by=request.user
            )

        #  Notify Creator (Client or Internal)
        if creator and creator != pm:
            create_notification(
                user=creator,
                message=f"Your ticket {ticket.ticket_id} development has been completed",
                notification_type='STATUS_CHANGED',
                ticket=ticket,
                project=project,
                created_by=request.user
            )

    return redirect('dev_assigned_tickets')


# -------------------- DEV TICKET DETAIL --------------------
@login_required
def dev_assigned_ticket_detail(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # Only assigned developer allowed
    if request.user != ticket.assigned_to:
        return redirect('dev_assigned_tickets')

    # -------- COMMENT --------
    if request.method == 'POST' and 'comment' in request.POST:
        text = request.POST.get('comment')

        comment = Comment.objects.create(
            ticket=ticket,
            user=request.user,
            comment_text=text
        )

        log_history(ticket, 'COMMENT_ADDED', request.user, new_value=text)
        notify_comment(ticket, comment, request.user)

        return redirect('dev_assigned_ticket_detail', ticket_id=ticket.ticket_id)

    # -------- ATTACHMENT --------
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES.get('file')

        attachment = Attachment.objects.create(
            ticket=ticket,
            file=file,
            uploaded_by=request.user
        )

        log_history(ticket, 'ATTACHMENT_ADDED', request.user, new_value=file.name)
        notify_attachment(ticket, attachment, request.user)

        return redirect('dev_assigned_ticket_detail', ticket_id=ticket.ticket_id)

    return render(request, 'developer/assigned_ticket_detail.html', {
        'ticket': ticket,
        'comments': ticket.comments.all().order_by('created_at'),
        'attachments': ticket.attachments.all().order_by('-created_at'),
        'history': ticket.history.all().order_by('-timestamp')
    })

# -------------------- DEV MY TEAM --------------------
@login_required
def dev_my_team(request):
    user = request.user

    memberships = ProjectMembership.objects.filter(user=user).select_related('project')
    project_ids = memberships.values_list('project_id', flat=True)

    projects = Project.objects.filter(id__in=project_ids)

    # Default ongoing project
    ongoing_projects = projects.filter(status='ACTIVE')

    selected_project_id = request.GET.get('project_id')
    search_query = request.GET.get('search', '')
    role_filter = request.GET.get('role', '')

    # Select project
    if selected_project_id:
        selected_project = projects.filter(id=selected_project_id).first()
    else:
        selected_project = ongoing_projects.first() or projects.first()

    team_members = []
    if selected_project:
        team_members = ProjectMembership.objects.filter(
            project=selected_project
        ).select_related('user', 'user__profile')

        # SEARCH FILTER
        if search_query:
            team_members = team_members.filter(
                models.Q(user__first_name__icontains=search_query) |
                models.Q(user__last_name__icontains=search_query) |
                models.Q(user__email__icontains=search_query) |
                models.Q(user__profile__phone__icontains=search_query)
            )

        # ROLE FILTER
        if role_filter:
            team_members = team_members.filter(role=role_filter)

    context = {
        'projects': projects,
        'selected_project': selected_project,
        'team_members': team_members,
        'search_query': search_query,
        'role_filter': role_filter,
    }

    return render(request, 'developer/my_team.html', context)




# -------------------- Tester VIEWS --------------------
# -------------------- Dashboard --------------------
@login_required
def tester_dashboard(request):
    user = request.user
    today = timezone.now().date()

    # ================= BASE QUERY =================
    tickets = Ticket.objects.filter(assigned_to=user)

    # ================= 1. TODAY'S GLANCE =================
    assigned_today = tickets.filter(assigned_at__date=today).count()

    completed_today = tickets.filter(
        tester_completed=True,
        updated_at__date=today
    ).count()

    due_today = tickets.filter(
        due_date__date=today,
        status__in=['TESTING', 'REOPENED']
    )

    overdue = tickets.filter(
        due_date__lt=timezone.now()
    ).exclude(status='CLOSED')

    # ================= 2. OVERALL WORK =================
    total_tickets = tickets.count()

    completed = tickets.filter(tester_completed=True).count()

    pending = tickets.filter(
        status='TESTING',
        tester_completed=False
    ).count()

    # ================= 3. TABLE DATA =================
    due_today_tickets = due_today.select_related('project')[:5]

    overdue_tickets = overdue.select_related('project')[:5]

    # ================= 4. PROJECT OVERVIEW =================
    projects = Project.objects.filter(
        memberships__user=user,
        memberships__role='TESTER'   
    ).distinct()

    active_projects = projects.filter(status='ACTIVE').count()

    completed_projects = projects.filter(status='COMPLETED').count()

    on_hold_projects = projects.filter(status='ON_HOLD').count()

    maintenance_projects = projects.filter(phase='MAINTENANCE').count()

    # ================= 5. RECENT ACTIVITY =================
    recent_activity = TicketHistory.objects.filter(
        ticket__assigned_to=user
    ).select_related('ticket', 'performed_by').order_by('-timestamp')[:10]

    context = {
        # Section 1
        'assigned_today': assigned_today,
        'completed_today': completed_today,
        'due_today': due_today,
        'overdue': overdue,

        # Section 2
        'total_tickets': total_tickets,
        'completed': completed,
        'pending': pending,

        # Section 3
        'due_today_tickets': due_today_tickets,
        'overdue_tickets': overdue_tickets,

        # Section 4
        'active_projects': active_projects,
        'completed_projects': completed_projects,
        'on_hold_projects': on_hold_projects,
        'maintenance_projects': maintenance_projects,

        # Section 5
        'recent_activity': recent_activity,
    }

    return render(request, 'tester/dashboard.html', context)


# -------------------- MY ASSIGNED PROJECTS --------------------
@login_required
def tester_assigned_projects(request):

    # ---------------- BASE QUERY ----------------
    projects = Project.objects.filter(
        memberships__user=request.user,
        memberships__role='TESTER'   # 
    ).select_related('client').distinct().order_by('-created_at')

    # ---------------- FILTERS ----------------
    search = request.GET.get('search', '').strip()
    status = request.GET.get('status', '').strip()
    phase = request.GET.get('phase', '').strip()
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')

    if search:
        projects = projects.filter(
            Q(name__icontains=search) |
            Q(project_code__icontains=search) |
            Q(client__first_name__icontains=search) |
            Q(client__last_name__icontains=search) |
            Q(client__username__icontains=search)
        )

    if status:
        projects = projects.filter(status=status)

    if phase:
        projects = projects.filter(phase=phase)

    if from_date:
        projects = projects.filter(start_date__gte=from_date)

    if to_date:
        projects = projects.filter(predicted_end_date__lte=to_date)

    # ---------------- PAGINATION ----------------
    paginator = Paginator(projects, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # ---------------- EXTRA STATS (RECOMMENDED) ----------------
    total_projects = projects.count()
    active_projects = projects.filter(status='ACTIVE').count()
    testing_phase_projects = projects.filter(phase='TESTING').count()

    # ---------------- CONTEXT ----------------
    context = {
        'page_obj': page_obj,
        'filters': {
            'search': search,
            'status': status,
            'phase': phase,
            'from_date': from_date,
            'to_date': to_date,
        },
        'status_choices': Project.STATUS_CHOICES,
        'phase_choices': Project.PHASE_CHOICES,

        # Optional but useful
        'total_projects': total_projects,
        'active_projects': active_projects,
        'testing_phase_projects': testing_phase_projects,
    }

    return render(request, 'tester/assigned_projects.html', context)



# -------------------- MY ASSIGNED PROJECT DETAIL --------------------
@login_required
def tester_assigned_project_detail(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    # ================= SECURITY =================
    if not ProjectMembership.objects.filter(
        project=project,
        user=request.user,
        role='TESTER' 
    ).exists():
        return redirect('tester_assigned_projects')  

    # ================= MY TESTING TICKETS =================
    my_tickets = Ticket.objects.filter(
        project=project,
        assigned_to=request.user,
        status='TESTING'  
    ).order_by('-created_at')

    # ================= STATS =================
    total_tickets = project.tickets.count()

    my_total = my_tickets.count()

    completed = my_tickets.filter(
        tester_completed=True   
    ).count()

    pending = my_tickets.filter(
        tester_completed=False
    ).count()

    # ================= TEAM =================
    team_members = project.memberships.select_related('user', 'user__profile')

    # ================= TECHNOLOGIES =================
    technologies = project.project_technologies.select_related('technology')

    # ================= EXTRA (RECOMMENDED) =================
    dev_done_waiting = Ticket.objects.filter(
        project=project,
        status='TESTING',
        tester_completed=False,
        dev_completed=True
    ).count()

    # ================= CONTEXT =================
    context = {
        'project': project,
        'my_tickets': my_tickets[:5],   # show more realistic number
        'total_tickets': total_tickets,
        'my_total': my_total,
        'completed': completed,
        'pending': pending,
        'team_members': team_members,
        'technologies': technologies,

        # Optional but powerful
        'dev_done_waiting': dev_done_waiting,
    }

    return render(request, 'tester/assigned_project_detail.html', context)


# -------------------- TESTER assigned TICKETS --------------------
@login_required
def tester_assigned_tickets(request, project_id=None):
    user = request.user

    project_obj = None

    if project_id:
        project_obj = get_object_or_404(Project, id=project_id)

        # SECURITY ONLY HERE
        if not ProjectMembership.objects.filter(
            project=project_obj,
            user=user,
            role='TESTER'
        ).exists():
            return redirect('tester_assigned_projects')

    # BASE QUERY
    tickets = Ticket.objects.filter(
        assigned_to=user,
        status__in=['TESTING', 'CLOSED']
    ).select_related('project')

    # APPLY PROJECT FILTER
    if project_obj:
        tickets = tickets.filter(project=project_obj)

    # FROM DROPDOWN FILTER
    project_param = request.GET.get('project')
    if project_param:
        tickets = tickets.filter(project_id=project_param)

    # FILTERS
    search = request.GET.get('search')
    status = request.GET.get('status')
    priority = request.GET.get('priority')
    tester_done = request.GET.get('tester_done')

    if search:
        tickets = tickets.filter(
            Q(ticket_id__icontains=search) |
            Q(title__icontains=search) |
            Q(project__name__icontains=search)
        )

    if status:
        tickets = tickets.filter(status=status)

    if priority:
        tickets = tickets.filter(priority=priority)

    if tester_done == '1':
        tickets = tickets.filter(tester_completed=True)

    if request.GET.get('ready') == '1':
        tickets = tickets.filter(
            dev_completed=True,
            tester_completed=False,
            status='TESTING'
        )

    tickets = tickets.order_by('-created_at')

    paginator = Paginator(tickets, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    projects = Project.objects.filter(
        memberships__user=user,
        memberships__role='TESTER'
    ).distinct()

    return render(request, 'tester/assigned_tickets.html', {
        'page_obj': page_obj,
        'projects': projects,
        'filters': request.GET,
        'priority_choices': Ticket.PRIORITY_CHOICES,
        'project': project_obj,
    })


# -------------------- TESTER MARK TICKET DONE --------------------
@login_required
def tester_mark_ticket_done(request, ticket_id):
    ticket = get_object_or_404(
        Ticket,
        ticket_id=ticket_id,
        assigned_to=request.user
    )

    # Prevent duplicate action
    if ticket.tester_completed:
        return redirect('tester_assigned_tickets_by_project', project_id=ticket.project.id)

    if ticket.status == 'TESTING':

        old_status = ticket.status

        #  MAIN FIX: Mark tester completed but do NOT change status here
        ticket.tester_completed = True
        ticket.save()

        tester_name = request.user.first_name or request.user.username

        # ================= HISTORY =================
        log_history(
            ticket=ticket,
            action='TESTING_DONE',
            user=request.user,
            new_value=f"{tester_name} completed testing"
        )

        project = ticket.project
        pm = project.get_pm()
        creator = ticket.created_by

        # ================= NOTIFICATIONS =================

        # Notify PM
        if pm:
            create_notification(
                user=pm,
                message=f"{tester_name} completed testing for ticket {ticket.ticket_id}",
                notification_type='STATUS_CHANGED',
                ticket=ticket,
                project=project,
                created_by=request.user
            )

        # Notify Creator
        if creator and creator != pm:
            create_notification(
                user=creator,
                message=f"Your ticket {ticket.ticket_id} has been fully tested",
                notification_type='STATUS_CHANGED',
                ticket=ticket,
                project=project,
                created_by=request.user
            )

    return redirect('tester_assigned_tickets_by_project', project_id=ticket.project.id)


# -------------------- TESTER MARK TICKET FAILED --------------------
@login_required
def tester_mark_ticket_failed(request, ticket_id):
    ticket = get_object_or_404(
        Ticket,
        ticket_id=ticket_id,
        assigned_to=request.user
    )

    if ticket.tester_completed:
        return redirect('tester_assigned_tickets_by_project', project_id=ticket.project.id)

    if request.method == 'POST' and ticket.status == 'TESTING':

        reason = request.POST.get('reason')
        tester_name = request.user.first_name or request.user.username

        #  DO NOT CHANGE STATUS

        ticket.tester_completed = False   # ensure still pending
        ticket.save()

        # ================= HISTORY =================
        log_history(
            ticket=ticket,
            action='TESTING_FAILED',
            user=request.user,
            new_value=f"{tester_name} failed testing: {reason}"
        )

        # ================= NOTIFICATIONS =================
        project = ticket.project
        pm = project.get_pm()
        developer = ticket.last_assigned_to

        # Notify PM
        if pm:
            create_notification(
                user=pm,
                message=f"{tester_name} FAILED testing for ticket {ticket.ticket_id}: {reason}",
                notification_type='STATUS_CHANGED',
                ticket=ticket,
                project=project,
                created_by=request.user
            )

        # Notify Developer
        if developer:
            create_notification(
                user=developer,
                message=f"Testing failed for ticket {ticket.ticket_id}: {reason}",
                notification_type='STATUS_CHANGED',
                ticket=ticket,
                project=project,
                created_by=request.user
            )

    return redirect('tester_assigned_tickets_by_project', project_id=ticket.project.id)


# -------------------- TESTER TICKET DETAIL --------------------
@login_required
def tester_assigned_ticket_detail(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # Only assigned tester allowed
    if request.user != ticket.assigned_to:
        return redirect('tester_assigned_tickets', project_id=ticket.project.id)

    # Tester can see TESTING + CLOSED (important fix)
    if ticket.status not in ['TESTING', 'CLOSED']:
        return redirect('tester_assigned_tickets', project_id=ticket.project.id)

    # ================= COMMENT =================
    if request.method == 'POST' and 'comment' in request.POST:
        text = request.POST.get('comment')

        comment = Comment.objects.create(
            ticket=ticket,
            user=request.user,
            comment_text=text
        )

        log_history(ticket, 'COMMENT_ADDED', request.user, new_value=text)
        notify_comment(ticket, comment, request.user)

        return redirect('tester_assigned_ticket_detail', ticket_id=ticket.ticket_id)

    # ================= ATTACHMENT =================
    if request.method == 'POST' and request.FILES.get('file'):
        file = request.FILES.get('file')

        attachment = Attachment.objects.create(
            ticket=ticket,
            file=file,
            uploaded_by=request.user
        )

        log_history(ticket, 'ATTACHMENT_ADDED', request.user, new_value=file.name)
        notify_attachment(ticket, attachment, request.user)

        return redirect('tester_assigned_ticket_detail', ticket_id=ticket.ticket_id)

    context = {
        'ticket': ticket,
        'comments': ticket.comments.all().order_by('created_at'),
        'attachments': ticket.attachments.all().order_by('-created_at'),
        'history': ticket.history.all().order_by('-timestamp'),

        # only tester logic
        'can_test': ticket.status == 'TESTING' and not ticket.tester_completed,
        'tester_done': ticket.tester_completed,
    }

    return render(request, 'tester/assigned_ticket_detail.html', context)


# -------------------- TESTER MY TEAM --------------------
@login_required
def tester_my_team(request):
    user = request.user

    #  Only projects where user is TESTER
    memberships = ProjectMembership.objects.filter(
        user=user,
        role='TESTER'
    ).select_related('project')

    project_ids = memberships.values_list('project_id', flat=True)

    projects = Project.objects.filter(id__in=project_ids)

    # Default ongoing project
    ongoing_projects = projects.filter(status='ACTIVE')

    selected_project_id = request.GET.get('project_id')
    search_query = request.GET.get('search', '')
    role_filter = request.GET.get('role', '')

    #  Select project safely
    if selected_project_id:
        selected_project = projects.filter(id=selected_project_id).first()
    else:
        selected_project = ongoing_projects.first() or projects.first()

    team_members = []
    if selected_project:
        # Ensure tester belongs to this project (security)
        if not ProjectMembership.objects.filter(
            project=selected_project,
            user=user,
            role='TESTER'
        ).exists():
            return redirect('tester_assigned_projects')

        team_members = ProjectMembership.objects.filter(
            project=selected_project
        ).select_related('user', 'user__profile')

        #  SEARCH FILTER
        if search_query:
            team_members = team_members.filter(
                models.Q(user__first_name__icontains=search_query) |
                models.Q(user__last_name__icontains=search_query) |
                models.Q(user__email__icontains=search_query) |
                models.Q(user__profile__phone__icontains=search_query)
            )

        #  ROLE FILTER
        if role_filter:
            team_members = team_members.filter(role=role_filter)

    context = {
        'projects': projects,
        'selected_project': selected_project,
        'team_members': team_members,

        # useful for UI dropdown
        'role_choices': ProjectMembership.ROLE_CHOICES,

        'search_query': search_query,
        'role_filter': role_filter,
    }

    return render(request, 'tester/my_team.html', context)



#-------------------- PM VIEWS --------------------
#----------------pm-------------------------
@login_required
def pm_dashboard(request):
    user = request.user
    today = date.today()

    # ---------------- PROJECTS ----------------
    projects = Project.objects.filter(
        memberships__user=user,
        memberships__role='PM'
    ).distinct()

    total_projects = projects.count()
    active_projects = projects.filter(status='ACTIVE').count()
    completed_projects = projects.filter(status='COMPLETED').count()
    on_hold_projects = projects.filter(status='ON_HOLD').count()
    maintenance_projects = projects.filter(phase='MAINTENANCE').count()

    # ---------------- TICKETS ----------------
    tickets = Ticket.objects.filter(project__in=projects)

    total_tickets = tickets.count()
    open_tickets = tickets.filter(status='OPEN').count()
    in_progress = tickets.filter(status='IN_PROGRESS').count()
    testing = tickets.filter(status='TESTING').count()
    closed = tickets.filter(status='CLOSED').count()

    # ---------------- TODAY'S GLANCE (FIXED) ----------------
    created_today = tickets.filter(created_at__date=today).count()

    completed_today = tickets.filter(
        status='CLOSED',
        closed_at__date=today
    ).count()

    due_today_count = tickets.filter(
        due_date__date=today
    ).exclude(status='CLOSED').count()

    overdue_count = tickets.filter(
        due_date__lt=timezone.now()
    ).exclude(status='CLOSED').count()

    # ---------------- TEAM LOAD ----------------
    team_load = Ticket.objects.filter(
        project__in=projects,
        assigned_to__isnull=False
    ).values(
        'assigned_to__first_name',
        'assigned_to__last_name'
    ).annotate(
        total=Count('id'),
        pending=Count('id', filter=Q(status__in=['OPEN', 'IN_PROGRESS']))
    ).order_by('-pending')

    # ---------------- PROJECT HEALTH ----------------
    project_health = projects.annotate(
        total_tickets=Count('tickets'),
        completed_tickets=Count('tickets', filter=Q(tickets__status='CLOSED')),
        pending_tickets=Count('tickets', filter=Q(tickets__status__in=['OPEN', 'IN_PROGRESS']))
    )

    # ---------------- RECENT ACTIVITY ----------------
    recent_activity = TicketHistory.objects.filter(
        ticket__project__in=projects
    ).select_related('ticket', 'performed_by').order_by('-timestamp')[:10]

    context = {
        # Projects
        'total_projects': total_projects,
        'active_projects': active_projects,
        'completed_projects': completed_projects,
        'on_hold_projects': on_hold_projects,
        'maintenance_projects': maintenance_projects,

        # Tickets
        'total_tickets': total_tickets,
        'open_tickets': open_tickets,
        'in_progress': in_progress,
        'testing': testing,
        'closed': closed,

        # Today (FIXED)
        'created_today': created_today,
        'completed_today': completed_today,
        'due_today_count': due_today_count,
        'overdue_count': overdue_count,

        # Team
        'team_load': team_load,

        # Health
        'project_health': project_health,

        # Activity
        'recent_activity': recent_activity,
    }

    return render(request, 'pm/dashboard.html', context)



# -------------------- PM PROJECTS LIST WITH FILTERS & PAGINATION --------------------
@login_required
def pm_projects(request):

    projects = Project.objects.select_related('client', 'created_by').all().order_by('-created_at')

    # ===== FILTERS =====
    search = request.GET.get('search')
    client = request.GET.get('client')
    status = request.GET.get('status')
    phase = request.GET.get('phase')
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')

    if search:
        projects = projects.filter(
            Q(name__icontains=search) |
            Q(project_code__icontains=search) |
            Q(client__first_name__icontains=search) |
            Q(client__last_name__icontains=search)
        )

    if client:
        projects = projects.filter(client_id=client)

    if status:
        projects = projects.filter(status=status)

    if phase:
        projects = projects.filter(phase=phase)

    if from_date:
        projects = projects.filter(created_at__date__gte=from_date)

    if to_date:
        projects = projects.filter(created_at__date__lte=to_date)

    # ===== PAGINATION =====
    paginator = Paginator(projects, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    # ===== CLIENT LIST =====
    clients = User.objects.filter(profile__role='CLIENT')

    context = {
        'page_obj': page_obj,
        'clients': clients,
        'status_choices': Project.STATUS_CHOICES,
        'phase_choices': Project.PHASE_CHOICES,
        'filters': request.GET,
    }

    return render(request, 'pm/projects.html', context)


# PM Update Project Status (AJAX or form submission)
@login_required
def update_project_status(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    if request.method == "POST":
        old_status = project.status
        new_status = request.POST.get('status')

        if new_status and new_status != old_status:
            project.status = new_status
            project.save()

            #  HISTORY
            log_project_history(
                project,
                action='STATUS_CHANGED',
                user=request.user,
                old_value=old_status,
                new_value=new_status
            )

            #  IN-APP NOTIFICATION (TEAM + CLIENT)
            notify_project_status_change(project, old_status)

            #  EMAIL (ONLY IMPORTANT EVENTS)
            if new_status in ['ACTIVE', 'COMPLETED']:
                client = project.get_client()

                if client:
                    send_email(
                        client,
                        "Project Status Update",
                        build_project_message(
                            project,
                            f"Project status changed from {old_status} → {new_status}"
                        )
                    )

    return redirect(request.META.get('HTTP_REFERER', 'pm_projects'))


# PM Update Project Phase (AJAX or form submission)
@login_required
def update_project_phase(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    if request.method == "POST":
        old_phase = project.phase
        new_phase = request.POST.get('phase')

        if new_phase and new_phase != old_phase:
            project.phase = new_phase
            project.save()

            #  HISTORY
            log_project_history(
                project,
                action='PHASE_CHANGED',
                user=request.user,
                old_value=old_phase,
                new_value=new_phase
            )

            #  TEAM (DEV + TESTER)
            team_users = set(project.get_developers() + project.get_testers())

            for user in team_users:
                create_notification(
                    user=user,
                    message=f"Project moved to {new_phase} phase",
                    notification_type='PROJECT_STATUS_CHANGED',
                    project=project,
                    created_by=request.user
                )

            #  CLIENT (IN-APP ALWAYS)
            client = project.get_client()
            if client:
                create_notification(
                    user=client,
                    message=f"Project phase updated to {new_phase}",
                    notification_type='PROJECT_STATUS_CHANGED',
                    project=project,
                    created_by=request.user
                )

            #  EMAIL (ONLY MAINTENANCE)
            if new_phase == 'MAINTENANCE' and client:
                send_email(
                    client,
                    "Project Entered Maintenance Phase",
                    build_project_message(
                        project,
                        "Project is now in maintenance phase."
                    )
                )

    return redirect(request.META.get('HTTP_REFERER', 'pm_projects'))


# PM Add Project Members (form to add developers/testers to project)
@login_required
def add_project_members(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    # already assigned users
    assigned_ids = project.memberships.values_list('user_id', flat=True)

    # available users
    developers = User.objects.filter(
        profile__role='DEVELOPER',
        profile__availability_status='AVAILABLE'
    ).exclude(id__in=assigned_ids)

    testers = User.objects.filter(
        profile__role='TESTER',
        profile__availability_status='AVAILABLE'
    ).exclude(id__in=assigned_ids)

    # POST → assign member
    if request.method == "POST":
        user_id = request.POST.get("user_id")
        role = request.POST.get("role")

        if not user_id or not role:
            messages.error(request, "Invalid data")
            return redirect('add_project_members', project.id)

        user = get_object_or_404(User, id=user_id)

        # prevent duplicate assignment
        exists = ProjectMembership.objects.filter(
            project=project,
            user=user
        ).exists()

        if exists:
            messages.warning(request, "User already added to project")
            return redirect('add_project_members', project.id)

        # CREATE MEMBERSHIP
        ProjectMembership.objects.create(
            project=project,
            user=user,
            role=role
        )

        #  HISTORY LOG
        ProjectHistory.objects.create(
            project=project,
            action="MEMBER_ADDED",
            old_value=None,
            new_value=f"{user.get_full_name()} added as {role}",
            performed_by=request.user
        )

        # NOTIFY USER (DEVELOPER / TESTER)
        notify_project_member_added(project, user, role, request.user)
        
        messages.success(request, "Member added successfully")
        return redirect('add_project_members', project.id)

    context = {
        'project': project,
        'developers': developers,
        'testers': testers,
    }

    return render(request, 'pm/add_project_members.html', context)


# Create Project view with client selection and automatic PM/Client membership + history log
@login_required
def pm_create_project(request):

    if request.user.profile.role != 'PM':
        return redirect('login')

    if request.method == 'POST':

        #project_code = request.POST.get('project_code')
        name = request.POST.get('name')
        description = request.POST.get('description')
        client_id = request.POST.get('client')

        start_date = request.POST.get('start_date')
        predicted_end_date = request.POST.get('predicted_end_date')
        budget = request.POST.get('budget')

        client = User.objects.get(id=client_id)

        # CREATE PROJECT
        project = Project.objects.create(
            # project_code=project_code,
            name=name,
            description=description,
            client=client,
            created_by=request.user,
            start_date=start_date or None,
            predicted_end_date=predicted_end_date or None,
            budget=budget or None
        )

        # ================= MEMBERSHIPS =================

        # Add PM
        ProjectMembership.objects.create(
            project=project,
            user=request.user,
            role='PM'
        )

        # Add Client
        ProjectMembership.objects.create(
            project=project,
            user=client,
            role='CLIENT'
        )

        # ================= HISTORY =================
        ProjectHistory.objects.create(
            project=project,
            action='CREATED',
            new_value=f"Project created by {request.user.username}",
            performed_by=request.user
        )

        return redirect('pm_projects')

    # GET REQUEST
    clients = User.objects.filter(profile__role='CLIENT')

    return render(request, 'pm/create_project.html', {
        'clients': clients
    })


# PM Project Detail with stats, team, tech stack, and history
@login_required
def pm_project_detail(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    # -------------------- TEAM --------------------
    team_members = project.memberships.select_related('user', 'user__profile')

    # -------------------- ALL TICKETS --------------------
    tickets = Ticket.objects.filter(project=project)

    total_tickets = tickets.count()
    open_tickets = tickets.exclude(status='CLOSED').exclude(status='CANCELLED').count()
    completed = tickets.filter(status='CLOSED').count()
    pending = tickets.filter(status='IN_PROGRESS').count()

    # -------------------- CLIENT TICKETS --------------------
    client_tickets = tickets.filter(created_by=project.client)

    client_total = client_tickets.count()
    client_open = client_tickets.exclude(status='CLOSED').exclude(status='CANCELLED').count()
    client_completed = client_tickets.filter(status='CLOSED').count()
    client_pending = client_tickets.filter(status='IN_PROGRESS').count()

    # -------------------- PM TICKETS --------------------
    pm = project.get_pm()

    pm_tickets = tickets.filter(assigned_to=pm) if pm else Ticket.objects.none()

    pm_total = pm_tickets.count()
    pm_open = pm_tickets.exclude(status='CLOSED').exclude(status='CANCELLED').count()
    pm_completed = pm_tickets.filter(status='CLOSED').count()
    pm_pending = pm_tickets.filter(status='IN_PROGRESS').count()

    # -------------------- TECHNOLOGIES --------------------
    technologies = project.project_technologies.select_related('technology')

    # -------------------- HISTORY --------------------
    project_history = project.history.select_related('performed_by').order_by('-timestamp')[:20]

    context = {
        'project': project,

        # project budget
        'budget': project.budget,

        # overall stats
        'total_tickets': total_tickets,
        'open_tickets': open_tickets,
        'completed': completed,
        'pending': pending,

        # client stats
        'client_total': client_total,
        'client_open': client_open,
        'client_completed': client_completed,
        'client_pending': client_pending,

        # PM stats
        'pm_total': pm_total,
        'pm_open': pm_open,
        'pm_completed': pm_completed,
        'pm_pending': pm_pending,

        # team
        'team_members': team_members,

        # tech stack
        'technologies': technologies,

        # history
        'project_history': project_history,
    }

    return render(request, 'pm/project_detail.html', context)


# PM Project Team view with search and role filter
@login_required
def pm_project_team(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    # -------------------- TEAM --------------------
    team_members = project.memberships.select_related('user', 'user__profile')

    # -------------------- SEARCH --------------------
    search_query = request.GET.get('search', '')

    if search_query:
        team_members = team_members.filter(
            user__first_name__icontains=search_query
        ) | team_members.filter(
            user__last_name__icontains=search_query
        ) | team_members.filter(
            user__email__icontains=search_query
        )

    # -------------------- ROLE FILTER --------------------
    role_filter = request.GET.get('role', '')

    if role_filter:
        team_members = team_members.filter(role=role_filter)

    context = {
        'project': project,
        'team_members': team_members,
        'search_query': search_query,
        'role_filter': role_filter,
    }

    return render(request, 'pm/project_team.html', context)


# PM Create Ticket view with automatic history log and notification to PM
@login_required
def pm_create_ticket(request, project_id):
    project = get_object_or_404(Project, id=project_id)

    if request.method == "POST":

        title = request.POST.get("title")
        description = request.POST.get("description")
        ticket_type = request.POST.get("type")
        priority = request.POST.get("priority")
        expected_due_date = request.POST.get("expected_due_date")

        # create ticket (NO ASSIGNMENT HERE)
        ticket = Ticket.objects.create(
            title=title,
            description=description,
            project=project,
            created_by=request.user,
            type=ticket_type,
            priority=priority,
            status='OPEN',
            expected_due_date=expected_due_date if expected_due_date else None
        )

        # ---------------- HISTORY ----------------
        log_history(
            ticket=ticket,
            action='CREATED',
            user=request.user
        )

        # ---------------- NOTIFICATION ----------------
        notify_ticket_created(ticket)

        messages.success(request, "Ticket created successfully")
        return redirect('pm_project_tickets', project.id)

    return render(request, 'pm/create_ticket.html', {
        'project': project
    })



@login_required
def pm_all_tickets(request, project_id=None):

    user = request.user

    # BASE QUERY (PM sees all tickets of project OR all projects if needed)
    tickets = Ticket.objects.select_related(
        'project', 'assigned_to', 'created_by'
    )

    project_obj = None

    # ---------------- PROJECT FILTER ----------------
    if project_id:
        project_obj = get_object_or_404(Project, id=project_id)
        tickets = tickets.filter(project=project_obj)

    project_param = request.GET.get('project')
    if project_param:
        tickets = tickets.filter(project_id=project_param)

    # ---------------- FILTERS ----------------
    search = request.GET.get('search')
    status = request.GET.get('status')
    priority = request.GET.get('priority')
    role_filter = request.GET.get('role')   # PM/DEV/TESTER/CLIENT
    assigned_role = request.GET.get('assigned_role') 
    from_date = request.GET.get('from_date')
    to_date = request.GET.get('to_date')
    assigned_to = request.GET.get('assigned_to')

    if search:
        tickets = tickets.filter(
            Q(ticket_id__icontains=search) |
            Q(title__icontains=search) |
            Q(project__name__icontains=search)
        )

    if status:
        tickets = tickets.filter(status=status)

    if priority:
        tickets = tickets.filter(priority=priority)

    if from_date:
        tickets = tickets.filter(created_at__date__gte=from_date)

    if to_date:
        tickets = tickets.filter(created_at__date__lte=to_date)

    if assigned_to:
        tickets = tickets.filter(assigned_to_id=assigned_to)

    # role filter (based on ticket creator role)
    if role_filter:
        tickets = tickets.filter(created_by__profile__role=role_filter)

    # who is working on ticket (assigned role)
    if assigned_role:
        tickets = tickets.filter(assigned_to__profile__role=assigned_role)

    # ---------------- SORT ----------------
    sort = request.GET.get('sort', '-created_at')
    tickets = tickets.order_by(sort)

    # ---------------- PAGINATION ----------------
    paginator = Paginator(tickets, 10)
    page_obj = paginator.get_page(request.GET.get('page'))

    # ---------------- DROPDOWNS ----------------
    projects = Project.objects.all()

    users = Profile.objects.select_related('user').all()

    context = {
        'page_obj': page_obj,
        'projects': projects,
        'users': users,
        'filters': request.GET,
        'status_choices': Ticket.STATUS_CHOICES,
        'priority_choices': Ticket.PRIORITY_CHOICES,
        'current_sort': sort,
        'project': project_obj,
    }

    return render(request, 'pm/tickets.html', context)


#---------------- PM TICKET DETAIL ----------------
@login_required
def pm_ticket_detail(request, ticket_id):

    ticket = get_object_or_404(
        Ticket.objects.select_related(
            'project',
            'assigned_to',
            'created_by',
            'last_assigned_to'
        ),
        ticket_id=ticket_id
    )

    comments = ticket.comments.select_related('user').order_by('-created_at')
    attachments = ticket.attachments.all().order_by('-created_at')
    history = ticket.history.select_related('performed_by').order_by('-timestamp')

    # ---------------- ADD COMMENT ----------------
    if request.method == "POST" and 'comment' in request.POST:
        comment_text = request.POST.get('comment')

        if comment_text:
            Comment.objects.create(
                ticket=ticket,
                user=request.user,
                comment_text=comment_text
            )

            # (optional) history log
            log_history(
                ticket=ticket,
                action='COMMENT_ADDED',
                user=request.user,
                new_value=comment_text
            )

        return redirect('pm_ticket_detail', ticket_id=ticket.ticket_id)

    # ---------------- FILE UPLOAD ----------------
    if request.method == "POST" and request.FILES.get('file'):
        file = request.FILES.get('file')

        Attachment.objects.create(
            ticket=ticket,
            file=file,
            uploaded_by=request.user
        )

        log_history(
            ticket=ticket,
            action='ATTACHMENT_ADDED',
            user=request.user,
            new_value=file.name
        )

        return redirect('pm_ticket_detail', ticket_id=ticket.ticket_id)

    context = {
        'ticket': ticket,
        'comments': comments,
        'attachments': attachments,
        'history': history,
    }

    return render(request, 'pm/ticket_detail.html', context)



# ---------------- ASSIGN TICKET ----------------
@login_required
def pm_assign_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    project = ticket.project

    developers = project.get_developers()
    testers = project.get_testers()

    if request.method == "POST":

        user_id = request.POST.get("user_id")
        role = request.POST.get("role")

        user = User.objects.get(id=user_id)

        # store old before change (for history only)
        old_assigned = ticket.assigned_to

        # ONLY update assigned_to
        ticket.assigned_to = user

        # ROLE BASED STATUS
        if role == "DEVELOPER":
            ticket.status = "IN_PROGRESS"
            ticket.dev_completed = False

        elif role == "TESTER":
            ticket.status = "TESTING"
            ticket.tester_completed = False

        ticket.save()  # let model handle last_assigned_to

        # notification
        notify_assignment(
            ticket,
            assigned_by=request.user,
            role=role
        )

        # history (use old_assigned, not ticket.last_assigned_to)
        TicketHistory.objects.create(
            ticket=ticket,
            action="ASSIGNED",
            performed_by=request.user,
            old_value=str(old_assigned),
            new_value=str(user)
        )

        messages.success(request, "Ticket assigned successfully")
        return redirect("pm_all_tickets")

    return render(request, "pm/assign_ticket.html", {
        "ticket": ticket,
        "developers": developers,
        "testers": testers
    })


# ---------------- EDIT TICKET ----------------
@login_required
def pm_edit_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # only PM/Admin can edit (optional safety)
    if request.user.profile.role not in ['PM', 'ADMIN']:
        messages.error(request, "Not authorized")
        return redirect('pm_all_tickets')

    if request.method == "POST":

        if ticket.status not in ['OPEN']:
            messages.error(request, "Cannot edit ticket.")
            return redirect('pm_all_tickets')

        old_status = ticket.status
        old_priority = ticket.priority
        old_due = ticket.expected_due_date

        ticket.title = request.POST.get('title')
        ticket.description = request.POST.get('description')
        ticket.type = request.POST.get('type')
        ticket.priority = request.POST.get('priority')

        expected_due_date = request.POST.get('expected_due_date')
        ticket.expected_due_date = expected_due_date if expected_due_date else None

        ticket.save()

        # history logs (optional but good practice)
        if old_status != ticket.status:
            log_history(ticket, "STATUS_CHANGED", request.user, old_status, ticket.status)

        if old_priority != ticket.priority:
            log_history(ticket, "UPDATED", request.user, old_priority, ticket.priority)

        messages.success(request, "Ticket updated successfully")
        return redirect('pm_all_tickets')

    return render(request, 'pm/edit_ticket.html', {
        'ticket': ticket
    })


# ---------------- CANCEL TICKET (ONLY OPEN) ----------------
@login_required
def pm_cancel_ticket(request, ticket_id):

    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    # ---------------- RULE: ONLY OPEN ----------------
    if ticket.status != 'OPEN':
        messages.error(request, "Only OPEN tickets can be cancelled.")
        return redirect('pm_all_tickets')

    old_status = ticket.status

    ticket.status = 'CANCELLED'
    ticket.save()

    # ---------------- HISTORY LOG ----------------
    log_history(
        ticket=ticket,
        action='STATUS_CHANGED',
        user=request.user,
        old_value=old_status,
        new_value='CANCELLED'
    )

    messages.success(request, "Ticket cancelled successfully.")
    return redirect('pm_all_tickets')



# ---------------- PM CLOSE TICKET (after testing done) ----------------
@login_required
def pm_close_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    if ticket.status == "TESTING":
        ticket.status = "CLOSED"
        ticket.tester_completed = True
        ticket.save()

        messages.success(request, "Ticket closed successfully")

    return redirect("pm_all_tickets")

'''
@login_required
@session_timeout
@role_required('CLIENT')
def client_dashboard(request):
    user = request.user

    # Total tickets
    total_tickets = Ticket.objects.filter(client=user).count()

    # Open tickets = OPEN + ASSIGNED
    open_tickets = Ticket.objects.filter(
        client=user,
        status__in=['OPEN', 'ASSIGNED']
    ).count()

    # In Progress tickets = only IN_PROGRESS
    in_progress = Ticket.objects.filter(
        client=user,
        status='IN_PROGRESS'
    ).count()

    # Resolved tickets = RESOLVED
    resolved = Ticket.objects.filter(
        client=user,
        status='RESOLVED'
    ).count()

    # Closed tickets = CLOSED
    closed = Ticket.objects.filter(
        client=user,
        status='CLOSED'
    ).count()

    # Recent 5 tickets
    recent_tickets = Ticket.objects.filter(
        client=user
    ).order_by('-created_at')[:5]

    context = {
        'total_tickets': total_tickets,
        'open_tickets': open_tickets,
        'in_progress': in_progress,
        'resolved': resolved,
        'closed': closed,
        'recent_tickets': recent_tickets
    }

    return render(request, 'client/dashboard.html', context)

@login_required
@session_timeout
@role_required('CLIENT')
def create_ticket(request):
    user = request.user
    websites = Website.objects.filter(client=user, is_active=True)

    if request.method == 'POST':
        website_id = request.POST.get('website')
        title = request.POST.get('title')
        description = request.POST.get('description')
        priority = request.POST.get('priority')
        files = request.FILES.getlist('attachments')

        # Validation
        if not website_id or not title or not description or not priority:
            messages.error(request, "All fields are required.")
            return redirect('create_ticket')

        website = websites.filter(id=website_id).first()
        if not website:
            messages.error(request, "Invalid website selection.")
            return redirect('create_ticket')

        # Create Ticket
        ticket = Ticket.objects.create(
            client=user,
            website=website,
            title=title,
            description=description,
            priority=priority,
            status='OPEN'
        )

        # Add TicketHistory
        TicketHistory.objects.create(
            ticket=ticket,
            action='CREATED',
            performed_by=user,
            old_value='',
            new_value='OPEN'
        )

        # Save attachments
        for file in files:
            Attachment.objects.create(
                ticket=ticket,
                file=file,
                uploaded_by=user
            )

        messages.success(request, f"Ticket {ticket.ticket_id} created successfully!")
        return redirect('client_dashboard')

    context = {
        'websites': websites,
    }
    return render(request, 'client/create_ticket.html', context)


@login_required
@session_timeout
@role_required('CLIENT')
def cancel_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id, client=request.user)

    if request.method != 'POST':
        messages.error(request, "Invalid request method.")
        return redirect('client_dashboard')

    if ticket.status != 'OPEN':
        messages.error(request, "You can cancel only open tickets.")
        return redirect('client_dashboard')

    ticket.status = 'CANCELLED'
    ticket.closed_at = timezone.now()
    ticket.save()

    TicketHistory.objects.create(
        ticket=ticket,
        action='CLOSED',
        performed_by=request.user,
        old_value='OPEN',
        new_value='CANCELLED'
    )

    messages.success(request, "Ticket cancelled successfully.")
    return redirect('client_dashboard')


@login_required
@session_timeout
@role_required('CLIENT')
def close_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id, client=request.user)

    if request.method != 'POST':
        messages.error(request, "Invalid request method.")
        return redirect('client_dashboard')

    if ticket.status != 'RESOLVED':
        messages.error(request, "Ticket can only be closed after it is resolved.")
        return redirect('client_dashboard')

    ticket.status = 'CLOSED'
    ticket.closed_at = timezone.now()
    ticket.save()

    TicketHistory.objects.create(
        ticket=ticket,
        action='CLOSED',
        performed_by=request.user,
        old_value='RESOLVED',
        new_value='CLOSED'
    )

    messages.success(request, "Ticket closed successfully.")
    return redirect('client_dashboard')

@login_required
@session_timeout
@role_required('CLIENT')
def edit_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id, client=request.user)
    websites = Website.objects.filter(client=request.user, is_active=True)

    if request.method == 'POST':
        website_id = request.POST.get('website')
        title = request.POST.get('title')
        description = request.POST.get('description')
        priority = request.POST.get('priority')
        files = request.FILES.getlist('attachments')

        website = websites.filter(id=website_id).first()
        if not website:
            messages.error(request, "Invalid website selection.")
            return redirect('edit_ticket', ticket_id=ticket.ticket_id)

        # Update ticket
        ticket.website = website
        ticket.title = title
        ticket.description = description
        ticket.priority = priority
        ticket.save()

        # Save attachments
        for file in files:
            Attachment.objects.create(ticket=ticket, file=file, uploaded_by=request.user)

        messages.success(request, f"Ticket {ticket.ticket_id} updated successfully!")
        return redirect('client_dashboard')

    context = {
        'ticket': ticket,
        'websites': websites
    }
    return render(request, 'client/edit_ticket.html', context)

@login_required
@session_timeout
@role_required('CLIENT')
def my_tickets(request):
    user = request.user
    tickets = Ticket.objects.filter(client=user)

    # --- Filters ---
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')
    priority = request.GET.get('priority', '')
    from_date = request.GET.get('from_date', '')
    to_date = request.GET.get('to_date', '')

    if search:
        tickets = tickets.filter(
            Q(ticket_id__icontains=search) |
            Q(title__icontains=search) |
            Q(website__website_name__icontains=search)
        )

    if status:
        tickets = tickets.filter(status=status)

    if priority:
        tickets = tickets.filter(priority=priority)

    # ✅ FIXED DATE FILTER (timezone safe)
    if from_date:
        from_dt = make_aware(datetime.combine(
            datetime.strptime(from_date, "%Y-%m-%d"), time.min
        ))
        tickets = tickets.filter(created_at__gte=from_dt)

    if to_date:
        to_dt = make_aware(datetime.combine(
            datetime.strptime(to_date, "%Y-%m-%d"), time.max
        ))
        tickets = tickets.filter(created_at__lte=to_dt)

    # --- Sorting ---
    sort_by = request.GET.get('sort_by', 'created_at')
    sort_order = request.GET.get('sort_order', 'desc')

    if sort_order == 'asc':
        tickets = tickets.order_by(sort_by)
    else:
        tickets = tickets.order_by(f'-{sort_by}')

    # --- Pagination ---
    paginator = Paginator(tickets, 10)
    page_number = request.GET.get('page')
    tickets_page = paginator.get_page(page_number)

    context = {
        'tickets': tickets_page,
        'statuses': Ticket.STATUS_CHOICES,
        'priorities': Ticket.PRIORITY_CHOICES,
        'current_sort_by': sort_by,
        'current_sort_order': sort_order,

        # preserve filters
        'search': search,
        'status_filter': status,
        'priority_filter': priority,
        'from_date': from_date,
        'to_date': to_date,
    }

    return render(request, 'client/my_tickets.html', context)


@login_required
@session_timeout
@role_required('CLIENT')
def view_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id, client=request.user)

    # Get comments, attachments, and history
    comments = ticket.comments.all().order_by('-created_at')
    attachments = ticket.attachments.all().order_by('-created_at')
    history = TicketHistory.objects.filter(ticket=ticket).order_by('-timestamp')

    if request.method == 'POST':
        comment_text = request.POST.get('comment')
        files = request.FILES.getlist('attachments')

        # Add comment
        if comment_text:
            Comment.objects.create(
                ticket=ticket,
                user=request.user,
                comment_text=comment_text
            )
            TicketHistory.objects.create(
                ticket=ticket,
                action='COMMENT_ADDED',
                performed_by=request.user,
                new_value='Comment added'
            )

        # Add attachments and log in history
        for file in files:
            attachment = Attachment.objects.create(
                ticket=ticket,
                file=file,
                uploaded_by=request.user
            )
            TicketHistory.objects.create(
                ticket=ticket,
                action='ATTACHMENT_ADDED',
                performed_by=request.user,
                new_value=attachment.file.name.split('/')[-1]  # filename only
            )

        messages.success(request, "Update added successfully!")
        return redirect('view_ticket', ticket_id=ticket.ticket_id)

    return render(request, 'client/view_ticket.html', {
        'ticket': ticket,
        'comments': comments,
        'attachments': attachments,
        'history': history,
    })

@login_required
@session_timeout
@role_required('CLIENT')
def reopen_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id, client=request.user)

    if request.method != 'POST':
        messages.error(request, "Invalid request method.")
        return redirect('client_dashboard')

    if ticket.status != 'CLOSED':
        messages.error(request, "Only closed tickets can be reopened.")
        return redirect('client_dashboard')

    old_status = ticket.status

    # Step 1: Move to REOPENED
    ticket.status = 'REOPENED'

    # Step 2: Increment reopen count
    ticket.reopened_count += 1

    # Step 3: Reset timestamps
    ticket.closed_at = None
    ticket.resolved_at = None

    ticket.assigned_to = None

    #  Reset SLA
    ticket.due_date = ticket.set_due_date()

    ticket.save()

    #  Log history
    TicketHistory.objects.create(
        ticket=ticket,
        action='REOPENED',
        field_changed='status',
        old_value=old_status,
        new_value='REOPENED',
        performed_by=request.user,
        reason="Client reopened the ticket"
    )

    messages.success(request, "Ticket reopened successfully. It will be reviewed by admin.")
    return redirect('view_ticket', ticket_id=ticket.ticket_id)


@login_required
@session_timeout
@role_required('CLIENT')
def my_websites(request):
    user = request.user
    websites = Website.objects.filter(client=user)

    # --- Filters ---
    search = request.GET.get('search', '')
    status = request.GET.get('status', '')

    if search:
        websites = websites.filter(
            Q(website_name__icontains=search) |
            Q(domain__icontains=search)
        )

    if status:
        websites = websites.filter(is_active=(status == 'active'))

    # --- Sorting ---
    sort_by = request.GET.get('sort_by', 'id')
    sort_order = request.GET.get('sort_order', 'desc')

    if sort_order == 'asc':
        websites = websites.order_by(sort_by)
    else:
        websites = websites.order_by(f'-{sort_by}')

    # --- Pagination ---
    paginator = Paginator(websites, 10)
    page_number = request.GET.get('page')
    websites_page = paginator.get_page(page_number)

    context = {
        'websites': websites_page,
        'current_sort_by': sort_by,
        'current_sort_order': sort_order,
    }

    return render(request, 'client/my_websites.html', context)

@login_required
@session_timeout
@role_required('CLIENT')
def edit_website(request, website_id):
    website = get_object_or_404(Website, id=website_id, client=request.user)

    if request.method == 'POST':
        website_name = request.POST.get('website_name')
        domain = request.POST.get('domain')

        # Validation
        if not website_name or not domain:
            messages.error(request, "All fields are required.")
            return redirect('edit_website', website_id=website.id)

        website.website_name = website_name
        website.domain = domain
        website.save()

        messages.success(request, "Website updated successfully!")
        return redirect('my_websites')

    return render(request, 'client/edit_website.html', {
        'website': website
    })

@login_required
@session_timeout
@role_required('CLIENT')
def website_detail(request, website_id):
    website = get_object_or_404(Website, id=website_id, client=request.user)

    technologies = WebsiteTechnology.objects.filter(website=website)
    tickets = Ticket.objects.filter(website=website).order_by('-created_at')

    return render(request, 'client/website_detail.html', {
        'website': website,
        'technologies': technologies,
        'tickets': tickets
    })





# DEVELOPER VIEWS
@login_required
@session_timeout
@role_required('DEVELOPER')
def developer_dashboard(request):
    user = request.user
    now = timezone.localtime()   # ✅ important
    today = now.date()

    # ✅ START & END OF TODAY (timezone safe)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    tickets = Ticket.objects.filter(assigned_to=user)

    # ================= SUMMARY =================
    total = tickets.count()
    assigned = tickets.filter(status='ASSIGNED').count()
    in_progress = tickets.filter(status='IN_PROGRESS').count()
    resolved = tickets.filter(status='RESOLVED').count()
    closed = tickets.filter(status='CLOSED').count()

    # ================= OVERDUE =================
    overdue = tickets.filter(
        due_date__isnull=False,
        due_date__lt=now,
        status__in=['ASSIGNED', 'IN_PROGRESS']
    ).count()

    # ================= DUE TODAY =================
    due_today = tickets.filter(
        due_date__range=(start, end),
        status__in=['ASSIGNED', 'IN_PROGRESS']
    ).order_by('due_date')

    # ================= RECENT =================
    recent_tickets = tickets.order_by('-created_at')[:5]

    # ================= TODAY PRODUCTIVITY =================

    # ✅ FIXED UPDATED TODAY
    updated_today = tickets.filter(
        updated_at__range=(start, end)
    ).count()

    # ✅ FIXED RESOLVED TODAY
    resolved_today = tickets.filter(
        status='RESOLVED',
        resolved_at__range=(start, end)
    ).count()

    # ✅ PENDING WORK
    pending_work = tickets.filter(
        status__in=['ASSIGNED', 'IN_PROGRESS']
    ).count()

    context = {
        'total': total,
        'assigned': assigned,
        'in_progress': in_progress,
        'resolved': resolved,
        'closed': closed,

        'overdue': overdue,
        'pending_work': pending_work,

        'due_today': due_today,
        'recent_tickets': recent_tickets,

        'updated_today': updated_today,
        'resolved_today': resolved_today,
    }

    return render(request, 'developer/dashboard.html', context)


@login_required
@session_timeout
@role_required('DEVELOPER')
def update_ticket_status(request, ticket_id):
    if request.method == 'POST':
        ticket = get_object_or_404(
            Ticket,
            ticket_id=ticket_id,
            assigned_to=request.user
        )

        new_status = request.POST.get('status')
        old_status = ticket.status

        # -------------------- VALID TRANSITIONS --------------------
        allowed_transitions = {
            'OPEN': [],  # developer cannot touch
            'ASSIGNED': ['IN_PROGRESS'],
            'IN_PROGRESS': ['RESOLVED'],
            'RESOLVED': [],   # client will close
            'CLOSED': [],
        }

        # -------------------- VALIDATION --------------------
        if new_status not in allowed_transitions.get(old_status, []):
            messages.error(
                request,
                f"Invalid status change from {old_status} to {new_status}"
            )
            return redirect('developer_dashboard')

        # -------------------- APPLY CHANGE --------------------
        ticket.status = new_status

        if new_status == 'RESOLVED':
            ticket.resolved_at = timezone.now()

        ticket.save()

        # -------------------- HISTORY --------------------
        TicketHistory.objects.create(
            ticket=ticket,
            action='STATUS_CHANGED',
            performed_by=request.user,
            old_value=old_status,
            new_value=new_status
        )

        messages.success(request, f"Status updated to {new_status}")

    return redirect('developer_dashboard')

@login_required
@session_timeout
@role_required('DEVELOPER')
def my_assigned_tickets(request):
    user = request.user
    today = timezone.now().date()
    
    tickets = Ticket.objects.filter(assigned_to=user).exclude(status__in=['OPEN', 'CANCELLED'])
    statuses = [s for s in Ticket.STATUS_CHOICES if s[0] not in ['OPEN', 'CANCELLED']]

    # ---------------- FILTERS ----------------
    search = request.GET.get('search', '')
    status_filter = request.GET.get('status', '')
    priority = request.GET.get('priority', '')
    from_date = request.GET.get('from_date', '')
    to_date = request.GET.get('to_date', '')

    if search:
        tickets = tickets.filter(
            Q(ticket_id__icontains=search) |
            Q(title__icontains=search) |
            Q(client__username__icontains=search)
        )
    if status_filter:
        tickets = tickets.filter(status=status_filter)
    if priority:
        tickets = tickets.filter(priority=priority)
    if from_date and to_date:
        tickets = tickets.filter(created_at__date__range=[from_date, to_date])

    # ---------------- STATUS CHANGE ----------------
    if request.method == "POST":
        ticket_id = request.POST.get("ticket_id")
        new_status = request.POST.get("status")
        if ticket_id and new_status:
            try:
                ticket = Ticket.objects.get(ticket_id=ticket_id, assigned_to=user)
                old_status = ticket.status

                # Only proceed if status is actually changing
                if new_status != old_status:
                    # Enforce next-step workflow, same as view_developer_ticket
                    workflow = {
                        "ASSIGNED": "IN_PROGRESS",
                        "IN_PROGRESS": "RESOLVED",
                        "RESOLVED": "CLOSED",
                    }
                    next_status = workflow.get(old_status)
                    if new_status == next_status:
                        ticket.status = new_status
                        ticket.save()

                        # Record history
                        TicketHistory.objects.create(
                            ticket=ticket,
                            action="STATUS_CHANGED",
                            performed_by=user,
                            old_value=old_status,
                            new_value=new_status
                        )

                        # Notify client using utility function
                        notify_client_status_change(ticket, old_status, new_status)
                        messages.success(request, f"Status updated from {old_status} → {new_status} and client notified!")

                    else:
                        messages.error(request, f"Invalid status change from {old_status} → {new_status}")

                return redirect('my_assigned_tickets')

            except Ticket.DoesNotExist:
                pass  # silently ignore

    # ---------------- SORTING ----------------
    sort_by = request.GET.get('sort_by', 'due_date')
    sort_order = request.GET.get('sort_order', 'asc')
    tickets = tickets.order_by(sort_by if sort_order == 'asc' else f'-{sort_by}')

    # ---------------- EXPORT ----------------
    if request.GET.get('export') == 'csv':
        import csv
        from django.http import HttpResponse
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="tickets.csv"'
        writer = csv.writer(response)
        writer.writerow(['Ticket ID', 'Client', 'Title', 'Priority', 'Status', 'Due Date'])
        for t in tickets:
            writer.writerow([t.ticket_id, t.client.username, t.title, t.priority, t.status, t.due_date])
        return response

    # ---------------- PAGINATION ----------------
    from django.core.paginator import Paginator
    paginator = Paginator(tickets, 10)
    page_number = request.GET.get('page')
    tickets_page = paginator.get_page(page_number)

    context = {
        'tickets': tickets_page,
        'statuses': statuses,
        'priorities': Ticket.PRIORITY_CHOICES,
        'current_sort_by': sort_by,
        'current_sort_order': sort_order,
        'today': today,
    }
    return render(request, 'developer/my_assigned_tickets.html', context)


@login_required
@session_timeout
@role_required('DEVELOPER')
def view_developer_ticket(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)

    if request.method == "POST":
        status_change = request.POST.get("status")
        if status_change:
            # Only allow next step in workflow
            workflow = {
                "ASSIGNED": "IN_PROGRESS",
                "IN_PROGRESS": "RESOLVED",
                "RESOLVED": "CLOSED",
            }
            next_status = workflow.get(ticket.status)
            if status_change == next_status:
                old_status = ticket.status
                ticket.status = status_change
                ticket.save()

                TicketHistory.objects.create(
                    ticket=ticket,
                    action="STATUS_CHANGED",
                    performed_by=request.user,
                    old_value=old_status,
                    new_value=status_change
                )

                # Notify client
                notify_client_status_change(ticket, old_status, status_change)

                messages.success(request, f"Status updated from {old_status} → {status_change} and client notified!")
            else:
                messages.error(request, f"Invalid status change from {ticket.status} → {status_change}")

        return redirect('view_developer_ticket', ticket_id=ticket.ticket_id)

    comments = ticket.comments.select_related('user').order_by('created_at')
    attachments = ticket.attachments.order_by('-created_at')
    history = TicketHistory.objects.filter(ticket=ticket).select_related('performed_by').order_by('-timestamp')
    today = timezone.now().date()

    if ticket.due_date:
        sla_status = (
            "Overdue 🔴" if ticket.due_date.date() < today else
            "Due Today 🟠" if ticket.due_date.date() == today else
            "Safe 🟢"
            )
    else:
        sla_status = "No Due Date ⚪"

    context = {
        'ticket': ticket,
        'comments': comments,
        'attachments': attachments,
        'history': history,
        'sla_status': sla_status,
        'today': today
    }

    return render(request, 'developer/view_ticket.html', context)


@login_required
@session_timeout
@role_required('DEVELOPER')
def developer_analytics(request):
    user = request.user
    today = timezone.now().date()

    # ------------------ Time Range Filter ------------------
    range_option = request.GET.get('range', '4weeks')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')

    if start_date and end_date:
        start_date = parse_date(start_date)
        end_date = parse_date(end_date)
        if not start_date or not end_date:
            start_date = today - timedelta(days=28)
            end_date = today
    else:
        if range_option == '7days':
            start_date = today - timedelta(days=7)
        elif range_option == '30days':
            start_date = today - timedelta(days=30)
        else:
            start_date = today - timedelta(days=28)
        end_date = today

    # ------------------- Tickets -------------------
    tickets = Ticket.objects.filter(assigned_to=user)
    resolved_tickets = tickets.filter(
        status__in=['RESOLVED', 'CLOSED'], 
        updated_at__date__range=[start_date, end_date]
    )
    pending_tickets = tickets.filter(status__in=['ASSIGNED', 'IN_PROGRESS'])
    overdue_tickets = pending_tickets.filter(due_date__date__lt=today)

    # Tickets per week
    week_count = (end_date - start_date).days // 7 + 1
    tickets_per_week = []
    for i in range(week_count):
        week_start = start_date + timedelta(days=i*7)
        week_end = min(week_start + timedelta(days=6), end_date)
        count = resolved_tickets.filter(updated_at__date__range=[week_start, week_end]).count()
        tickets_per_week.append({'week_start': week_start.isoformat(), 'count': count})

    # Avg resolution time
    resolved_with_time = resolved_tickets.annotate(
        resolution_time=ExpressionWrapper(F('updated_at')-F('created_at'), output_field=DurationField())
    )
    avg_resolution_time = resolved_with_time.aggregate(avg_time=Avg('resolution_time'))['avg_time']
    if avg_resolution_time:
        avg_resolution_time = avg_resolution_time.total_seconds() / (24*60*60)

    # Pending tickets by priority
    pending_by_priority = list(pending_tickets.values('priority').annotate(count=Count('id')))

    # Comments trend per week
    comments = Comment.objects.filter(user=user, created_at__date__range=[start_date, end_date])
    comments_per_week = []
    for i in range(week_count):
        week_start = start_date + timedelta(days=i*7)
        week_end = min(week_start + timedelta(days=6), end_date)
        count = comments.filter(created_at__date__range=[week_start, week_end]).count()
        comments_per_week.append({'week_start': week_start.isoformat(), 'count': count})

    # Tickets by status for chart
    tickets_status = list(tickets.values('status').annotate(count=Count('id')))

    context = {
        'tickets_per_week': tickets_per_week,
        'avg_resolution_time': avg_resolution_time,
        'pending_by_priority': pending_by_priority,
        'comments_per_week': comments_per_week,
        'overdue_tickets_count': overdue_tickets.count(),
        'total_tickets': tickets.count(),
        'resolved_tickets_count': resolved_tickets.count(),
        'start_date': start_date,
        'end_date': end_date,
        'range_option': range_option,
        'tickets_status': tickets_status,
    }
    return render(request, 'developer/analytics.html', context)






#ADMIN VIEWS

from django.utils import timezone
from django.utils.timezone import localtime, make_aware
from django.db.models import Count, Q
from django.shortcuts import render
from django.contrib.auth.decorators import login_required

@login_required
@session_timeout
@role_required('ADMIN')
def admin_dashboard(request):

    # ✅ FIX TIMEZONE
    now = localtime()
    today = now.date()

    # ✅ BASE QUERY
    tickets = Ticket.objects.all()

    # ================= KPI =================
    total_tickets = tickets.exclude(status='CANCELLED').count()

    status_counts = tickets.values('status').annotate(count=Count('id'))
    status_map = {item['status']: item['count'] for item in status_counts}

    open_tickets = status_map.get('OPEN', 0)
    in_progress_tickets = status_map.get('IN_PROGRESS', 0)

    overdue_tickets = tickets.filter(
        status__in=['OPEN', 'ASSIGNED', 'IN_PROGRESS'],
        due_date__lt=now
    ).count()

    total_clients = Profile.objects.filter(role='CLIENT').count()
    total_developers = Profile.objects.filter(role='DEVELOPER').count()

    # ================= TODAY FILTER =================
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    created_today = tickets.filter(created_at__range=(start, end)).count()

    assigned_today = tickets.filter(
        assigned_at__range=(start, end)
    ).count()

    closed_today = tickets.filter(
        status='CLOSED',
        closed_at__range=(start, end)
    ).count()

    # ✅ FIXED REOPEN LOGIC
    reopened_today = tickets.filter(
        reopened_count__gt=0,
        updated_at__range=(start, end)
    ).count()

    # ================= RECENT =================
    recent_tickets = tickets.select_related(
        'client', 'assigned_to'
    ).order_by('-created_at')[:10]

    # ================= DEVELOPER WORKLOAD =================
    developers = Profile.objects.filter(role='DEVELOPER').select_related('user')

    developer_workload = []

    for dev in developers:
        user = dev.user

        dev_tickets = tickets.filter(assigned_to=user)

        assigned = dev_tickets.count()

        assigned_today_dev = dev_tickets.filter(
            assigned_at__range=(start, end)
        ).count()

        in_progress = dev_tickets.filter(status='IN_PROGRESS').count()

        resolved_today_dev = dev_tickets.filter(
            status='RESOLVED',
            resolved_at__range=(start, end)
        ).count()

        pending = dev_tickets.filter(
            status__in=['ASSIGNED', 'IN_PROGRESS']
        ).count()

        resolved_total = dev_tickets.filter(status='RESOLVED').count()

        developer_workload.append({
            'developer_id': user.id,
            'developer': f"{user.first_name} {user.last_name}",
            'assigned': assigned,
            'assigned_today': assigned_today_dev,
            'in_progress': in_progress,
            'resolved_today': resolved_today_dev,
            'total_resolved': resolved_total,
            'pending': pending,
        })

    # ================= CONTEXT =================
    context = {
        'total_tickets': total_tickets,
        'open_tickets': open_tickets,
        'in_progress_tickets': in_progress_tickets,
        'overdue_tickets': overdue_tickets,
        'total_clients': total_clients,
        'total_developers': total_developers,

        'created_today': created_today,
        'assigned_today': assigned_today,
        'closed_today': closed_today,
        'reopened_today': reopened_today,

        'recent_tickets': recent_tickets,
        'developer_workload': developer_workload,
    }

    return render(request, 'admin/dashboard.html', context)


# ---------------- VIEW TICKET DETAIL ----------------
@login_required
@session_timeout
@role_required('ADMIN')
def view_ticket_detail(request, ticket_id):
    ticket = get_object_or_404(Ticket, ticket_id=ticket_id)
    return render(request, 'admin/view_ticket_detail.html', {'ticket': ticket})


# ---------------- ASSIGN TICKET ----------------
@login_required
@session_timeout
@role_required('ADMIN')
def assign_ticket(request, ticket_id):
    if request.method == "POST":
        ticket = get_object_or_404(Ticket, ticket_id=ticket_id)
        dev_id = request.POST.get('assigned_to')
        if dev_id:
            developer = get_object_or_404(User, id=dev_id)
            ticket.assigned_to = developer
            ticket.status = 'ASSIGNED'
            ticket.assigned_at = timezone.now()
            ticket.save()

            # Send email to developer
            notify_developer_assignment(ticket)

            messages.success(request, f"{ticket.ticket_id} assigned to {developer.first_name} {developer.last_name}")
        else:
            messages.error(request, "No developer selected.")
    return redirect('admin_dashboard')


# ---------------- CHANGE TICKET STATUS ----------------
@login_required
@session_timeout
@role_required('ADMIN')
def change_ticket_status(request, ticket_id):
    if request.method == "POST":
        ticket = get_object_or_404(Ticket, ticket_id=ticket_id)
        old_status = ticket.status
        new_status = request.POST.get('status')

        if new_status:
            ticket.status = new_status

            # Update timestamps
            if new_status == 'RESOLVED':
                ticket.resolved_at = timezone.now()
            elif new_status == 'CLOSED':
                ticket.closed_at = timezone.now()
            elif new_status == 'REOPENED':
                ticket.reopened_count += 1
                ticket.status = 'REOPENED'
            ticket.save()

            # Send email to client about status change
            notify_client_status_change(ticket, old_status, new_status)

            messages.success(request, f"{ticket.ticket_id} status updated to {new_status}")
        else:
            messages.error(request, "No status selected.")
    return redirect('admin_dashboard')


@login_required
@session_timeout
@role_required('ADMIN')
def admin_all_tickets(request):
    return render(request, 'admin/all_tickets.html')

@login_required
@session_timeout
@role_required('ADMIN')
def admin_unassigned_tickets(request):
    return render(request, 'admin/unassigned_tickets.html')

@login_required
@session_timeout
@role_required('ADMIN')
def admin_overdue_tickets(request):
    return render(request, 'admin/overdue_tickets.html')

# USERS
@login_required
@session_timeout
@role_required('ADMIN')
def admin_users(request):
    return render(request, 'admin/users.html')

@login_required
@session_timeout
@role_required('ADMIN')
def admin_clients(request):
    return render(request, 'admin/clients.html')

@login_required
@session_timeout
@role_required('ADMIN')
def admin_developers(request):
    return render(request, 'admin/developers.html')

# WEBSITES
@login_required
@session_timeout
@role_required('ADMIN')
def admin_websites(request):
    return render(request, 'admin/websites.html')

# REPORTS
@login_required
@session_timeout
@role_required('ADMIN')
def admin_reports(request):
    return render(request, 'admin/reports.html')

@login_required
@session_timeout
@role_required('ADMIN')
def admin_daily_activity(request):
    return render(request, 'admin/daily_activity.html')

# LOGS
@login_required
@session_timeout
@role_required('ADMIN')
def admin_logs(request):
    return render(request, 'admin/logs.html')
'''