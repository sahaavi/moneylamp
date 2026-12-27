"""The web app's API. Each area adds its own router."""

from django.http import HttpRequest
from ninja import NinjaAPI
from ninja.errors import ValidationError
from ninja.security import django_auth
from pydantic import ValidationError as InvalidData

from moneylamp.agents.api import router as agents_router
from moneylamp.book.api import router as book_router
from moneylamp.people.api import router as people_router
from moneylamp.problems import Problem

api = NinjaAPI(title="Moneylamp", version="1", auth=django_auth, docs_url=None, openapi_url=None)
api.add_router("", people_router)
api.add_router("", book_router)
api.add_router("", agents_router)


@api.exception_handler(Problem)
def problem(request: HttpRequest, error: Problem):
    return api.create_response(request, error.as_dict(), status=error.status)


def _invalid(request: HttpRequest, error: dict, path: tuple):
    message = "There is no such field." if error["type"] == "extra_forbidden" else error["msg"]
    field = ".".join(str(part) for part in path)
    return api.create_response(
        request, {"code": "invalid", "message": message, "field": field}, status=400
    )


@api.exception_handler(ValidationError)
def invalid_input(request: HttpRequest, error: ValidationError):
    first = error.errors[0]
    # A body is named after its parameter. A query is not, unless it is a whole model.
    skip = 2 if first["loc"][0] == "body" or len(first["loc"]) > 2 else 1
    return _invalid(request, first, first["loc"][skip:])


@api.exception_handler(InvalidData)
def invalid_data(request: HttpRequest, error: InvalidData):
    first = error.errors()[0]
    return _invalid(request, first, first["loc"])
