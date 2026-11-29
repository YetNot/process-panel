# AGENTS.md: Process Panel

Case terms come from `GLOSSARY.md`; decisions that are costly to revisit live in `docs/adr/`. Before writing the spec, an issue or code, read `docs/design-interview-2026-11-28.md`: it holds the remaining interview decisions, the test plan and what is left to do.

## Running the Panel

Keep this interface exactly. All text the user sees (CLI output, page labels, errors) is in Russian.

Install once, from the repo root:

```
uv tool install ./cases/process-panel
```

Terminal:

- `panel` prints a table of **Runs**: **Project** folder name, script, **Run ports**, uptime, root PID (for `panel stop --pid`), path.
- `panel stop <port>` performs a **Stop** on the **Run** that holds that port.
- `panel stop --pid <pid>` performs a **Stop** on a **Run** with no port.

Web page (not built yet, issue #3):

- `panel web` serves the page at **http://127.0.0.1:4747** and opens the browser. If port 4747 is taken, the command says so and exits.
- The page listens on `127.0.0.1` only, with no password. It refreshes itself every ~3 seconds and has a «Обновить» button.
- Ctrl+C in the terminal running `panel web` closes the page.

## Checks

From `cases/process-panel/`, run `uv run mypy` and `uv run pytest`. The one integration test starts a real `npm run dev`, so it needs Node and npm; without them it is skipped.
