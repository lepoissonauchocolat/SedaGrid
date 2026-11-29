from collections.abc import Sequence

import sqlalchemy
from alembic import op as migration_operations

revision: str = "20261129_0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    migration_operations.create_table(
        "projects",
        sqlalchemy.Column("id", sqlalchemy.Integer(), autoincrement=True, nullable=False),
        sqlalchemy.Column("name", sqlalchemy.String(length=255), nullable=False),
        sqlalchemy.Column("description", sqlalchemy.Text(), nullable=True),
        sqlalchemy.Column("language_code", sqlalchemy.String(length=16), nullable=False),
        sqlalchemy.Column("created_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.Column("updated_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.PrimaryKeyConstraint("id"),
    )
    migration_operations.create_table(
        "vocal_recordings",
        sqlalchemy.Column("id", sqlalchemy.Integer(), autoincrement=True, nullable=False),
        sqlalchemy.Column("project_id", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("title", sqlalchemy.String(length=255), nullable=False),
        sqlalchemy.Column("original_filename", sqlalchemy.String(length=255), nullable=False),
        sqlalchemy.Column(
            "original_audio_relative_path",
            sqlalchemy.String(length=1024),
            nullable=False,
        ),
        sqlalchemy.Column(
            "normalized_audio_relative_path",
            sqlalchemy.String(length=1024),
            nullable=False,
        ),
        sqlalchemy.Column("original_sample_rate_hertz", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("original_channel_count", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("original_subtype", sqlalchemy.String(length=64), nullable=False),
        sqlalchemy.Column("normalized_sample_rate_hertz", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("normalized_channel_count", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("normalized_subtype", sqlalchemy.String(length=64), nullable=False),
        sqlalchemy.Column("duration_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("file_size_bytes", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("raw_lyrics_text", sqlalchemy.Text(), nullable=False),
        sqlalchemy.Column("processing_status", sqlalchemy.String(length=32), nullable=False),
        sqlalchemy.Column("created_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.Column("updated_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sqlalchemy.PrimaryKeyConstraint("id"),
    )
    migration_operations.create_index(
        migration_operations.f("ix_vocal_recordings_project_id"),
        "vocal_recordings",
        ["project_id"],
        unique=False,
    )
    migration_operations.create_table(
        "audio_segments",
        sqlalchemy.Column("id", sqlalchemy.Integer(), autoincrement=True, nullable=False),
        sqlalchemy.Column("vocal_recording_id", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("segment_name", sqlalchemy.String(length=255), nullable=False),
        sqlalchemy.Column("segment_index", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column(
            "segment_audio_relative_path",
            sqlalchemy.String(length=1024),
            nullable=False,
        ),
        sqlalchemy.Column("source_start_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("source_end_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("duration_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("lyric_text", sqlalchemy.Text(), nullable=False),
        sqlalchemy.Column("g2p_phoneme_sequence", sqlalchemy.Text(), nullable=True),
        sqlalchemy.Column("alignment_status", sqlalchemy.String(length=32), nullable=False),
        sqlalchemy.Column("requires_manual_review", sqlalchemy.Boolean(), nullable=False),
        sqlalchemy.Column("created_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.Column("updated_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.ForeignKeyConstraint(
            ["vocal_recording_id"],
            ["vocal_recordings.id"],
            ondelete="CASCADE",
        ),
        sqlalchemy.PrimaryKeyConstraint("id"),
    )
    migration_operations.create_index(
        migration_operations.f("ix_audio_segments_vocal_recording_id"),
        "audio_segments",
        ["vocal_recording_id"],
        unique=False,
    )
    migration_operations.create_table(
        "word_annotations",
        sqlalchemy.Column("id", sqlalchemy.Integer(), autoincrement=True, nullable=False),
        sqlalchemy.Column("audio_segment_id", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("interval_index", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("word_text", sqlalchemy.String(length=255), nullable=False),
        sqlalchemy.Column("start_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("end_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("created_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.Column("updated_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.ForeignKeyConstraint(
            ["audio_segment_id"],
            ["audio_segments.id"],
            ondelete="CASCADE",
        ),
        sqlalchemy.PrimaryKeyConstraint("id"),
    )
    migration_operations.create_index(
        migration_operations.f("ix_word_annotations_audio_segment_id"),
        "word_annotations",
        ["audio_segment_id"],
        unique=False,
    )
    migration_operations.create_table(
        "phoneme_annotations",
        sqlalchemy.Column("id", sqlalchemy.Integer(), autoincrement=True, nullable=False),
        sqlalchemy.Column("audio_segment_id", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("interval_index", sqlalchemy.Integer(), nullable=False),
        sqlalchemy.Column("phoneme_label", sqlalchemy.String(length=64), nullable=False),
        sqlalchemy.Column("start_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("end_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("phoneme_duration_seconds", sqlalchemy.Float(), nullable=False),
        sqlalchemy.Column("created_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.Column("updated_at", sqlalchemy.DateTime(timezone=True), nullable=False),
        sqlalchemy.ForeignKeyConstraint(
            ["audio_segment_id"],
            ["audio_segments.id"],
            ondelete="CASCADE",
        ),
        sqlalchemy.PrimaryKeyConstraint("id"),
    )
    migration_operations.create_index(
        migration_operations.f("ix_phoneme_annotations_audio_segment_id"),
        "phoneme_annotations",
        ["audio_segment_id"],
        unique=False,
    )


def downgrade() -> None:
    migration_operations.drop_index(
        migration_operations.f("ix_phoneme_annotations_audio_segment_id"),
        table_name="phoneme_annotations",
    )
    migration_operations.drop_table("phoneme_annotations")
    migration_operations.drop_index(
        migration_operations.f("ix_word_annotations_audio_segment_id"),
        table_name="word_annotations",
    )
    migration_operations.drop_table("word_annotations")
    migration_operations.drop_index(
        migration_operations.f("ix_audio_segments_vocal_recording_id"),
        table_name="audio_segments",
    )
    migration_operations.drop_table("audio_segments")
    migration_operations.drop_index(
        migration_operations.f("ix_vocal_recordings_project_id"),
        table_name="vocal_recordings",
    )
    migration_operations.drop_table("vocal_recordings")
    migration_operations.drop_table("projects")
