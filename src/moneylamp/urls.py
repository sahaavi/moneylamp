from django.urls import include, path, re_path

from moneylamp.agents.mcp import endpoint
from moneylamp.api import api
from moneylamp.web import app, health

urlpatterns = [
    path("api/health", health),
    path("api/", api.urls),
    path("mcp", endpoint),
    path("_allauth/", include("allauth.headless.urls")),
    re_path(r"^(?!(?:api|_allauth|assets|mcp)(?:/|$))(?P<route>.*)$", app),
]
