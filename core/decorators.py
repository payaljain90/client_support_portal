import time
from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from django.contrib.auth import logout

# ---------------- ROLE CHECK ----------------

def role_required(required_role):
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')

            if not hasattr(request.user, 'profile') or request.user.profile.role != required_role:
                messages.error(request, "Unauthorized access")
                return redirect('login')

            return view_func(request, *args, **kwargs)
        return wrapper
    return decorator


# ---------------- SESSION TIMEOUT ----------------

SESSION_TIMEOUT = 900  # 15 min

def session_timeout(view_func):
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        current_time = int(time.time())
        last_activity = request.session.get('last_activity')

        if last_activity:
            if current_time - last_activity > SESSION_TIMEOUT:
                logout(request)
                messages.warning(request, "Session expired. Please login again.")
                return redirect('login')

        request.session['last_activity'] = current_time
        return view_func(request, *args, **kwargs)

    return wrapper