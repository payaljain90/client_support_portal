import time
from django.conf import settings
from django.shortcuts import redirect

from threading import local

_thread_locals = local()


def get_current_user():
    return getattr(_thread_locals, 'user', None)


class CurrentUserMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        _thread_locals.user = request.user  #store user globally

        response = self.get_response(request)

        return response

class AutoLogoutMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        if request.user.is_authenticated:
            current_time = int(time.time())
            last_activity = request.session.get('last_activity')

            if last_activity:
                elapsed = current_time - last_activity

                if elapsed > settings.SESSION_COOKIE_AGE:
                    from django.contrib.auth import logout
                    logout(request)
                    return redirect('login')

            request.session['last_activity'] = current_time

        return self.get_response(request)