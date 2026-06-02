# -*- coding: utf-8 -*-
# Copyright (c) 2025 relakkes@gmail.com
#
# This file is part of MediaCrawler project.
# Repository: https://github.com/NanmiCoder/MediaCrawler/blob/main/tests/test_user_model.py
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

from sqlalchemy import JSON, DateTime, create_engine, inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from database.models import Base, User


def test_user_table_schema_matches_spec() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    inspector = inspect(engine)
    column_names = {column["name"] for column in inspector.get_columns("user")}

    assert column_names == {
        "id",
        "username",
        "password",
        "name",
        "permission",
        "team",
        "region",
        "password_updated_at",
        "last_login_at",
        "last_used_at",
        "company_name",
        "contact_phone",
        "account_key",
    }

    assert isinstance(User.__table__.c.region.type, JSON)
    assert isinstance(User.__table__.c.password_updated_at.type, DateTime)
    assert User.__table__.c.password_updated_at.type.timezone is True
    assert isinstance(User.__table__.c.last_login_at.type, DateTime)
    assert User.__table__.c.last_login_at.type.timezone is True
    assert isinstance(User.__table__.c.last_used_at.type, DateTime)
    assert User.__table__.c.last_used_at.type.timezone is True
    assert User.__table__.c.company_name.type.length == 255
    assert User.__table__.c.contact_phone.type.length == 32
    assert User.__table__.c.account_key.type.length == 16


def test_user_table_name_is_quoted_for_postgres() -> None:
    ddl = str(CreateTable(User.__table__).compile(dialect=postgresql.dialect()))

    assert 'CREATE TABLE "user"' in ddl
