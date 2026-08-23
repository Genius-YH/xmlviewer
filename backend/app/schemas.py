from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ServerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=21, ge=1, le=65535)
    username: str = ""
    password: str = ""
    use_tls: bool = False
    remote_dir: str = "/"
    active: bool = True


class ServerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    host: str | None = Field(default=None, min_length=1, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = None
    password: str | None = None
    use_tls: bool | None = None
    remote_dir: str | None = None
    active: bool | None = None


class ServerOut(BaseModel):
    """비밀번호는 응답에 절대 포함하지 않는다."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    host: str
    port: int
    username: str
    use_tls: bool
    remote_dir: str
    active: bool


class ConnectionTestResult(BaseModel):
    ok: bool
    message: str


class FileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    server_id: int
    remote_name: str
    size: int
    fetched_at: datetime


class TreeNode(BaseModel):
    tag: str
    attrs: dict[str, str]
    text: str | None
    xpath: str
    children: list["TreeNode"]


TreeNode.model_rebuild()


class MonitorCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    server_id: int
    xpath: str = Field(min_length=1)
    interval_seconds: int = Field(default=60, ge=1)
    enabled: bool = True


class MonitorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    xpath: str | None = Field(default=None, min_length=1)
    interval_seconds: int | None = Field(default=None, ge=1)
    enabled: bool | None = None


class MonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    server_id: int
    xpath: str
    interval_seconds: int
    enabled: bool
    last_value: str | None
    last_checked_at: datetime | None
    created_at: datetime


class ValueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    monitor_id: int
    value_text: str
    source_file: str
    collected_at: datetime


class SeriesPoint(BaseModel):
    t: datetime
    value: str


class MonitorSeries(BaseModel):
    id: int
    name: str
    xpath: str
    points: list[SeriesPoint]


class ServerSeriesBatch(BaseModel):
    monitors: list[MonitorSeries]


class CollectNowResult(BaseModel):
    value: str | None
