"""Where a nutrient value or specification comes from."""

from sqlalchemy import CheckConstraint, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

SOURCE_TYPES = ("laboratory", "published_reference", "supplier_provided", "user_estimate")


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class DataSource(TimestampMixin, Base):
    __tablename__ = "data_sources"
    __table_args__ = (
        CheckConstraint(_in_list("source_type", SOURCE_TYPES), name="source_type_valid"),
        CheckConstraint(
            "source_type <> 'laboratory' OR lab_name IS NOT NULL", name="laboratory_needs_lab_name"
        ),
        CheckConstraint(
            "source_type <> 'published_reference' OR publication_year IS NOT NULL",
            name="published_needs_year",
        ),
        CheckConstraint(
            "publication_year IS NULL OR publication_year BETWEEN 1900 AND 2100",
            name="year_plausible",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    source_type: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(300))
    publisher: Mapped[str | None] = mapped_column(String(200), nullable=True)
    publication_year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    edition: Mapped[str | None] = mapped_column(String(100), nullable=True)
    url: Mapped[str | None] = mapped_column(Text, nullable=True)
    citation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    lab_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sample_reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
