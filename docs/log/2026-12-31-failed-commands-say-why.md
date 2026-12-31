# A command that fails always stores why

2026-12-31, `CLO-351`; no schema change.

- Before: 83 runs of 14 days ended with an exit code but no reason in `ingest.command_run`, not counting `check-data`, mostly loads that stopped with gaps (exit code 2). Those commands print why and exit without an exception, and only exceptions were stored.
- Now such a run stores what it printed last: its last sentence first, then the lines before it, 1,500 characters in all, without colours and progress bars. What a command prints, does and returns is unchanged.
- An exception is stored with its type and message first, then the place in the code. A long message loses its middle. Before, only the last 1,500 characters were kept, so long messages lost their start. The monitor shows the start of an error now.
- The errors behind an error are stored too, unless the code hides them on purpose.
- Keys in web addresses named `UserID` (BEA) and `registrationkey` (BLS) are masked too.
- Runs before this keep an empty reason: what they printed was not saved.
