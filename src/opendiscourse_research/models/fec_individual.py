"""Itemized contributions by individuals, as the FEC publishes them, one two-year cycle per file.

``fact.fec_individual_item`` holds the rows of every load in numbered blocks. A cycle being replaced is loaded beside the
one in use, so read ``fact.fec_individual_contribution``: that view shows only completely loaded and checked files.
The item table is ordinary; ``repositories.compression`` compresses it where TimescaleDB is installed.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Table,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PostgreSQLUUID
from sqlmodel import SQLModel

#: Published columns kept as printed, in file order. The other four are ``transaction_dt``, ``transaction_amt``,
#: ``cmte_id`` (first) and ``sub_id`` (last).
TEXT_COLUMNS = (
    "amndt_ind", "rpt_tp", "transaction_pgi", "image_num", "transaction_tp", "entity_tp", "name", "city", "state", "zip_code",
    "employer", "occupation", "other_id", "tran_id", "file_num", "memo_cd", "memo_text",
)

#: One published file. ``completed_at`` is set when every row has been proved, in the transaction that removes the file it replaces.
fact_fec_individual_file = Table(
    "fec_individual_file",
    SQLModel.metadata,
    Column("file_no", Integer, primary_key=True, autoincrement=False),
    Column("cycle", SmallInteger, nullable=False),
    Column("source_artifact_id", PostgreSQLUUID(as_uuid=True), ForeignKey("ingest.artifact.artifact_id"), nullable=False),
    Column("row_count", Integer),
    Column("amount_total", Numeric(18, 2)),
    Column("started_at", DateTime(timezone=True), nullable=False, server_default=text("now()")),
    Column("completed_at", DateTime(timezone=True)),
    Index("fec_individual_file_cycle_key", "cycle", unique=True, postgresql_where=text("completed_at IS NOT NULL")),
    CheckConstraint("completed_at IS NULL OR (row_count IS NOT NULL AND amount_total IS NOT NULL)", name="fec_individual_file_complete_check"),
    schema="fact",
)

#: One loaded and proved block of a file: ``load_key`` is the file number times 1,000 plus the block number.
fact_fec_individual_block = Table(
    "fec_individual_block",
    SQLModel.metadata,
    Column("load_key", Integer, primary_key=True, autoincrement=False),
    Column("file_no", Integer, ForeignKey("fact.fec_individual_file.file_no", ondelete="CASCADE"), nullable=False),
    Column("row_count", Integer, nullable=False),
    Column("amount_total", Numeric(18, 2), nullable=False),
    schema="fact",
)

#: One contribution. No foreign keys: the loader proves every row against the file.
fact_fec_individual_item = Table(
    "fec_individual_item",
    SQLModel.metadata,
    Column("load_key", Integer, primary_key=True, autoincrement=False),
    Column("sub_id", BigInteger, primary_key=True, autoincrement=False),
    Column("source_line", Integer, nullable=False),
    Column("cycle", SmallInteger, nullable=False),
    Column("cmte_id", Text, nullable=False),
    Column("transaction_date", Date),
    Column("transaction_date_text", Text),
    Column("transaction_amt", Numeric(14, 2)),
    *(Column(name, Text) for name in TEXT_COLUMNS),
    Index("fec_individual_item_cmte_idx", "cmte_id", "transaction_date", "sub_id"),
    schema="fact",
)
