## Summary
- What changed and why:
- Linear issue: `CLO-###`

## Data, Schema & Telemetry Checklist
- [ ] Full coverage preserved (all published rows/columns retained; `raw_record` JSONB where applicable).
- [ ] Schema changes go through Alembic **and** matching `SQLAlchemy`/`SQLModel` definitions in `src/opendiscourse_research/models/`.
- [ ] New HTTP providers wrap `httpx.Client` with `telemetry.instrument()`.
- [ ] New connectors/loaders use `@spans.traced(...)` or `with spans.span(...)` (and `spans.flush_partial()` for long loops).
- [ ] Completeness/control-total checks added to `inventory/checks.yaml` for any new dataset.
- [ ] A dated note added in `docs/log/` (and Linear updated).

## Verification
- Fast lane (`bash scripts/ci/check_fast.sh` or `just check-fast`):
- Targeted tests / live DB checks (exact counts):
