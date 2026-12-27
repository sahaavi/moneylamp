"""Who may sign up: the first person on a new install, then only people with an invite link.

When others can reach the app, the first person needs a link too. It stands in the server's log.
"""

import hashlib
import secrets
import time
from datetime import timedelta

from allauth.account.authentication import get_authentication_records
from django.conf import settings
from django.db import connection
from django.http import HttpRequest
from django.utils import timezone

from moneylamp.people.models import Invite, User
from moneylamp.problems import Problem

INVITE_LIFETIME = timedelta(days=7)
SESSION_KEY = "invite"
SIGN_UP_LOCK = 7101


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_invite(user: User | None) -> tuple[Invite, str]:
    """The link is shown once. Afterwards only its hash is known."""
    token = secrets.token_urlsafe(32)
    expires_at = timezone.now() + INVITE_LIFETIME
    invite = Invite.objects.create(created_by=user, token_hash=_hash(token), expires_at=expires_at)
    return invite, f"{settings.APP_URL}/join#invite={token}"


def first_link() -> str:
    """Where the first person signs up. An app that others can reach asks for a secret link."""
    if settings.ON_THIS_COMPUTER:
        return settings.APP_URL
    Invite.objects.filter(created_by=None).delete()
    return create_invite(None)[1]


def _open_invites():
    return Invite.objects.filter(used_by=None, expires_at__gt=timezone.now())


def accept_invite(request: HttpRequest, token: str) -> None:
    """Remember a valid link in this browser until the person has signed up or in."""
    if not _open_invites().filter(token_hash=_hash(token)).exists():
        raise Problem("This invite link was used or has expired. Ask for a new one.", field="token")
    request.session[SESSION_KEY] = _hash(token)
    if request.user.is_authenticated:
        use_invite(request, request.user)


def can_sign_up(request: HttpRequest) -> bool:
    if settings.ON_THIS_COMPUTER and not User.objects.exists():
        return True
    invite = request.session.get(SESSION_KEY)
    return bool(invite) and _open_invites().filter(token_hash=invite).exists()


def lock_sign_up() -> None:
    """Two people cannot both be first, and one link cannot be used twice."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [SIGN_UP_LOCK])


def use_invite(request: HttpRequest, user: User) -> None:
    if invite := request.session.pop(SESSION_KEY, None):
        open_invites = _open_invites().exclude(created_by=user)
        open_invites.filter(token_hash=invite).update(used_by=user)


def check_recent_sign_in(request: HttpRequest) -> None:
    """A browser left open for days is not enough to hand out access to the book."""
    records = get_authentication_records(request, request.user)
    signed_up = request.user.date_joined.timestamp()  # signing up leaves no record of its own
    last = max([signed_up, *(record["at"] for record in records)])
    if time.time() - last > settings.ACCOUNT_REAUTHENTICATION_TIMEOUT:
        message = "Enter your password again first."
        raise Problem(message, code="sign_in_again", status=401)
