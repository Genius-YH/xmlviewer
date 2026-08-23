from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class FtpServer(Base):
    __tablename__ = "ftp_servers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    host: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(Integer, default=21)
    username: Mapped[str] = mapped_column(String(255), default="")
    password: Mapped[str] = mapped_column(String(255), default="")
    use_tls: Mapped[bool] = mapped_column(Boolean, default=False)
    remote_dir: Mapped[str] = mapped_column(String(500), default="/")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    files: Mapped[list["XmlFile"]] = relationship(
        back_populates="server", cascade="all, delete-orphan"
    )
    monitors: Mapped[list["MonitorItem"]] = relationship(
        back_populates="server", cascade="all, delete-orphan"
    )


class XmlFile(Base):
    __tablename__ = "xml_files"
    __table_args__ = (UniqueConstraint("server_id", "remote_name", name="uq_xmlfile_server_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    server_id: Mapped[int] = mapped_column(
        ForeignKey("ftp_servers.id", ondelete="CASCADE"), nullable=False
    )
    remote_name: Mapped[str] = mapped_column(String(500))
    local_path: Mapped[str] = mapped_column(String(1000))
    size: Mapped[int] = mapped_column(Integer, default=0)
    content_hash: Mapped[str] = mapped_column(String(64), default="")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    server: Mapped[FtpServer] = relationship(back_populates="files")


class MonitorItem(Base):
    __tablename__ = "monitor_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    server_id: Mapped[int] = mapped_column(
        ForeignKey("ftp_servers.id", ondelete="CASCADE"), nullable=False
    )
    xpath: Mapped[str] = mapped_column(Text, nullable=False)
    interval_seconds: Mapped[int] = mapped_column(Integer, default=60)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    server: Mapped[FtpServer] = relationship(back_populates="monitors")
    values: Mapped[list["CollectedValue"]] = relationship(
        back_populates="monitor", cascade="all, delete-orphan"
    )


class CollectedValue(Base):
    __tablename__ = "collected_values"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitor_items.id", ondelete="CASCADE"), nullable=False
    )
    value_text: Mapped[str] = mapped_column(Text, default="")
    source_file: Mapped[str] = mapped_column(String(500), default="")
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    monitor: Mapped[MonitorItem] = relationship(back_populates="values")
