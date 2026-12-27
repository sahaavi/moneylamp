from django.http import HttpRequest
from django.middleware.csrf import get_token
from ninja import Router, Schema
from ninja.security import APIKeyCookie

from moneylamp import backup
from moneylamp.book import groups
from moneylamp.book.api import book_of
from moneylamp.book.models import Book
from moneylamp.book.setup import change_book, create_book, currency_locked
from moneylamp.people import services
from moneylamp.people.models import User

router = Router()


class CsrfOnly(APIKeyCookie):
    """For the two calls that work before sign-in. Still refuses requests from other sites."""

    def authenticate(self, request: HttpRequest, key: str | None) -> bool:
        return True


class SetupInput(Schema):
    name: str
    home_currency: str
    time_zone: str


class InviteInput(Schema):
    token: str


class JoinInput(Schema):
    rate: str | None = None


def book_summary(book: Book) -> dict:
    return {
        "name": book.name,
        "home_currency": book.home_currency,
        "time_zone": book.time_zone,
        "currency_locked": currency_locked(book),
    }


@router.get("me", auth=None)
def me(request: HttpRequest):
    """The first call of the web app: who is here, and what should they see?"""
    get_token(request)
    if not request.user.is_authenticated:
        can_sign_up = services.can_sign_up(request)
        is_new = not User.objects.exists()
        return {
            "signed_in": False,
            "can_sign_up": can_sign_up,
            "invited": can_sign_up and not is_new,
            "needs_link": is_new and not can_sign_up,
        }
    services.use_invite(request, request.user)
    book = Book.objects.filter(user=request.user).first()
    place = groups.invitation(request.user)
    return {
        "signed_in": True,
        "email": request.user.email,
        "book": book_summary(book) if book else None,
        "last_backup": backup.last_day(),
        "invitation": place
        and {
            "group": place.group.name,
            "currency": place.group.currency,
            "from": place.invite.created_by.book.name,
        },
    }


@router.post("setup")
def setup(request: HttpRequest, data: SetupInput):
    return book_summary(create_book(request.user, **data.dict()))


@router.put("book")
def save_book(request: HttpRequest, data: SetupInput):
    return book_summary(change_book(book_of(request), **data.dict()))


@router.post("groups/{int:group_id}/people/{int:person_id}/invite")
def invite_person(request: HttpRequest, group_id: int, person_id: int):
    """The link also lets someone new sign up here, so it takes a recent sign-in."""
    services.check_recent_sign_in(request)
    account = groups.find_group(book_of(request), group_id)
    invite, link = services.create_invite(request.user)
    groups.invite_person(account, person_id, invite)
    return {"link": link}


@router.post("invites/accept", auth=CsrfOnly(csrf=True))
def accept_invite(request: HttpRequest, data: InviteInput):
    services.accept_invite(request, data.token)
    return {"can_sign_up": True}


@router.post("groups/join")
def join_group(request: HttpRequest, data: JoinInput):
    return {"id": groups.join(book_of(request), data.rate).pk}


@router.post("groups/decline")
def decline_group(request: HttpRequest):
    groups.decline(request.user)
    return {"declined": True}
