from collections.abc import Coroutine, Mapping
from typing import TYPE_CHECKING, Any, Self

import httpx2
from authlib.common._typing import URLObject
from authlib.integrations.base_client import BaseApp, FrameworkIntegration, OAuthError
from authlib.integrations.base_client.async_app import (
    AsyncOAuth1Mixin,
    AsyncOAuth2Mixin,
)
from authlib.integrations.base_client.async_openid import AsyncOpenIDMixin
from authlib.integrations.httpx_client import AsyncOAuth1Client, AsyncOAuth2Client
from authlib.oauth2.rfc6749 import OAuth2Token
from litestar import Request
from litestar.datastructures import URL
from litestar.response import Redirect as RedirectResponse

type AsyncOAuthMixin = AsyncOAuth1Mixin | AsyncOAuth2Mixin


class LitestarAppMixin:
    if TYPE_CHECKING:
        # The OAuth mixins provide them.
        name: str | None
        framework: FrameworkIntegration

        async def create_authorization_url(
            self, redirect_uri: str | URLObject | None = None, **kwargs: object
        ) -> dict[str, Any]: ...

    async def save_authorize_data(
        self,
        request: Request,
        state: str | None = None,
        **kwargs: object,
    ) -> None:
        if state:
            kwargs.pop("url", None)
            kwargs["flow"] = "authorize"
            await self.framework.set_state_data(request.session, state, kwargs)
        else:
            raise RuntimeError("Missing state value")

    async def authorize_redirect(
        self: Self & AsyncOAuthMixin,
        request: Request,
        redirect_uri: str | URL | None = None,
        **kwargs: object,
    ) -> RedirectResponse:
        if isinstance(redirect_uri, URL):
            redirect_uri = str(redirect_uri)
        rv = await self.create_authorization_url(redirect_uri, **kwargs)
        await self.save_authorize_data(request, redirect_uri=redirect_uri, **rv)
        return RedirectResponse(rv["url"], status_code=302)


class LitestarOAuth1App(
    LitestarAppMixin,
    AsyncOAuth1Mixin[httpx2.Response],
    BaseApp[Coroutine[Any, Any, httpx2.Response]],
):
    client_cls = AsyncOAuth1Client

    async def authorize_access_token(
        self, request: Request, **kwargs: object
    ) -> dict[str, Any]:
        params = dict(request.query_params)
        state = params.get("oauth_token")
        if not state:
            raise OAuthError(description='Missing "oauth_token" parameter')

        data = await self.framework.get_state_data(request.session, state)
        if not data:
            raise OAuthError(description='Missing "request_token" in temporary data')

        params["request_token"] = data["request_token"]
        params.update(kwargs)
        await self.framework.clear_state_data(request.session, state)
        return await self.fetch_access_token(**params)


class LitestarOAuth2App(
    LitestarAppMixin,
    AsyncOAuth2Mixin[httpx2.Response],
    AsyncOpenIDMixin,
    BaseApp[Coroutine[Any, Any, httpx2.Response]],
):
    client_cls = AsyncOAuth2Client

    async def logout_redirect(
        self,
        request: Request,
        post_logout_redirect_uri: str | None = None,
        id_token_hint: str | None = None,
        **kwargs: Any,  # noqa: ANN401
    ) -> RedirectResponse:
        if post_logout_redirect_uri and isinstance(post_logout_redirect_uri, URL):
            post_logout_redirect_uri = str(post_logout_redirect_uri)
        result = await self.create_logout_url(
            post_logout_redirect_uri=post_logout_redirect_uri,
            id_token_hint=id_token_hint,
            **kwargs,
        )
        if result.get("state"):
            await self.framework.set_state_data(
                request.session,
                result["state"],
                {
                    "flow": "logout",
                    "post_logout_redirect_uri": post_logout_redirect_uri,
                },
            )
        return RedirectResponse(result["url"], status_code=302)

    async def validate_logout_response(self, request: Request) -> dict[str, Any]:
        state = request.query_params.get("state")
        if not state:
            raise OAuthError(description='Missing "state" parameter')

        state_data = await self.framework.get_state_data(request.session, state)
        if not state_data or state_data.get("flow") != "logout":
            raise OAuthError(description='Invalid "state" parameter')

        await self.framework.clear_state_data(request.session, state)
        state_data.pop("flow")
        return state_data

    async def authorize_access_token(
        self,
        request: Request,
        **kwargs: Any,  # noqa: ANN401
    ) -> OAuth2Token:
        data: Mapping[str, Any]
        if request.scope.get("method", "GET") == "GET":
            data = request.query_params
        else:
            data = dict(await request.form())

        error = data.get("error")
        if error:
            description = data.get("error_description")
            uri = data.get("error_uri")
            raise OAuthError(error=error, description=description, uri=uri)

        params = {"code": data.get("code"), "state": data.get("state")}

        state_data = await self.framework.get_state_data(
            request.session, params.get("state")
        )
        params = self._format_state_params(state_data, params)
        await self.framework.clear_state_data(request.session, params.get("state"))

        claims_options = kwargs.pop("claims_options", None)
        claims_cls = kwargs.pop("claims_cls", None)
        leeway = kwargs.pop("leeway", 120)
        token = await self.fetch_access_token(**params, **kwargs)

        if "id_token" in token and "nonce" in state_data:
            userinfo = await self.parse_id_token(
                token,
                nonce=state_data["nonce"],
                claims_options=claims_options,
                claims_cls=claims_cls,
                leeway=leeway,
            )
            token["userinfo"] = userinfo
        return token
