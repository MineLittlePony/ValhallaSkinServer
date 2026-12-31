from typing import Any, override

from litestar import Request
from litestar.openapi.plugins import JsonRenderPlugin, OpenAPIRenderPlugin


class ServerPrefixedOpenAPIMixin(OpenAPIRenderPlugin):
    """Custom openapi renderer which removes the server prefix from all paths"""

    @override
    def render(self, request: Request, openapi_schema: dict[str, Any]) -> bytes:
        match openapi_schema:
            case {
                "servers": [
                    {"url": str(url)},
                ]
            } if url.startswith("/"):
                openapi_schema = {
                    **openapi_schema,
                    "paths": {
                        p.removeprefix(url): e
                        for p, e in openapi_schema["paths"].items()
                    },
                }

        return super().render(request, openapi_schema)


class JsonPrefixedRenderPlugin(ServerPrefixedOpenAPIMixin, JsonRenderPlugin):
    pass
