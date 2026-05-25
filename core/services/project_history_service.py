from core.models import ProjectHistory


def log_project_history(project, action, user=None, old_value=None, new_value=None):
    ProjectHistory.objects.create(
        project=project,
        action=action,
        old_value=str(old_value) if old_value else None,
        new_value=str(new_value) if new_value else None,
        performed_by=user
    )