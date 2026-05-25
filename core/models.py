from datetime import date

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone

from django.core.exceptions import ValidationError

# -------------------- Profile --------------------
class Profile(models.Model):

    ROLE_CHOICES = (
        ('ADMIN', 'Admin'),
        ('PM', 'Project Manager'),
        ('DEVELOPER', 'Developer'),
        ('TESTER', 'Tester'),
        ('CLIENT', 'Client'),
        ('HR', 'HR'),
    )

    AVAILABILITY_CHOICES = (
        ('AVAILABLE', 'Available'),
        ('BUSY', 'Busy'),
        ('ON_LEAVE', 'On Leave'),
    )

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    phone = models.CharField(max_length=15)

    availability_status = models.CharField(
        max_length=20,
        choices=AVAILABILITY_CHOICES,
        default='AVAILABLE'
    )

    # structured skills
    skills = models.ManyToManyField('Technology', blank=True)

    experience_years = models.PositiveIntegerField(null=True, blank=True)

    company_name = models.CharField(max_length=255, null=True, blank=True)
    designation = models.CharField(max_length=100, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def get_total_experience(self):
        if not self.user.date_joined:
            return self.experience_years or 0
        
        today = date.today()
        joined = self.user.date_joined.date()

        years = today.year - joined.year

        if (today.month, today.day) < (joined.month, joined.day):
            years -= 1

        return (self.experience_years or 0) + years
    
    def __str__(self):
        return self.user.username


# -------------------- UserHistory --------------------
class UserHistory(models.Model):

    ACTION_CHOICES = (
        ('CREATED', 'Created'),
        ('UPDATED', 'Updated'),
        ('ACTIVATED', 'Activated'),
        ('DEACTIVATED', 'Deactivated'),
        ('EMAIL_CHANGED', 'Email Changed'),
        ('ROLE_CHANGED', 'Role Changed'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='history')
    action = models.CharField(max_length=50, choices=ACTION_CHOICES)

    old_value = models.TextField(null=True, blank=True)
    new_value = models.TextField(null=True, blank=True)

    performed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='performed_actions')

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.email} - {self.action}"


# -------------------- Project --------------------
class Project(models.Model):

    STATUS_CHOICES = (
        ('NOT_STARTED', 'Not Started'),
        ('ACTIVE', 'Active'),
        ('ON_HOLD', 'On Hold'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    )

    PHASE_CHOICES = (
        ('NOT_STARTED', 'Not Started'),
        ('PLANNING', 'Planning'),
        ('DESIGN', 'Design'),
        ('DEVELOPMENT', 'Development'),
        ('TESTING', 'Testing'),
        ('DEPLOYMENT', 'Deployment'),
        ('MAINTENANCE', 'Maintenance'),
    )

    project_code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField()

    client = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='client_projects'
    )

    created_by = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='created_projects'
    )

    start_date = models.DateField(null=True, blank=True)
    predicted_end_date = models.DateField(null=True, blank=True)
    actual_end_date = models.DateField(null=True, blank=True)
    reason_for_delay = models.TextField(null=True, blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='NOT_STARTED'
    )

    phase = models.CharField(
        max_length=20,
        choices=PHASE_CHOICES,
        default='NOT_STARTED'
    )

    budget = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)

    status_note = models.TextField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):

        if not self.project_code:
            last_project = Project.objects.order_by('-id').first()

            if last_project and last_project.project_code:
                last_number = int(last_project.project_code.replace('PRJ', ''))
                new_number = last_number + 1
            else:
                new_number = 1

            self.project_code = f"PRJ{str(new_number).zfill(3)}"

        super().save(*args, **kwargs)

    # -------------------- HELPERS --------------------

    def get_pm(self):
        membership = self.memberships.filter(role='PM').select_related('user').first()
        return membership.user if membership else None

    def get_developers(self):
        return [m.user for m in self.memberships.filter(role='DEVELOPER')]

    def get_testers(self):
        return [m.user for m in self.memberships.filter(role='TESTER')]

    def get_client(self):
        membership = self.memberships.filter(role='CLIENT').select_related('user').first()
        return membership.user if membership else self.client

    def __str__(self):
        return f"{self.project_code} - {self.name}"


