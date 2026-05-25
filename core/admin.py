from django.contrib import admin
from .models import (
    UserHistory,
    Profile,
    Project,
    ProjectHistory,
    Technology,
    ProjectTechnology,
    ProjectMembership,
    Ticket,
    TicketHistory,
    Comment,
    Attachment,
    Notification
)

admin.site.register(UserHistory)
admin.site.register(Profile)
admin.site.register(Project)
admin.site.register(ProjectHistory)
admin.site.register(Technology)
admin.site.register(ProjectTechnology)
admin.site.register(ProjectMembership)
admin.site.register(Ticket)
admin.site.register(TicketHistory)
admin.site.register(Comment)
admin.site.register(Attachment)
admin.site.register(Notification)