# Documentation

**New here?** [Getting started](getting-started.md), then the [dataset guides](datasets/README.md).

**Where is this going?** [North star](north-star.md): how the pipelines and database should work, and how far they are.

## Use the data

| Document | For |
|---|---|
| [Getting started](getting-started.md) | From a clean machine to a loaded database |
| [Citizen checkout](citizen-checkout.md) | From a clean machine to an exported answer with its evidence |
| [Dataset guides](datasets/README.md) | What each dataset holds, how to join it, its traps, an example query |
| [Explorer](EXPLORER-QUICKSTART.md) | The web pages for browsing members, donors and districts |
| [Report views](mart.md) | The summary views and how they are built |
| [Congress downloads](download-congress.md) | Bills, members and votes: which command covers which years |

## Run it

| Document | For |
|---|---|
| [Runbook](runbook.md) | Adding, checking, refreshing and retiring a source |
| [Congress operations](congressional-operations.md), [Census operations](census-operations.md) | Routine checks per source |
| [State legislature refresh](openstates-snapshot-refresh.md) | The monthly copy: restore, compare, switch, go back |
| [Survey archives](acs-housing-archive.md) | Refreshing the Census survey and housing survey files |
| [Runtime](runtime.md), [Data folder](lake.md) | The database server and where files are kept |
| [Backups](storage-and-backup-plan.md) | What is backed up, and the restore test |
| [Telemetry](telemetry.md) | Logs, runs, anomalies and alerts |
| [Dagster](orchestration.md) | Every load and its last result on one screen |
| [Assistant connections](mcp-servers.md) | Servers that let an AI assistant read the data |

## Change it

| Document | For |
|---|---|
| [Adding a source](adding-a-provider.md) | Steps for a new publisher or dataset |
| [Ingestion framework](framework.md) | How a load runs, from download to checked rows |
| [Source boundaries](architecture/source-connector-boundaries.md) | What belongs in which module |
| [Data model](model.md), [State data](openstates-integration.md) | The shared tables and how state data maps to them |
| [Conventions](conventions.md) | Code and SQL style |
| [Index and schema audit](schema-audit.md) | Reading `research-db schema-audit` |
| [Where Congress data comes from](data-source-map.md) | Publishers and what each one covers |
| [Schema snapshot](schema-snapshot/) | The tables as SQL, for reading |

## Plans, decisions and the work log

| What | Where |
|---|---|
| Goals, standing decisions and ordered work | [Takeover plan](TAKEOVER-PLAN.md) |
| The whole data target, in waves | [Master plan](MASTER-PLAN.md) |
| Open tasks, decisions made alone, questions for the operator | [Night work](NIGHT-WORK.md) |
| What changed, by date | [Log](log/), one note per change; up to 2026-12-31 in [Project state](PROJECT-STATE.md) |
| Design decisions that are hard to undo | [Decision records](adr/) |
| Studies made with the data | [List of studies](research/README.md) |
| Designs and research behind them | [Designs](superpowers/specs/), [research](research/) |
| Finished handoffs, audits and older plans | [Archive](archive/) |

Tests check that links in these documents work, that this page lists every document in this folder, and that every `research-db` command named here exists.
