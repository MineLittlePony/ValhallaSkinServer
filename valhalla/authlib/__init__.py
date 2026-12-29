"""Authlib integration for Litestar.

Mostly copied from authlib.integrations.starlette_client
"""

from collections.abc import Callable
from typing import Any

from authlib.integrations.base_client import BaseOAuth, OAuthError

from .apps import LitestarOAuth1App, LitestarOAuth2App
from .integration import LitestarIntegration


class OAuth(BaseOAuth):
    oauth1_client_cls = LitestarOAuth1App
    oauth2_client_cls = LitestarOAuth2App
    framework_integration_cls = LitestarIntegration

    def __init__(
        self,
        config: Any = None,  # noqa: ANN401
        cache: Any = None,  # noqa: ANN401
        fetch_token: Callable[..., Any] | None = None,
        update_token: Callable[..., Any] | None = None,
    ) -> None:
        super().__init__(
            cache=cache, fetch_token=fetch_token, update_token=update_token
        )
        self.config = config


__all__ = [
    "OAuth",
    "OAuthError",
    "StarletteIntegration",
    "StarletteOAuth1App",
    "StarletteOAuth2App",
]
