# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/api/auth/jwt_helper.py
# GitHub: https://github.com/NanmiCoder
# Licensed under NON-COMMERCIAL LEARNING LICENSE 1.1
#
# 声明：本代码仅供学习和研究目的使用。使用者应遵守以下原则：
# 1. 不得用于任何商业用途。
# 2. 使用时应遵守目标平台的使用条款和robots.txt规则。
# 3. 不得进行大规模爬取或对平台造成运营干扰。
# 4. 应合理控制请求频率，避免给目标平台带来不必要的负担。
# 5. 不得用于任何非法或不当的用途。
#
# 详细许可条款请参阅项目根目录下的LICENSE文件。
# 使用本代码即表示您同意遵守上述原则和LICENSE中的所有条款。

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
