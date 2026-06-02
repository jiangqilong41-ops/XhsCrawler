# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_xhs_routes.py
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

import os
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from database.models import Base, XhsNote, XhsNoteComment
from api.services import xhs_data_service
from api.auth.db import User, open_session
from api.auth.password import hash_password
from tests.test_webui_auth import _login_response, auth_app


def _seed_xhs_data(db_path: Path) -> None:
    engine = create_engine(f"sqlite:///{db_path}", future=True)
    Base.metadata.create_all(
        bind=engine,
        tables=[XhsNote.__table__, XhsNoteComment.__table__],
    )

    with Session(engine) as session:
        session.add_all(
            [
                XhsNote(
                    note_id="note-1",
                    user_id="user-1",
                    nickname="Alice",
                    avatar="https://img.example.com/note-avatar-1.jpg",
                    add_ts=1700200000000,
                    title="东京旅行清单",
                    desc="适合第一次去东京的人",
                    type="normal",
                    time=1700000000000,
                    liked_count="50",
                    collected_count="20",
                    comment_count="2",
                    share_count="5",
                    image_list='"https://img.example.com/cover-1.jpg,https://img.example.com/cover-1b.jpg"',
                    tag_list='"\\u65c5\\u884c,\\u4e1c\\u4eac"',
                    note_url="https://www.xiaohongshu.com/explore/note-1",
                    source_keyword="东京",
                    ip_location="上海",
                ),
                XhsNote(
                    note_id="note-2",
                    user_id="user-2",
                    nickname="Bob",
                    avatar="https://img.example.com/note-avatar-2.jpg",
                    add_ts=1700150000000,
                    title="新加坡夜景散步路线",
                    desc="滨海湾到鱼尾狮夜景",
                    type="video",
                    time=1700100000000,
                    liked_count="100",
                    collected_count="40",
                    comment_count="1",
                    share_count="30",
                    image_list='["https://img.example.com/cover-2.jpg","https://img.example.com/cover-2b.jpg"]',
                    tag_list='["夜景","新加坡"]',
                    note_url="https://www.xiaohongshu.com/explore/note-2",
                    source_keyword="新加坡",
                    ip_location="广东",
                ),
            ]
        )
        session.add_all(
            [
                XhsNoteComment(
                    comment_id="comment-1",
                    note_id="note-1",
                    user_id="commenter-1",
                    nickname="Tom",
                    avatar="https://img.example.com/avatar-1.jpg",
                    ip_location="河北",
                    content="这条路线很实用",
                    create_time=1700000001000,
                    like_count="8",
                    sub_comment_count=0,
                    parent_comment_id="",
                ),
                XhsNoteComment(
                    comment_id="comment-2",
                    note_id="note-1",
                    user_id="commenter-2",
                    nickname="Jerry",
                    avatar="https://img.example.com/avatar-2.jpg",
                    ip_location="上海",
                    content="收藏了，准备下周去",
                    create_time=1700000002000,
                    like_count="18",
                    sub_comment_count=1,
                    parent_comment_id="",
                ),
                XhsNoteComment(
                    comment_id="comment-3",
                    note_id="note-2",
                    user_id="commenter-3",
                    nickname="Mika",
                    avatar="https://img.example.com/avatar-3.jpg",
                    ip_location="广东",
                    content="夜景真的很漂亮",
                    create_time=1700100001000,
                    like_count="5",
                    sub_comment_count=0,
                    parent_comment_id="",
                ),
                XhsNoteComment(
                    comment_id="comment-4",
                    note_id="note-2",
                    user_id="commenter-4",
                    nickname="Nina",
                    avatar="https://img.example.com/avatar-4.jpg",
                    ip_location="新加坡",
                    content="我就是在新加坡看到这条评论的",
                    create_time=1700100002000,
                    like_count="3",
                    sub_comment_count=0,
                    parent_comment_id="comment-3",
                ),
            ]
        )
        session.commit()

    engine.dispose()


def _create_webui_user(
    *,
    username: str,
    password: str,
    permission: str = "普通用户",
    team: str = "默认团队",
    region: list[str] | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    with open_session() as session:
        session.add(
            User(
                username=username,
                password=hash_password(password),
                name=username,
                permission=permission,
                team=team,
                region=region or ["all"],
                last_login_at=now,
                last_used_at=now,
                password_updated_at=now,
            )
        )
        session.commit()


@pytest.mark.asyncio
async def test_xhs_data_service_prefers_configured_postgres_session_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, str] = {}

    class _FakeEngine:
        async def dispose(self) -> None:
            return None

    monkeypatch.setattr(xhs_data_service.config, "SAVE_DATA_OPTION", "postgres")
    monkeypatch.setenv("POSTGRES_DB_USER", "pg-user")
    monkeypatch.setenv("POSTGRES_DB_PWD", "pg-pass")
    monkeypatch.setenv("POSTGRES_DB_HOST", "db.example.com")
    monkeypatch.setenv("POSTGRES_DB_PORT", "5433")
    monkeypatch.setenv("POSTGRES_DB_NAME", "media_dashboard")
    monkeypatch.setattr(xhs_data_service, "_ENGINE", None)
    monkeypatch.setattr(xhs_data_service, "_ENGINE_KEY", None)
    monkeypatch.setattr(xhs_data_service, "_SESSION_FACTORY", None)

    def _fake_create_async_engine(url: str, echo: bool = False):
        captured["url"] = url
        return _FakeEngine()

    def _fake_async_sessionmaker(engine, **kwargs):
        return "factory"

    monkeypatch.setattr(xhs_data_service, "create_async_engine", _fake_create_async_engine)
    monkeypatch.setattr(xhs_data_service, "async_sessionmaker", _fake_async_sessionmaker)

    session_factory = await xhs_data_service._ensure_session_factory()

    assert session_factory == "factory"
    assert captured["url"] == "postgresql+asyncpg://pg-user:pg-pass@db.example.com:5433/media_dashboard"


