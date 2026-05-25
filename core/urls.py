from django.urls import path
from django.contrib.auth import views as auth_views

from .views import (
    
    get_project_members,
    create_ticket, notifications_view, mark_notifications_read, created_tickets,
    pm_assign_ticket,
    pm_cancel_ticket,
    pm_create_ticket,
    pm_edit_ticket, view_ticket, edit_ticket, cancel_ticket, reopen_ticket,
    client_dashboard, projects_lists, project_detail,
    dev_dashboard, dev_assigned_projects, dev_assigned_project_detail, dev_assigned_tickets, dev_mark_ticket_done, dev_assigned_ticket_detail, dev_my_team,
    tester_assigned_project_detail, tester_dashboard, tester_assigned_projects, tester_assigned_tickets, tester_mark_ticket_failed, tester_mark_ticket_done, tester_assigned_ticket_detail, tester_my_team,
    hr_dashboard, all_users, add_user, toggle_user, view_user, edit_user,
    pm_dashboard, pm_create_project, pm_projects, pm_project_detail, pm_project_team, pm_all_tickets, pm_ticket_detail, pm_close_ticket, update_project_status, update_project_phase, add_project_members,
    about_view, login_view, CustomPasswordResetView, profile_view,
    technologies, add_technology, edit_technology, toggle_technology,
)


