# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_xhs_store.py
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

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import config
from database import db_session as db_session_module
from database.models import Base, XhsNote
from store import xhs as xhs_store


@pytest.mark.asyncio
async def test_update_xhs_note_refreshes_summary_fields_and_preserves_keyword(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    db_path = tmp_path / "xhs-store.sqlite"
    sync_engine = create_engine(f"sqlite:///{db_path}", future=True)
    Base.metadata.create_all(bind=sync_engine, tables=[XhsNote.__table__])

    with Session(sync_engine) as session:
        session.add(
            XhsNote(
                note_id="note-1",
                user_id="user-old",
                nickname="Old User",
                avatar="https://example.com/old-avatar.jpg",
                ip_location="Old City",
                add_ts=1,
                last_modify_ts=1,
                type="normal",
                title="Old Title",
                desc="Old Desc",
                video_url="",
                time=100,
                last_update_time=100,
                liked_count="1",
                collected_count="2",
                comment_count="3",
                share_count="4",
                image_list='["old-image"]',
                tag_list='["old-tag"]',
                note_url="https://www.xiaohongshu.com/explore/note-1?xsec_token=old-token&xsec_source=pc_search",
                source_keyword="kept-keyword",
                xsec_token="old-token",
            )
        )
        session.commit()

    monkeypatch.setattr(config, "SAVE_DATA_OPTION", "sqlite")
    monkeypatch.setitem(db_session_module.sqlite_db_config, "db_path", str(db_path))
    await db_session_module.dispose_engines()

    try:
        await xhs_store.update_xhs_note(
            {
                "note_id": "note-1",
                "type": "video",
                "title": "New Title",
                "desc": "New Desc",
                "video_url": "https://example.com/video.mp4",
                "time": 200,
                "last_update_time": 300,
                "user": {
                    "user_id": "user-new",
                    "nickname": "New User",
                    "avatar": "https://example.com/new-avatar.jpg",
                },
                "interact_info": {
                    "liked_count": 10,
                    "collected_count": 11,
                    "comment_count": 12,
                    "share_count": 13,
                },
                "ip_location": "New City",
                "image_list": [{"url_default": "https://example.com/image-1.jpg"}],
                "tag_list": [{"type": "topic", "name": "new-tag"}],
                "xsec_token": "new-token",
                "xsec_source": "pc_note",
            }
        )
    finally:
        await db_session_module.dispose_engines()

    with Session(sync_engine) as session:
        stored_note = session.query(XhsNote).filter_by(note_id="note-1").one()

    assert stored_note.title == "New Title"
    assert stored_note.desc == "New Desc"
    assert stored_note.nickname == "New User"
    assert stored_note.comment_count == "12"
    assert stored_note.ip_location == "New City"
    assert stored_note.note_url.endswith("xsec_token=new-token&xsec_source=pc_note")
    assert stored_note.xsec_token == "new-token"
    assert stored_note.source_keyword == "kept-keyword"

    sync_engine.dispose()
