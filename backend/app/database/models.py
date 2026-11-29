from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def get_current_utc_timestamp() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    language_code: Mapped[str] = mapped_column(String(16), nullable=False, default="tr")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
        onupdate=get_current_utc_timestamp,
    )

    vocal_recordings: Mapped[list["VocalRecording"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="VocalRecording.created_at.desc()",
    )


class VocalRecording(Base):
    __tablename__ = "vocal_recordings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    original_audio_relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    normalized_audio_relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    original_sample_rate_hertz: Mapped[int] = mapped_column(Integer, nullable=False)
    original_channel_count: Mapped[int] = mapped_column(Integer, nullable=False)
    original_subtype: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_sample_rate_hertz: Mapped[int] = mapped_column(Integer, nullable=False)
    normalized_channel_count: Mapped[int] = mapped_column(Integer, nullable=False)
    normalized_subtype: Mapped[str] = mapped_column(String(64), nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_lyrics_text: Mapped[str] = mapped_column(Text, nullable=False)
    processing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="uploaded",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
        onupdate=get_current_utc_timestamp,
    )

    project: Mapped["Project"] = relationship(back_populates="vocal_recordings")
    audio_segments: Mapped[list["AudioSegment"]] = relationship(
        back_populates="vocal_recording",
        cascade="all, delete-orphan",
        order_by="AudioSegment.segment_index.asc()",
    )


class AudioSegment(Base):
    __tablename__ = "audio_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vocal_recording_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("vocal_recordings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    segment_name: Mapped[str] = mapped_column(String(255), nullable=False)
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    segment_audio_relative_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    source_start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    source_end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    lyric_text: Mapped[str] = mapped_column(Text, nullable=False)
    g2p_phoneme_sequence: Mapped[str | None] = mapped_column(Text, nullable=True)
    alignment_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
    )
    requires_manual_review: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
        onupdate=get_current_utc_timestamp,
    )

    vocal_recording: Mapped["VocalRecording"] = relationship(
        back_populates="audio_segments"
    )
    word_annotations: Mapped[list["WordAnnotation"]] = relationship(
        back_populates="audio_segment",
        cascade="all, delete-orphan",
        order_by="WordAnnotation.interval_index.asc()",
    )
    phoneme_annotations: Mapped[list["PhonemeAnnotation"]] = relationship(
        back_populates="audio_segment",
        cascade="all, delete-orphan",
        order_by="PhonemeAnnotation.interval_index.asc()",
    )


class WordAnnotation(Base):
    __tablename__ = "word_annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_segment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("audio_segments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    interval_index: Mapped[int] = mapped_column(Integer, nullable=False)
    word_text: Mapped[str] = mapped_column(String(255), nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
        onupdate=get_current_utc_timestamp,
    )

    audio_segment: Mapped["AudioSegment"] = relationship(
        back_populates="word_annotations"
    )


class PhonemeAnnotation(Base):
    __tablename__ = "phoneme_annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    audio_segment_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("audio_segments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    interval_index: Mapped[int] = mapped_column(Integer, nullable=False)
    phoneme_label: Mapped[str] = mapped_column(String(64), nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    phoneme_duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=get_current_utc_timestamp,
        onupdate=get_current_utc_timestamp,
    )

    audio_segment: Mapped["AudioSegment"] = relationship(
        back_populates="phoneme_annotations"
    )