urlpatterns = [
    # -------------------- Authentication --------------------
    path('', login_view, name='login'),
    path('forgot-password/', CustomPasswordResetView.as_view(), name='forgot_password'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='common/reset_confirm.html', success_url='/'
    ), name='password_reset_confirm'),
    path('change-password/', auth_views.PasswordChangeView.as_view(
        template_name='common/change_password.html', success_url='/profile/'
    ), name='password_change'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),


    # -------------------- Common --------------------
    path('about/', about_view, name='about'),
    path('profile/', profile_view, name='profile'),
    


    
    # -------------------- HR Module --------------------
    # DASHBOARD
    path('hr/dashboard/', hr_dashboard, name='hr_dashboard'),
    # USER MANAGEMENT
    path('hr/users/', all_users, name='hr_all_users'),
    path('hr/users/add/', add_user, name='hr_add_user'),
    path('hr/users/<int:user_id>/', view_user, name='hr_view_user'),
    path('hr/users/<int:user_id>/edit/', edit_user, name='hr_edit_user'),
    path('hr/users/<int:user_id>/toggle/', toggle_user, name='hr_toggle_user'),
    path('hr/profile/', profile_view, name='hr_profile'),

    # Technology Management (HR)
    path('hr/technologies/', technologies, name='hr_technologies'),
    path('hr/technology/add/', add_technology, name='hr_add_technology'),
    path('hr/technology/edit/<int:id>/', edit_technology, name='hr_edit_technology'),
    path('hr/technology/toggle/<int:id>/', toggle_technology, name='toggle_technology'),


    #--------------------- Notifications --------------------
    path('notifications/', notifications_view, name='notifications'),
    path('notifications/mark-read/', mark_notifications_read, name='mark_notifications_read'),
    #--------------------- create ticket --------------------
    path('ticket/create/', create_ticket, name='create_ticket'),
    #--------------------- get project members --------------------
    path('get-project-members/<int:project_id>/', get_project_members, name='get_project_members'),
    #--------------------- created ticket --------------------
    path('tickets/', created_tickets, name='created_tickets'),
    #--------------------- view ticket --------------------
    path('ticket/<str:ticket_id>/', view_ticket, name='view_ticket'),
    #--------------------- edit ticket --------------------
    path('ticket/<str:ticket_id>/edit/', edit_ticket, name='edit_ticket'),
    #--------------------- cancel ticket --------------------
    path('ticket/<str:ticket_id>/cancel/', cancel_ticket, name='cancel_ticket'),
    #--------------------- close ticket --------------------
    #--------------------- reopen ticket --------------------
    path('ticket/<str:ticket_id>/reopen/', reopen_ticket, name='reopen_ticket'),


    # -------------------- CLIENT --------------------
    path('client/dashboard/', client_dashboard, name='client_dashboard'),
    # Projects
    path('client/projects/', projects_lists, name='projects_lists'),
    path('client/project/<int:project_id>/', project_detail, name='project_detail'),
    # Profile
    path('client/profile/', profile_view, name='client_profile'),



    # -------------------- DEV --------------------
    # Dashboard
    path('dev/dashboard/', dev_dashboard, name='dev_dashboard'),

    # Profile
    path('dev/profile/', profile_view, name='dev_profile'),

    # Projects assigned to developer
    path('dev/projects/', dev_assigned_projects, name='dev_assigned_projects'),

    # Project detail (developer view)
    path('dev/project/<int:project_id>/', dev_assigned_project_detail, name='dev_assigned_project_detail'),

    # My assigned tickets
    path('dev/tickets/', dev_assigned_tickets, name='dev_assigned_tickets'),
    # With project
    path('dev/tickets/<int:project_id>/', dev_assigned_tickets, name='dev_assigned_tickets_by_project'),

    # Mark ticket done
    path('dev/ticket/<str:ticket_id>/mark-done/', dev_mark_ticket_done, name='dev_mark_ticket_done'),

    # Ticket detail (reuse same or separate)
    path('dev/ticket/<str:ticket_id>/', dev_assigned_ticket_detail, name='dev_assigned_ticket_detail'),

    # My Team
    path('dev/my-team/', dev_my_team, name='dev_my_team'),



    # -------------------- Tester --------------------
    # Dashboard
    path('tester/dashboard/', tester_dashboard, name='tester_dashboard'),

    # Profile
    path('tester/profile/', profile_view, name='tester_profile'),

    # Projects assigned to tester
    path('tester/projects/', tester_assigned_projects, name='tester_assigned_projects'),

    # Project detail (tester view)
    path('tester/project/<int:project_id>/', tester_assigned_project_detail, name='tester_assigned_project_detail'),

    # My assigned tickets
    path('tester/tickets/', tester_assigned_tickets, name='tester_assigned_tickets'),
    # WITH project_id
    path('tester/tickets/<int:project_id>/', tester_assigned_tickets, name='tester_assigned_tickets_by_project'),

    # Mark ticket done
    path('tester/ticket/<str:ticket_id>/mark-done/', tester_mark_ticket_done, name='tester_mark_ticket_done'),
    # Mark ticket failed
    path('tester/ticket/<str:ticket_id>/fail/', tester_mark_ticket_failed, name='tester_mark_ticket_failed'),

    # Ticket detail (reuse same or separate)
    path('tester/ticket/<str:ticket_id>/', tester_assigned_ticket_detail, name='tester_assigned_ticket_detail'),

    # My Team
    path('tester/my-team/', tester_my_team, name='tester_my_team'),



    #--------------------- PM (Project Manager) --------------------
    # Dashboard
    path('pm/dashboard/', pm_dashboard, name='pm_dashboard'),

    # Projects
    path('pm/projects/', pm_projects, name='pm_projects'),
    path('pm/project/<int:project_id>/status/', update_project_status, name='update_project_status'),
    path('pm/project/<int:project_id>/phase/', update_project_phase, name='update_project_phase'),
    path('pm/project/<int:project_id>/members/', add_project_members, name='add_project_members'),
    path('pm/project/create/', pm_create_project, name='pm_create_project'),
    path('pm/project/<int:project_id>/', pm_project_detail, name='pm_project_detail'),

    # Team
    #path('pm/project/<int:project_id>/team/', pm_project_team, name='pm_project_team'),

    # Tickets (PM control)
    path('pm/project/<int:project_id>/ticket/create/', pm_create_ticket, name='pm_create_ticket'),
    # All tickets (with filters)
    path('pm/tickets/', pm_all_tickets, name='pm_all_tickets'),
    # with project filter -all tickets for a project
    path('pm/tickets/<int:project_id>/', pm_all_tickets, name='pm_project_tickets'),
    # Ticket detail (PM view - with edit/cancel/reopen options)
    path('pm/ticket/<str:ticket_id>/', pm_ticket_detail, name='pm_ticket_detail'),
    path('pm/ticket/<str:ticket_id>/edit/', pm_edit_ticket, name='pm_edit_ticket'),
    path('pm/ticket/<str:ticket_id>/cancel/', pm_cancel_ticket, name='pm_cancel_ticket'),
    # Assign / Reassign Tickets
    path('pm/ticket/<str:ticket_id>/assign/', pm_assign_ticket, name='pm_assign_ticket'),

    # Close Ticket (after testing)
    path('pm/ticket/<str:ticket_id>/close/', pm_close_ticket, name='pm_close_ticket'),
    
    # PM Project Team (reuse or separate)
    path('pm/project/team/', pm_project_team, name='pm_team'),
    path('pm/project/<int:project_id>/team/', pm_project_team, name='pm_project_team'),

    # Profile
    path('pm/profile/', profile_view, name='pm_profile'),
]