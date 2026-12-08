"""MedBuddy data model. See CLAUDE.md "Core data model"."""
from datetime import date, datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Date, DateTime, Enum, ForeignKey, Index, Numeric, String, Text,
    UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


SYSTEMS = ("allopathic", "ayurvedic", "unani")
VERIFIED, UNVERIFIED = "VERIFIED", "UNVERIFIED"
# Bulk catalogue row whose composition was linked to ingredients by exact name match, never reviewed.
AUTO_MAPPED = "AUTO_MAPPED"


class DatasetVersion(Base):
    __tablename__ = "dataset_version"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(50))
    version: Mapped[str] = mapped_column(String(50))
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    licence_note: Mapped[str] = mapped_column(Text)
    __table_args__ = (UniqueConstraint("source", "version"),)


class DrugClass(Base):
    __tablename__ = "drug_class"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    atc_code: Mapped[str | None] = mapped_column(String(10))


class Ingredient(Base):
    __tablename__ = "ingredient"
    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(200), unique=True)
    salt: Mapped[str | None] = mapped_column(String(100))
    # NULL means this ingredient is itself the base moiety.
    base_moiety_id: Mapped[int | None] = mapped_column(ForeignKey("ingredient.id"))
    system: Mapped[str] = mapped_column(Enum(*SYSTEMS, name="med_system"))
    aliases: Mapped[list["IngredientAlias"]] = relationship(cascade="all, delete-orphan")
    classes: Mapped[list[DrugClass]] = relationship(secondary="ingredient_class")

    @property
    def base_id(self) -> int:
        return self.base_moiety_id or self.id


class IngredientAlias(Base):
    __tablename__ = "ingredient_alias"
    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id", ondelete="CASCADE"))
    alias: Mapped[str] = mapped_column(String(200))
    alias_type: Mapped[str] = mapped_column(Enum("spelling", "synonym", "sanskrit", "common", name="alias_type"))
    __table_args__ = (UniqueConstraint("ingredient_id", "alias"), Index("ix_alias_lower", text("lower(alias)")))


class ExternalId(Base):
    __tablename__ = "external_id"
    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id", ondelete="CASCADE"))
    system: Mapped[str] = mapped_column(Enum("DDINTER", "RXNORM", "ATC", name="external_system"))
    code: Mapped[str] = mapped_column(String(50))
    __table_args__ = (UniqueConstraint("system", "code"),)


class IngredientClass(Base):
    __tablename__ = "ingredient_class"
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id", ondelete="CASCADE"), primary_key=True)
    drug_class_id: Mapped[int] = mapped_column(ForeignKey("drug_class.id", ondelete="CASCADE"), primary_key=True)


COMPACT_SQL = "regexp_replace(product.search_name, '[ .]', '', 'g')"  # search name without spaces or dots


