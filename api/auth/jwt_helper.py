from __future__ import annotations

from typing import Any

import jwt as pyjwt
from jwt import InvalidTokenError


JWTError = InvalidTokenError


class _JWTAdapter:
    @staticmethod
    def encode(payload: dict[str, Any], key: str, algorithm: str) -> str:
        return pyjwt.encode(payload, key, algorithm=algorithm)

    @staticmethod
    def decode(
        token: str,
        key: str | None = None,
        algorithms: list[str] | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        decode_options = dict(options or {})
        if decode_options.get("verify_signature") is False:
            return pyjwt.decode(token, options=decode_options)
        return pyjwt.decode(
            token,
            key,
            algorithms=algorithms,
            options=decode_options or None,
        )

    @staticmethod
    def get_unverified_claims(token: str) -> dict[str, Any]:
        return pyjwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False},
        )


jwt = _JWTAdapter()
