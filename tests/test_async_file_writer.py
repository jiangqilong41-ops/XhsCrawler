# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_async_file_writer.py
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

import csv
import json
from pathlib import Path

import pytest

from tools.async_file_writer import AsyncFileWriter


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("file_type", "writer_method", "file_name"),
    [
        ("csv", "write_to_csv", "detail_contents_2026-03-23.csv"),
        ("jsonl", "write_to_jsonl", "detail_contents_2026-03-23.jsonl"),
        ("json", "write_single_item_to_json", "detail_contents_2026-03-23.json"),
    ],
)
async def test_async_file_writer_deduplicates_same_content_across_repeated_writes(
    tmp_path,
    monkeypatch,
    file_type,
    writer_method,
    file_name,
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("tools.async_file_writer.utils.get_current_date", lambda: "2026-03-23")

    writer = AsyncFileWriter(platform="xhs", crawler_type="detail")
    item = {
        "note_id": "note-1",
        "title": "测试标题",
        "content": "测试内容",
    }

    await getattr(writer, writer_method)(item=item, item_type="contents")
    await getattr(writer, writer_method)(item=item, item_type="contents")

    output_file = Path(tmp_path) / "data" / "xhs" / file_type / file_name
    assert output_file.exists()

    if file_type == "csv":
        with output_file.open("r", encoding="utf-8-sig", newline="") as file:
            rows = list(csv.DictReader(file))
        assert len(rows) == 1
        assert rows[0]["note_id"] == "note-1"
        return

    if file_type == "jsonl":
        lines = output_file.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 1
        assert json.loads(lines[0])["note_id"] == "note-1"
        return

    data = json.loads(output_file.read_text(encoding="utf-8"))
    assert len(data) == 1
    assert data[0]["note_id"] == "note-1"
