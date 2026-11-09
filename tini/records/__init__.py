"""Records — put data INTO the systems an organisation already runs.

Tini does not try to be a CRM or an ERP. An organisation already has one (or
three), and the useful job is to fill them: an invoice photo becomes an invoice
record, a 300-row spreadsheet becomes 300 customer records, and a person
confirms before anything is written. Every source goes through one pipeline:

    file ──► extract (vision model, or CSV/xlsx rows) ──► map to the target object
         ──► validate ──► DRAFT (shown to the human) ──► commit ──► connector

  schema.py      what objects the organisation has, and their fields
                 (`.tini/records/schema.json` — per home, so per tenant)
  connectors.py  where records go: the Connector protocol, and LocalConnector
                 (SQLite) as the stand-in until a real system is connected
  extract.py     one document → one record, by a vision-capable model
  bulk.py        one CSV or .xlsx → many records, with a column mapping
  pipeline.py    drafts and commit: validation, idempotency, the confirm step

The tools that expose this to the loop live in tini/tools/records.py, behind
TINI_RECORDS=1. Files are read only from the inbox (`.tini/inbox/`), never from
an arbitrary path the model names.
"""
