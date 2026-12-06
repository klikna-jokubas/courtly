from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def admin_required(view_func):
    """
    FR-38 / NFR-26: only logged-in users with admin rights (is_staff)
    may open or change administration data.
    - not logged in -> login page
    - logged in without admin rights -> 403
    """

    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        if not request.user.is_staff:
            raise PermissionDenied(
                "You do not have permission to perform this administration action."
            )

        return view_func(request, *args, **kwargs)

    return wrapper