# -------------------- Project History --------------------
class ProjectHistory(models.Model):

    ACTION_CHOICES = (
        ('CREATED', 'Created'),
        ('STATUS_CHANGED', 'Status Changed'),
        ('PHASE_CHANGED', 'Phase Changed'),
        ('UPDATED', 'Updated'),
        ('MEMBER_ADDED', 'Member Added'),
    )

    project = models.ForeignKey(
        'Project',
        on_delete=models.CASCADE,
        related_name='history'
    )

    action = models.CharField(max_length=50, choices=ACTION_CHOICES)

    old_value = models.CharField(max_length=255, null=True, blank=True)
    new_value = models.CharField(max_length=255, null=True, blank=True)

    performed_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.project.project_code} - {self.action}"


# -------------------- Project Membership --------------------
class ProjectMembership(models.Model):

    ROLE_CHOICES = (
        ('PM', 'Project Manager'),
        ('DEVELOPER', 'Developer'),
        ('TESTER', 'Tester'),
        ('CLIENT', 'Client'),
    )

    project = models.ForeignKey('Project', on_delete=models.CASCADE, related_name='memberships')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='project_memberships')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)

    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('project', 'user')

    def __str__(self):
        return f"{self.user.username} - {self.role} - {self.project.name}"


# -------------------- Technology --------------------
class Technology(models.Model):
    name = models.CharField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


# -------------------- Project Technology --------------------
class ProjectTechnology(models.Model):

    project = models.ForeignKey('Project', on_delete=models.CASCADE, related_name='project_technologies')
    technology = models.ForeignKey(Technology, on_delete=models.CASCADE, related_name='technology_projects')

    role = models.CharField(
        max_length=50,
        null=True,
        blank=True,
        help_text="Backend / Frontend / DB"
    )

    class Meta:
        unique_together = ('project', 'technology')

    def __str__(self):
        return f"{self.project.name} - {self.technology.name}"


# -------------------- Ticket --------------------
class Ticket(models.Model):

    PRIORITY_CHOICES = (
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
    )

    TYPE_CHOICES = (
        ('ISSUE', 'Issue'),
        ('FEATURE', 'Feature'),
        ('UPGRADE', 'Upgrade'),
    )

    STATUS_CHOICES = (
        ('OPEN', 'Open'),
        ('IN_PROGRESS', 'In Progress'),
        ('TESTING', 'Testing'),
        ('CLOSED', 'Closed'),
        ('REOPENED', 'Reopened'),
        ('CANCELLED', 'Cancelled'),
    )

    ticket_id = models.CharField(max_length=20, unique=True, blank=True)

    title = models.CharField(max_length=255)
    description = models.TextField()

    project = models.ForeignKey('Project', on_delete=models.CASCADE, related_name='tickets')

    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='created_tickets')

    assigned_to = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='assigned_tickets'
    )

    dev_completed = models.BooleanField(default=False)
    tester_completed = models.BooleanField(default=False)

    last_assigned_to = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name='previous_tickets'
    )


    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    priority = models.CharField(max_length=10, choices=PRIORITY_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='OPEN')

    assigned_at = models.DateTimeField(null=True, blank=True)
    expected_due_date = models.DateTimeField(null=True, blank=True)
    due_date = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    closed_at = models.DateTimeField(null=True, blank=True)

    reopened_count = models.IntegerField(default=0)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['assigned_to']),
            models.Index(fields=['project']),
        ]

    @property
    def is_overdue(self):
        if self.due_date and self.status != 'CLOSED':
            return self.due_date < timezone.now()
        return False

    def save(self, *args, **kwargs):

        # ---------- GENERATE TICKET ID ----------
        if not self.ticket_id:
            last_ticket = Ticket.objects.order_by('-id').first()
            new_id = int(last_ticket.ticket_id.replace('TCKT', '')) + 1 if last_ticket and last_ticket.ticket_id else 1
            self.ticket_id = f"TCKT{str(new_id).zfill(4)}"


        if self.assigned_to:
            role = self.assigned_to.profile.role
            if role == "TESTER" and not self.dev_completed:
                raise ValidationError("Developer must complete work before assigning to tester")
            

        # ---------- HANDLE ASSIGNMENT ----------
        if self.pk:
            old = Ticket.objects.get(pk=self.pk)


            if old.assigned_to != self.assigned_to:
                self.last_assigned_to = old.assigned_to

                if self.assigned_to:
                    role = self.assigned_to.profile.role

                    if role == 'DEVELOPER':
                        self.dev_completed = False
                    elif role == 'TESTER':
                        self.tester_completed = False

                self.assigned_at = timezone.now()
        else:
            if self.assigned_to:
                self.assigned_at = timezone.now()
        
        # --
        if self.status == 'CLOSED':
            if not self.closed_at:
                self.closed_at = timezone.now()
            if not self.due_date:
                self.due_date = timezone.now()

        else:
            self.closed_at = None

        super().save(*args, **kwargs)

    def __str__(self):
        return self.ticket_id


