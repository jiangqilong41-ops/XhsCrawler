# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_user_management_routes.py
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

from fastapi.testclient import TestClient

from api.auth.db import User, open_session
from api.auth.password import hash_password
from tests.test_webui_auth import _login, auth_app


def _login_as(
    client: TestClient,
    username: str,
    password: str,
    *,
    device_id: str,
) -> str:
    response = client.post(
        "/api/login/token",
        data={
            "username": username,
            "password": password,
            "grant_type": "password",
            "scope": "",
        },
        headers={"X-Device-Id": device_id},
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_admin_can_create_user_and_generated_account_key(auth_app) -> None:
    with TestClient(auth_app) as client:
        admin_token = _login(client)

        create_response = client.post(
            "/api/user-management/users",
            headers=_auth_headers(admin_token),
            json={
                "username": "user-create-1",
                "password": "user123456",
                "name": "创建用户",
                "company_name": "MediaCrawler",
                "contact_phone": "13800000001",
                "permission": "普通用户",
                "team": "团队A",
                "region": ["all"],
            },
        )
        assert create_response.status_code == 201, create_response.text
        payload = create_response.json()

        assert payload["username"] == "user-create-1"
        assert payload["account_key"]
        assert len(payload["account_key"]) == 16

        list_response = client.get(
            "/api/user-management/users",
            headers=_auth_headers(admin_token),
        )
        assert list_response.status_code == 200
        usernames = {item["username"] for item in list_response.json()}
        assert "user-create-1" in usernames


def test_manager_only_sees_same_team_users(auth_app) -> None:
    with open_session() as db:
        db.add_all(
            [
                User(
                    username="manager-a",
                    password=hash_password("manager123456"),
                    name="经理A",
                    permission="经理",
                    team="团队A",
                    region=["all"],
                ),
                User(
                    username="user-a",
                    password=hash_password("user123456"),
                    name="用户A",
                    permission="普通用户",
                    team="团队A",
                    region=["all"],
                ),
                User(
                    username="user-b",
                    password=hash_password("user123456"),
                    name="用户B",
                    permission="普通用户",
                    team="团队B",
                    region=["all"],
                ),
            ]
        )
        db.commit()

    with TestClient(auth_app) as client:
        manager_token = _login_as(
            client,
            "manager-a",
            "manager123456",
            device_id="manager-a-device",
        )

        response = client.get(
            "/api/user-management/users",
            headers=_auth_headers(manager_token),
        )
        assert response.status_code == 200, response.text

        usernames = {item["username"] for item in response.json()}
        assert "manager-a" in usernames
        assert "user-a" in usernames
        assert "user-b" not in usernames
        assert "admin" not in usernames


def test_admin_can_delete_user(auth_app) -> None:
    with open_session() as db:
        user = User(
            username="delete-target",
            password=hash_password("user123456"),
            name="删除目标",
            permission="普通用户",
            team="团队A",
            region=["all"],
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        user_id = user.id

    with TestClient(auth_app) as client:
        admin_token = _login(client)
        response = client.delete(
            f"/api/user-management/users/{user_id}",
            headers=_auth_headers(admin_token),
        )
        assert response.status_code == 200, response.text

    with open_session() as db:
        deleted_user = db.query(User).filter(User.id == user_id).first()
    assert deleted_user is None


def test_manager_can_change_own_password_and_get_new_token(auth_app) -> None:
    with open_session() as db:
        manager = User(
            username="manager-self",
            password=hash_password("manager123456"),
            name="自改密经理",
            permission="经理",
            team="团队A",
            region=["all"],
        )
        db.add(manager)
        db.commit()
        db.refresh(manager)
        manager_id = manager.id

    with TestClient(auth_app) as client:
        old_token = _login_as(
            client,
            "manager-self",
            "manager123456",
            device_id="manager-self-device",
        )
        old_headers = _auth_headers(old_token)

        response = client.put(
            f"/api/user-management/users/{manager_id}/password",
            headers=old_headers,
            json={
                "new_password": "manager654321",
                "connection_id": "tab-1",
            },
        )
        assert response.status_code == 200, response.text
        new_token = response.json()["access_token"]

        old_me = client.get("/api/login/me", headers=old_headers)
        assert old_me.status_code == 401

        new_me = client.get("/api/login/me", headers=_auth_headers(new_token))
        assert new_me.status_code == 200
        assert new_me.json()["username"] == "manager-self"
