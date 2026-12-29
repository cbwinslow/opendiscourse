"""Documents of the Federal Register with their agencies and the regulations they name.

Revision ID: b8d3f6a1c597
Revises: d5b9e7c1a264
Create Date: 2026-12-29
"""

from __future__ import annotations

from alembic import op

revision = "b8d3f6a1c597"
down_revision = "d5b9e7c1a264"
branch_labels = None
depends_on = None

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS core.federal_register_agency ( agency_id INTEGER NOT NULL, name TEXT NOT NULL, short_name TEXT, slug TEXT,
    parent_id INTEGER, description TEXT, agency_url TEXT, source_artifact_id UUID NOT NULL, loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now()
    NOT NULL, PRIMARY KEY (agency_id), FOREIGN KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    """
    CREATE TABLE IF NOT EXISTS core.federal_register_document ( publication_date DATE NOT NULL, document_number TEXT NOT NULL, document_type
    TEXT, subtype TEXT, title TEXT, abstract TEXT, action TEXT, dates TEXT, effective_on DATE, comments_close_on DATE, signing_date DATE,
    citation TEXT, volume SMALLINT, start_page INTEGER, end_page INTEGER, page_length INTEGER, executive_order_number TEXT,
    proclamation_number TEXT, presidential_document_number TEXT, executive_order_notes TEXT, disposition_notes TEXT, significant BOOLEAN,
    docket_ids TEXT[] NOT NULL, regulation_ids TEXT[] NOT NULL, topics TEXT[] NOT NULL, regulation_info JSONB, correction_of TEXT,
    corrections TEXT[] NOT NULL, toc_subject TEXT, toc_doc TEXT, not_received_for_publication BOOLEAN, html_url TEXT, pdf_url TEXT,
    full_text_xml_url TEXT, raw_text_url TEXT, mods_url TEXT, comment_url TEXT, regulations_gov_url TEXT, source_artifact_id UUID NOT NULL,
    loaded_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, PRIMARY KEY (publication_date, document_number), FOREIGN
    KEY(source_artifact_id) REFERENCES ingest.artifact (artifact_id) )
    """,
    """
    CREATE INDEX IF NOT EXISTS federal_register_document_docket_idx ON core.federal_register_document USING gin (docket_ids)
    """,
    """
    CREATE INDEX IF NOT EXISTS federal_register_document_number_idx ON core.federal_register_document (document_number)
    """,
    """
    CREATE INDEX IF NOT EXISTS federal_register_document_order_idx ON core.federal_register_document (executive_order_number) WHERE
    executive_order_number IS NOT NULL
    """,
    """
    CREATE INDEX IF NOT EXISTS federal_register_document_regulation_idx ON core.federal_register_document USING gin (regulation_ids)
    """,
    """
    CREATE INDEX IF NOT EXISTS federal_register_document_type_idx ON core.federal_register_document (document_type, publication_date)
    """,
    """
    CREATE TABLE IF NOT EXISTS core.federal_register_document_agency ( publication_date DATE NOT NULL, document_number TEXT NOT NULL, entry
    SMALLINT NOT NULL, agency_id INTEGER, name TEXT, raw_name TEXT, PRIMARY KEY (publication_date, document_number, entry), FOREIGN
    KEY(publication_date, document_number) REFERENCES core.federal_register_document (publication_date, document_number) ON DELETE CASCADE )
    """,
    """
    CREATE INDEX IF NOT EXISTS federal_register_document_agency_idx ON core.federal_register_document_agency (agency_id)
    """,
    """
    CREATE TABLE IF NOT EXISTS core.federal_register_document_cfr ( publication_date DATE NOT NULL, document_number TEXT NOT NULL, entry
    SMALLINT NOT NULL, cfr_title SMALLINT, cfr_part TEXT, cfr_chapter TEXT, PRIMARY KEY (publication_date, document_number, entry), FOREIGN
    KEY(publication_date, document_number) REFERENCES core.federal_register_document (publication_date, document_number) ON DELETE CASCADE )
    """,
    """
    CREATE INDEX IF NOT EXISTS federal_register_document_cfr_idx ON core.federal_register_document_cfr (cfr_title, cfr_part)
    """,
)
TABLES = ("federal_register_document_cfr", "federal_register_document_agency", "federal_register_document", "federal_register_agency")


def upgrade() -> None:
    """Create the tables, empty."""
    for statement in STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    """Remove them; the retained replies stay."""
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS core.{table}")