# -------------------- Ticket History --------------------
class TicketHistory(models.Model):

    ACTION_CHOICES = (
        ('CREATED', 'Created'),
        ('ASSIGNED', 'Assigned'),
        ('STATUS_CHANGED', 'Status Changed'),
        ('REOPENED', 'Reopened'),
        ('COMMENT_ADDED', 'Comment Added'),
        ('ATTACHMENT_ADDED', 'Attachment Added'),
        ('DUE_DATE_CHANGED', 'Due Date Changed'),
        ('DEV_COMPLETED', 'Dev Completed'),
        ('TESTING_DONE', 'Testing Done'),
        ('TESTING_FAILED', 'Testing Failed'),
    )

    ticket = models.ForeignKey('Ticket', on_delete=models.CASCADE, related_name='history')

    action = models.CharField(max_length=50, choices=ACTION_CHOICES)

    old_value = models.CharField(max_length=255, null=True, blank=True)
    new_value = models.CharField(max_length=255, null=True, blank=True)

    performed_by = models.ForeignKey(User, on_delete=models.CASCADE)

    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.ticket.ticket_id} - {self.action}"


# -------------------- Comment --------------------
class Comment(models.Model):

    ticket = models.ForeignKey('Ticket', on_delete=models.CASCADE, related_name='comments')
    user = models.ForeignKey(User, on_delete=models.CASCADE)

    comment_text = models.TextField()

    is_internal = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - {self.ticket.ticket_id}"


# -------------------- Attachment --------------------
class Attachment(models.Model):

    ticket = models.ForeignKey('Ticket', on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to='attachments/')

    uploaded_by = models.ForeignKey(User, on_delete=models.CASCADE)

    description = models.CharField(max_length=255, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.ticket.ticket_id} - Attachment"


# -------------------- Notification --------------------
class Notification(models.Model):

    NOTIFICATION_TYPE_CHOICES = (
        ('TICKET_CREATED', 'Ticket Created'),
        ('TICKET_ASSIGNED', 'Ticket Assigned'),
        ('STATUS_CHANGED', 'Status Changed'),
        ('REOPENED', 'Reopened'),
        ('COMMENT_ADDED', 'Comment Added'),
        ('ATTACHMENT_ADDED', 'Attachment Added'),
        ('PROJECT_STATUS_CHANGED', 'Project Status Changed'),
        ('PROJECT_MEMBER_ADDED', 'Project Member Added'),
    )

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')

    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='sent_notifications'
    )

    message = models.TextField()

    notification_type = models.CharField(max_length=50, choices=NOTIFICATION_TYPE_CHOICES)

    ticket = models.ForeignKey('Ticket', on_delete=models.CASCADE, null=True, blank=True)
    project = models.ForeignKey('Project', on_delete=models.CASCADE, null=True, blank=True)

    comment = models.ForeignKey('Comment', on_delete=models.CASCADE, null=True, blank=True)
    attachment = models.ForeignKey('Attachment', on_delete=models.CASCADE, null=True, blank=True)

    is_read = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read']),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.notification_type}"