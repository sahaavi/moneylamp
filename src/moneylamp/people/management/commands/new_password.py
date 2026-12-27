"""For somebody who is locked out. Only who runs the server can do this."""

import secrets

from allauth.mfa.models import Authenticator
from allauth.usersessions.models import UserSession
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from moneylamp.book.models import Agent
from moneylamp.people.models import User


class Command(BaseCommand):
    help = "Give somebody a new password. Removes passkeys, codes and agents, and signs out everywhere."

    def add_arguments(self, parser):
        parser.add_argument("email")

    @transaction.atomic
    def handle(self, *args, email: str, **options):
        user = User.objects.filter(email__iexact=email).first()
        if user is None:
            raise CommandError(f"Nobody signs in with {email}.")
        password = secrets.token_urlsafe(12)
        user.set_password(password)
        user.save(update_fields=["password"])
        Authenticator.objects.filter(user=user).delete()
        for session in UserSession.objects.filter(user=user):
            session.end()
        agents = Agent.objects.filter(book__user=user, removed_at=None)
        agents.update(removed_at=timezone.now())
        self.stdout.write(f"New password for {user.email}: {password}")
