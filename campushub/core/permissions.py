"""Reusable authentication and role-based access control decorators."""

from functools import wraps
from flask import flash, redirect, session, url_for


def login_required(view):
    """Require an authenticated student session."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("student_id"):
            flash("Please log in to access this page.", "error")
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    """Require an authenticated admin session."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("auth.admin_login"))
        return view(*args, **kwargs)
    return wrapped
