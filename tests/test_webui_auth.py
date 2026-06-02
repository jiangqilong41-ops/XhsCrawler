# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_webui_auth.py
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

import importlib
import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


def _build_login_form(password: str) -> dict[str, str]:
    return {
        "username": "admin",
        "password": password,
        "grant_type": "password",
        "scope": "",
    }


def _login_response(client: TestClient, password: str = "admin123456"):
    response = client.post(
        "/api/login/token",
        data=_build_login_form(password),
        headers={"X-Device-Id": "test-device-1"},
    )
    assert response.status_code == 200, response.text
    return response


def _login(client: TestClient, password: str = "admin123456") -> str:
    response = _login_response(client, password)
    return response.json()["access_token"]


@pytest.fixture
def auth_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "sqlite_tables.db"

    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-for-webui-auth-1234567890")
    monkeypatch.setenv("SQLITE_DB_PATH", str(db_path))
    monkeypatch.setenv("WEBUI_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("WEBUI_ADMIN_PASSWORD", "admin123456")
    monkeypatch.setenv("WEBUI_ADMIN_NAME", "测试管理员")

    from api.auth.db import init_auth_database, reset_auth_db_cache
    from api.auth.limiter import login_limiter
    from api.auth.service import reset_auth_runtime_state
    from api.auth.session_manager import session_manager
    from api.auth.settings import clear_auth_settings_cache
    from api.services import crawler_manager

    clear_auth_settings_cache()
    reset_auth_db_cache()
    reset_auth_runtime_state()
    login_limiter.reset()
    session_manager.reset()
    crawler_manager.logs.clear()

    sys.modules.pop("api.main", None)
    api_main = importlib.import_module("api.main")
    init_auth_database()
    yield api_main.app

    clear_auth_settings_cache()
    reset_auth_db_cache()
    reset_auth_runtime_state()
    login_limiter.reset()
    session_manager.reset()
    crawler_manager.logs.clear()
    sys.modules.pop("api.main", None)


def test_auth_bootstrap_admin_created_once(auth_app) -> None:
    with TestClient(auth_app):
        pass

    from api.auth.db import User, init_auth_database, open_session

    init_auth_database()
    with open_session() as db:
        users = db.query(User).all()

    assert len(users) == 1
    assert users[0].username == "admin"
    assert users[0].name == "测试管理员"


def test_webui_pages_and_html_alias(auth_app) -> None:
    with TestClient(auth_app) as client:
        login_page = client.get("/login")
        assert login_page.status_code == 200
        assert "登录企业数据平台" in login_page.text
        assert "企业数据平台 - 登录" in login_page.text
        assert "登录后进入采集控制台、数据看板与用户管理。" not in login_page.text
        login_page_alias = client.get("/login.html")
        assert login_page_alias.status_code == 200
        assert "登录企业数据平台" in login_page_alias.text

        index_page = client.get("/")
        assert index_page.status_code == 200
        assert "小红书数据 - 数据看板" in index_page.text
        assert "小红书数据" in index_page.text
        assert "小红书笔记与评论数据看板" in index_page.text
        index_page_alias = client.get("/index.html")
        assert index_page_alias.status_code == 200
        assert "小红书数据 - 数据看板" in index_page_alias.text

        media_crawle_page = client.get("/MediaCrawle")
        assert media_crawle_page.status_code == 200
        assert "window.location.replace('/login')" in media_crawle_page.text
        assert "企业数据平台 - 采集控制台" in media_crawle_page.text
        media_crawle_page_alias = client.get("/MediaCrawle.html")
        assert media_crawle_page_alias.status_code == 200
        assert "window.location.replace('/login')" in media_crawle_page_alias.text

        prompt_page = client.get("/prompt-optimizer")
        assert prompt_page.status_code == 404

        user_management_page = client.get("/user-management")
        assert user_management_page.status_code == 200
        assert "企业数据平台 - 用户管理" in user_management_page.text
        assert "用户管理</h1>" not in user_management_page.text
        assert "MediaCrawler 用户、权限与团队信息管理" not in user_management_page.text
        user_management_page_alias = client.get("/user-management.html")
        assert user_management_page_alias.status_code == 200
        assert "企业数据平台 - 用户管理" in user_management_page_alias.text

        header_js = client.get("/html/js/Header.js")
        assert header_js.status_code == 200
        assert "user-management" in header_js.text
        assert "prompt-optimizer" not in header_js.text


def test_webui_pages_include_csp_and_local_sri(auth_app) -> None:
    with TestClient(auth_app) as client:
        login_page = client.get("/login")
        assert login_page.status_code == 200
        login_csp = login_page.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in login_csp
        assert "object-src 'none'" in login_csp
        assert re.search(
            r'<script[^>]+src="/html/js/toast-plugin\.js\?v=20231224"[^>]+integrity="sha384-',
            login_page.text,
        )
        login_page_alias = client.get("/login.html")
        assert login_page_alias.status_code == 200
        assert "content-security-policy" in login_page_alias.headers

        index_page = client.get("/")
        assert index_page.status_code == 200
        index_csp = index_page.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in index_csp
        assert "object-src 'none'" in index_csp
        assert re.search(
            r'<script[^>]+src="/html/js/Header\.js[^"]*"[^>]+integrity="sha384-',
            index_page.text,
        )
        assert re.search(
            r'<script[^>]+src="/html/js/toast-plugin\.js\?v=20231224"[^>]+integrity="sha384-',
            index_page.text,
        )
        media_crawle_page_alias = client.get("/MediaCrawle.html")
        assert media_crawle_page_alias.status_code == 200
        assert "content-security-policy" in media_crawle_page_alias.headers


def test_login_profile_change_password_logout_and_prompt_placeholder(auth_app) -> None:
    with TestClient(auth_app) as client:
        wrong_password = client.post(
            "/api/login/token",
            data=_build_login_form("bad-password"),
            headers={"X-Device-Id": "test-device-1"},
        )
        assert wrong_password.status_code == 401

        login_response = _login_response(client)
        token = login_response.json()["access_token"]
        assert token
        assert "HttpOnly" in login_response.headers["set-cookie"]

        old_cookie = client.cookies.get("mc_access_token")
        assert old_cookie

        me_response = client.get("/api/login/me")
        assert me_response.status_code == 200
        assert me_response.json()["username"] == "admin"

        user_info_response = client.get("/api/header/user-info")
        assert user_info_response.status_code == 200
        assert user_info_response.json()["permission"] == "管理员"

        profile_response = client.put(
            "/api/header/profile",
            json={
                "name": "新管理员",
                "company_name": "MediaCrawler Labs",
                "contact_phone": "13800000000",
                "account_key": "mc-admin",
            },
        )
        assert profile_response.status_code == 200
        assert profile_response.json()["name"] == "新管理员"
        assert profile_response.json()["account_key"] == "mc-admin"

        prompt_response = client.post(
            "/api/prompt-optimizer/optimize",
            json={
                "prompt": "帮我优化这个提示词",
                "goal": "提升输出结构稳定性",
                "constraints": "必须输出中文",
                "mode": "rewrite",
            },
        )
        assert prompt_response.status_code == 200
        assert prompt_response.json()["status"] == "pending_integration"
        assert prompt_response.json()["prompt"] == "帮我优化这个提示词"

        password_response = client.post(
            "/api/header/change-password",
            json={
                "current_password": "admin123456",
                "new_password": "admin654321",
                "confirm_password": "admin654321",
                "connection_id": "tab-1",
            },
        )
        assert password_response.status_code == 200
        new_token = password_response.json()["access_token"]
        assert new_token

        new_cookie = client.cookies.get("mc_access_token")
        assert new_cookie
        assert new_cookie != old_cookie

        with TestClient(auth_app) as stale_client:
            stale_client.cookies.set("mc_access_token", old_cookie)
            old_cookie_response = stale_client.get("/api/header/user-info")
            assert old_cookie_response.status_code == 401

        new_token_response = client.get("/api/header/user-info")
        assert new_token_response.status_code == 200
        assert new_token_response.json()["name"] == "新管理员"

        logout_response = client.post("/api/login/logout")
        assert logout_response.status_code == 200

        after_logout_response = client.get("/api/login/me")
        assert after_logout_response.status_code == 401


def test_websocket_requires_token_and_accepts_authenticated_connection(auth_app) -> None:
    with TestClient(auth_app) as client:
        with pytest.raises(WebSocketDisconnect) as exc_info:
            with client.websocket_connect("/api/ws/logs") as websocket:
                websocket.receive_text()

        assert exc_info.value.code == 1008

        _login_response(client)
        with client.websocket_connect("/api/ws/logs") as websocket:
            websocket.send_text("ping")
            received = ""
            for _ in range(5):
                received = websocket.receive_text()
                if received == "pong":
                    break

        assert received == "pong"


def test_login_accepts_legacy_plaintext_password_and_upgrades_hash(auth_app) -> None:
    from api.auth.db import User, open_session

    with open_session() as db:
        db.add(
            User(
                username="legacy-user",
                password="legacy123",
                name="旧用户",
                permission="经理",
                team="团队1",
                region=["all"],
            )
        )
        db.commit()

    with TestClient(auth_app) as client:
        response = client.post(
            "/api/login/token",
            data={
                "username": "legacy-user",
                "password": "legacy123",
                "grant_type": "password",
                "scope": "",
            },
            headers={"X-Device-Id": "legacy-device-1"},
        )
        assert response.status_code == 200, response.text

    with open_session() as db:
        legacy_user = db.query(User).filter(User.username == "legacy-user").first()

    assert legacy_user is not None
    assert legacy_user.password != "legacy123"
    assert legacy_user.password.startswith("$pbkdf2-sha256$")