def test_xhs_endpoints_require_authentication(auth_app) -> None:
    with TestClient(auth_app) as client:
        response = client.get("/api/xhs/summary")
        assert response.status_code == 401


def test_xhs_summary_matches_sqlite_data(auth_app) -> None:
    db_path = Path(os.environ["SQLITE_DB_PATH"])
    _seed_xhs_data(db_path)

    with TestClient(auth_app) as client:
        _login_response(client)
        response = client.get("/api/xhs/summary")

    assert response.status_code == 200, response.text
    payload = response.json()["data"]
    assert payload == {
        "total_notes": 2,
        "total_comments": 4,
        "total_likes": 150,
        "total_collects": 60,
        "total_shares": 35,
        "distinct_keywords": 2,
        "latest_publish_time": 1700100000000,
    }


def test_xhs_notes_support_sort_and_filter(auth_app) -> None:
    db_path = Path(os.environ["SQLITE_DB_PATH"])
    _seed_xhs_data(db_path)

    with TestClient(auth_app) as client:
        _login_response(client)

        response = client.get(
            "/api/xhs/notes",
            params={"sort": "likes", "page": 1, "page_size": 12},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["total"] == 2
        assert payload["pages"] == 1
        assert payload["page"] == 1
        assert payload["page_size"] == 12
        assert payload["data"][0]["note_id"] == "note-2"
        assert payload["data"][0]["avatar"] == "https://img.example.com/note-avatar-2.jpg"
        assert payload["data"][0]["liked_count"] == 100
        assert payload["data"][0]["local_comment_count"] == 2
        assert (
            payload["data"][0]["author_profile_url"]
            == "https://www.xiaohongshu.com/user/profile/user-2"
        )
        assert payload["data"][0]["cover_image"] == "https://img.example.com/cover-2.jpg"
        assert payload["data"][0]["tags"] == ["夜景", "新加坡"]
        assert payload["data"][1]["local_comment_count"] == 2
        assert payload["data"][1]["cover_image"] == "https://img.example.com/cover-1.jpg"
        assert payload["data"][1]["tags"] == ["旅行", "东京"]

        captured_response = client.get(
            "/api/xhs/notes",
            params={"sort": "captured", "page": 1, "page_size": 12},
        )
        assert captured_response.status_code == 200, captured_response.text
        captured_payload = captured_response.json()
        assert [item["note_id"] for item in captured_payload["data"]] == ["note-1", "note-2"]

        filtered_response = client.get(
            "/api/xhs/notes",
            params={"keyword": "夜景", "type": "video", "sort": "latest"},
        )
        assert filtered_response.status_code == 200, filtered_response.text
        filtered_payload = filtered_response.json()
        assert filtered_payload["total"] == 1
        assert filtered_payload["data"][0]["note_id"] == "note-2"
        assert filtered_payload["data"][0]["source_keyword"] == "新加坡"

        region_filtered_response = client.get(
            "/api/xhs/notes",
            params={"region": "新加坡", "sort": "latest"},
        )
        assert region_filtered_response.status_code == 200, region_filtered_response.text
        region_filtered_payload = region_filtered_response.json()
        assert region_filtered_payload["total"] == 1
        assert region_filtered_payload["data"][0]["note_id"] == "note-2"


def test_xhs_regions_lists_all_distinct_author_and_comment_regions(auth_app) -> None:
    db_path = Path(os.environ["SQLITE_DB_PATH"])
    _seed_xhs_data(db_path)

    with TestClient(auth_app) as client:
        _login_response(client)

        response = client.get("/api/xhs/regions")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert set(payload["data"]) == {"上海", "广东", "河北", "新加坡"}
    assert len(payload["data"]) == 4
    assert len(payload["data"]) == len(set(payload["data"]))


def test_xhs_regions_and_notes_respect_current_user_region_scope(auth_app) -> None:
    db_path = Path(os.environ["SQLITE_DB_PATH"])
    _seed_xhs_data(db_path)
    _create_webui_user(
        username="maonv",
        password="maonv123456",
        region=["新加坡"],
    )

    with TestClient(auth_app) as client:
        response = client.post(
            "/api/login/token",
            data={
                "username": "maonv",
                "password": "maonv123456",
                "grant_type": "password",
                "scope": "",
            },
            headers={"X-Device-Id": "test-device-maonv"},
        )
        assert response.status_code == 200, response.text

        regions_response = client.get("/api/xhs/regions")
        assert regions_response.status_code == 200, regions_response.text
        assert regions_response.json()["data"] == ["新加坡"]

        notes_response = client.get("/api/xhs/notes", params={"sort": "latest"})
        assert notes_response.status_code == 200, notes_response.text
        notes_payload = notes_response.json()
        assert notes_payload["total"] == 1
        assert [item["note_id"] for item in notes_payload["data"]] == ["note-2"]

        summary_response = client.get("/api/xhs/summary")
        assert summary_response.status_code == 200, summary_response.text
        assert summary_response.json()["data"] == {
            "total_notes": 1,
            "total_comments": 2,
            "total_likes": 100,
            "total_collects": 40,
            "total_shares": 30,
            "distinct_keywords": 1,
            "latest_publish_time": 1700100000000,
        }

        comments_response = client.get("/api/xhs/notes/note-2/comments")
        assert comments_response.status_code == 200, comments_response.text
        comments_payload = comments_response.json()
        assert comments_payload["regions"] == ["新加坡"]
        assert comments_payload["total"] == 2

        forbidden_region_response = client.get(
            "/api/xhs/notes",
            params={"region": "上海", "sort": "latest"},
        )
        assert forbidden_region_response.status_code == 200, forbidden_region_response.text
        forbidden_region_payload = forbidden_region_response.json()
        assert forbidden_region_payload["total"] == 0
        assert forbidden_region_payload["data"] == []

        forbidden_comment_region_response = client.get(
            "/api/xhs/notes/note-2/comments",
            params={"region": "广东"},
        )
        assert (
            forbidden_comment_region_response.status_code == 200
        ), forbidden_comment_region_response.text
        forbidden_comment_region_payload = forbidden_comment_region_response.json()
        assert forbidden_comment_region_payload["total"] == 0
        assert forbidden_comment_region_payload["data"] == []


def test_xhs_note_comments_are_scoped_and_paginated(auth_app) -> None:
    db_path = Path(os.environ["SQLITE_DB_PATH"])
    _seed_xhs_data(db_path)

    with TestClient(auth_app) as client:
        _login_response(client)

        response = client.get(
            "/api/xhs/notes/note-1/comments",
            params={"page": 1, "page_size": 1},
        )
        assert response.status_code == 200, response.text
        payload = response.json()
        assert payload["total"] == 2
        assert payload["pages"] == 2
        assert payload["page"] == 1
        assert payload["page_size"] == 1
        assert payload["data"][0]["comment_id"] == "comment-2"
        assert payload["data"][0]["avatar"] == "https://img.example.com/avatar-2.jpg"
        assert (
            payload["data"][0]["author_profile_url"]
            == "https://www.xiaohongshu.com/user/profile/commenter-2"
        )
        assert payload["data"][0]["ip_location"] == "上海"
        assert payload["data"][0]["like_count"] == 18

        empty_response = client.get("/api/xhs/notes/missing-note/comments")
        assert empty_response.status_code == 200, empty_response.text
        empty_payload = empty_response.json()
        assert empty_payload["total"] == 0
        assert empty_payload["data"] == []


def test_xhs_note_comments_support_region_filter_only_returns_matching_regions(auth_app) -> None:
    db_path = Path(os.environ["SQLITE_DB_PATH"])
    _seed_xhs_data(db_path)

    with TestClient(auth_app) as client:
        _login_response(client)

        response = client.get(
            "/api/xhs/notes/note-2/comments",
            params={"region": "新加坡"},
        )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 1
    assert payload["pages"] == 1
    assert payload["regions"] == ["广东", "新加坡"]
    assert [item["comment_id"] for item in payload["data"]] == ["comment-4"]
    assert payload["data"][0]["ip_location"] == "新加坡"
    assert payload["data"][0]["parent_comment_id"] == "comment-3"


def test_xhs_note_comment_regions_exclude_placeholder_values(auth_app) -> None:
    db_path = Path(os.environ["SQLITE_DB_PATH"])
    _seed_xhs_data(db_path)

    engine = create_engine(f"sqlite:///{db_path}", future=True)
    with Session(engine) as session:
        session.add(
            XhsNoteComment(
                comment_id="comment-placeholder-region",
                note_id="note-1",
                user_id="commenter-placeholder",
                nickname="Ghost",
                avatar="https://img.example.com/avatar-placeholder.jpg",
                ip_location="None",
                content="占位地区评论",
                create_time=1700000003000,
                like_count="0",
                sub_comment_count=0,
                parent_comment_id="",
            )
        )
        session.commit()
    engine.dispose()

    with TestClient(auth_app) as client:
        _login_response(client)
        response = client.get(
            "/api/xhs/notes/note-1/comments",
            params={"page": 1, "page_size": 20},
        )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert "None" not in payload["regions"]
    placeholder_comment = next(
        item for item in payload["data"] if item["comment_id"] == "comment-placeholder-region"
    )
    assert placeholder_comment["ip_location"] == ""