class Product(Base):
    __tablename__ = "product"
    id: Mapped[int] = mapped_column(primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(200))
    search_name: Mapped[str] = mapped_column(String(200))  # matching.normalise(brand_name)
    strength_text: Mapped[str | None] = mapped_column(String(200))
    dosage_form: Mapped[str] = mapped_column(String(50))
    route: Mapped[str] = mapped_column(String(50))
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    verification_status: Mapped[str] = mapped_column(Enum(VERIFIED, UNVERIFIED, AUTO_MAPPED, name="verification_status"))
    # Composition exactly as the user typed it from the pack ("Not listed" entries).
    composition_text: Mapped[str | None] = mapped_column(Text)
    # NULL = seed or typed by the user; otherwise a bulk catalogue (catalogue.SOURCE), never verified on import.
    source: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Catalogue details from the bulk source (import_1mg.enrich), for browsing and display only; the checker never
    # reads them. system/category/subcategory: e.g. Allopathy / CARDIAC / Statins, Ayurveda / Mind Care / NULL.
    catalogue_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    system: Mapped[str | None] = mapped_column(String(50))
    category: Mapped[str | None] = mapped_column(String(100))
    subcategory: Mapped[str | None] = mapped_column(String(200))
    pack_size: Mapped[str | None] = mapped_column(String(200))
    price_inr: Mapped[float | None] = mapped_column(Numeric(10, 2))
    rx_required: Mapped[bool | None] = mapped_column(Boolean)
    uses: Mapped[list | None] = mapped_column(JSONB)
    ingredients: Mapped[list["ProductIngredient"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", order_by="ProductIngredient.ingredient_id")
    __table_args__ = (
        UniqueConstraint("brand_name", "dosage_form", "route", "manufacturer", name="uq_product_identity"),
        Index("ix_product_search_trgm", "search_name", postgresql_using="gin",
              postgresql_ops={"search_name": "gin_trgm_ops"}),
        Index("ix_product_search_compact_trgm", text(COMPACT_SQL.replace("product.", "") + " gin_trgm_ops"),
              postgresql_using="gin"),
        Index("ix_product_class", "system", "category", "subcategory"),
    )


class ProductIngredient(Base):
    __tablename__ = "product_ingredient"
    product_id: Mapped[int] = mapped_column(ForeignKey("product.id", ondelete="CASCADE"), primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredient.id"), primary_key=True)
    amount: Mapped[float | None] = mapped_column(Numeric(10, 3))
    unit: Mapped[str | None] = mapped_column(String(20))  # mg, ml, %, part (Ayurvedic proportion)
    part_used: Mapped[str | None] = mapped_column(String(50))  # Ayurvedic: fruit, root, rhizome ...
    ingredient: Mapped[Ingredient] = relationship(lazy="joined")
    # "Which products contain ingredient X" (search by ingredient); the PK only covers product_id first.
    __table_args__ = (Index("ix_product_ingredient_ingredient", "ingredient_id"),)


class InteractionRule(Base):
    __tablename__ = "interaction_rule"
    id: Mapped[int] = mapped_column(primary_key=True)
    subject_a_type: Mapped[str] = mapped_column(Enum("class", "ingredient", name="subject_type"))
    subject_a_id: Mapped[int]
    subject_b_type: Mapped[str] = mapped_column(Enum("class", "ingredient", name="subject_type"))
    subject_b_id: Mapped[int]
    severity: Mapped[str] = mapped_column(String(20))  # major | moderate | minor | unknown
    mechanism: Mapped[str | None] = mapped_column(Text)
    management: Mapped[str | None] = mapped_column(Text)
    evidence_level: Mapped[str | None] = mapped_column(String(30))  # established | probable | theoretical | case_report
    clinical_relevance: Mapped[str | None] = mapped_column(String(20))  # high | medium | low
    source: Mapped[str] = mapped_column(String(50))
    source_record_id: Mapped[str] = mapped_column(String(100))
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_version.id"))
    review_status: Mapped[str] = mapped_column(String(20))  # UNREVIEWED | REVIEWED
    # Traceability (W3): where the fact comes from and who checked it. Never invented; empty until known.
    citation_text: Mapped[str | None] = mapped_column(Text)
    citation_url: Mapped[str | None] = mapped_column(String(500))
    pmid: Mapped[str | None] = mapped_column(String(20))
    licence: Mapped[str | None] = mapped_column(String(100))
    reviewed_by: Mapped[str | None] = mapped_column(String(200))
    reviewed_on: Mapped[date | None] = mapped_column(Date)
    dataset_version: Mapped[DatasetVersion] = relationship(lazy="joined")
    __table_args__ = (
        # Fixed pair order: ('class', id) sorts before ('ingredient', id), then by id. A+B == B+A.
        # Equal is allowed for class-with-itself rules (two different NSAIDs together).
        CheckConstraint("(subject_a_type::text, subject_a_id) <= (subject_b_type::text, subject_b_id)",
                        name="ck_rule_pair_order"),
        UniqueConstraint("subject_a_type", "subject_a_id", "subject_b_type", "subject_b_id", "source",
                         name="uq_rule_pair_source"),
    )


# ---- personal medication layer (single user; shortcut: no auth/users, add a user_id FK when accounts arrive) ----

class Medication(Base):
    __tablename__ = "medication"
    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("product.id"))
    status: Mapped[str] = mapped_column(Enum("active", "stopped", name="medication_status"), default="active")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    batch_no: Mapped[str | None] = mapped_column(String(50))
    expiry_date: Mapped[date | None] = mapped_column(Date)
    dose_text: Mapped[str | None] = mapped_column(String(100))  # "1 tablet · after food"
    times: Mapped[list[str]] = mapped_column(JSONB, default=list)  # daily times "HH:MM", local (Asia/Kolkata)
    check_outcome: Mapped[str | None] = mapped_column(String(50))  # outcome of the safety check run on add
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    product: Mapped[Product] = relationship(lazy="joined")


class InteractionReview(Base):
    """The user's note that they went over one finding with their doctor/pharmacist. Never changes the rule or the
    outcome; reviews.review_state() decides whether it still applies (see there)."""
    __tablename__ = "interaction_review"
    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(ForeignKey("interaction_rule.id"), index=True)
    medication_a_id: Mapped[int] = mapped_column(ForeignKey("medication.id", ondelete="CASCADE"))
    medication_b_id: Mapped[int] = mapped_column(ForeignKey("medication.id", ondelete="CASCADE"))
    reviewer_name: Mapped[str] = mapped_column(String(200))
    reviewer_role: Mapped[str] = mapped_column(Enum("doctor", "pharmacist", name="reviewer_role"))
    reviewed_on: Mapped[date] = mapped_column(Date)
    plan_text: Mapped[str] = mapped_column(Text)
    rule_dataset_version: Mapped[str] = mapped_column(String(50))
    rule_severity: Mapped[str] = mapped_column(String(20))
    medication_snapshot: Mapped[dict] = mapped_column(JSONB)  # {med_id: {dose_text, times}} at review time
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


JOURNAL_KINDS = ("visit", "lab", "pharmacy", "note")


class JournalEvent(Base):
    """Health journal entry the user adds by hand (doctor visit, lab report, pharmacy trip, note). Never parsed by AI."""
    __tablename__ = "journal_event"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(Enum(*JOURNAL_KINDS, name="journal_kind"))
    event_date: Mapped[date] = mapped_column(Date)
    event_time: Mapped[str | None] = mapped_column(String(5))  # "HH:MM", optional
    title: Mapped[str] = mapped_column(String(200))
    place: Mapped[str | None] = mapped_column(String(200))
    details: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


ALERT_TYPES = ("NSQ", "SPURIOUS", "RECALL")  # Not of Standard Quality, spurious/falsified, recall


class BatchAlert(Base):
    """A regulator alert for one batch of one brand (e.g. CDSCO's monthly NSQ list). Matched exactly, never fuzzily:
    batch numbers are not unique across manufacturers, so brand (search_name) and batch_key must both match."""
    __tablename__ = "batch_alert"
    id: Mapped[int] = mapped_column(primary_key=True)
    brand_name: Mapped[str] = mapped_column(String(200))
    search_name: Mapped[str] = mapped_column(String(200))  # matching.normalise(brand_name)
    batch_no: Mapped[str] = mapped_column(String(50))  # as printed in the alert
    batch_key: Mapped[str] = mapped_column(String(50), index=True)  # batches.batch_key(batch_no)
    manufacturer: Mapped[str | None] = mapped_column(String(200))
    alert_type: Mapped[str] = mapped_column(Enum(*ALERT_TYPES, name="batch_alert_type"))
    reason: Mapped[str] = mapped_column(Text)
    issued_on: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(50))
    source_record_id: Mapped[str] = mapped_column(String(100))
    dataset_version_id: Mapped[int] = mapped_column(ForeignKey("dataset_version.id"))
    review_status: Mapped[str] = mapped_column(String(20), default="UNREVIEWED")
    dataset_version: Mapped[DatasetVersion] = relationship(lazy="joined")
    __table_args__ = (UniqueConstraint("source", "source_record_id"),)


class DoseLog(Base):
    __tablename__ = "dose_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    medication_id: Mapped[int] = mapped_column(ForeignKey("medication.id", ondelete="CASCADE"))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Enum("taken", "skipped", "snoozed", name="dose_status"))
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("medication_id", "scheduled_for"),)
