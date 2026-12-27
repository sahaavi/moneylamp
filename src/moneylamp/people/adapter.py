import json

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core import context
from django.core.exceptions import PermissionDenied

from moneylamp.people import services
from moneylamp.people.models import User


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request) -> bool:
        return services.can_sign_up(request)

    def clean_password(self, password, user=None):
        """At sign-up allauth does not say whose password it is, so the email is read here."""
        if user is None:
            user = User(email=str(json.loads(context.request.body).get("email", "")))
        return super().clean_password(password, user)

    def save_user(self, request, user, form, commit=True):
        services.lock_sign_up()
        if not services.can_sign_up(request):
            raise PermissionDenied
        user = super().save_user(request, user, form, commit)
        services.use_invite(request, user)
        return user
