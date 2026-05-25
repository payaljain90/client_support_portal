from core.models import UserHistory

import logging
logger = logging.getLogger(__name__)

def log_user_history(user, action, performed_by, old_value=None, new_value=None):
    try:
        if not user:
            logger.warning("No user passed to history logger")
            return

        UserHistory.objects.create(
            user=user,
            action=action,
            old_value=str(old_value) if old_value else "",
            new_value=str(new_value) if new_value else "",
            performed_by=performed_by
        )

        logger.info(f"History logged: {user} - {action}")

    except Exception as e:
        logger.exception(f"History logging failed: {e}")