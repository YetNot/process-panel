# AGENTS.md: Process Panel

Case terms come from `GLOSSARY.md`; decisions that are costly to revisit live in `docs/adr/`. Before writing the spec, an issue or code, read `docs/design-interview-2026-11-28.md`: it holds the remaining interview decisions, the test plan and what is left to do.

## Running the Panel

Keep this interface exactly. All text the user sees (CLI output, page labels, errors) is in Russian.

Install from the repo root:

```
uv tool install ./cases/process-panel
```

The install copies the code once: after the code changes, install again with `--reinstall`. To run the current checkout without installing, prefix any command below with `uv run --directory cases/process-panel`, e.g. `uv run --directory cases/process-panel panel web`.

Terminal:

- `panel` prints a table of **Runs**: **Project** folder name, script, **Run ports**, uptime, root PID (for `panel stop --pid`), path.
- `panel stop <port>` performs a **Stop** on the **Run** that holds that port.
- `panel stop --pid <pid>` performs a **Stop** on a **Run** with no port.

Web page:

- `panel web` serves the page at **http://127.0.0.1:4747** and opens the browser. If port 4747 is taken, the command says so and exits.
- The page listens on `127.0.0.1` only, with no password. It refreshes itself every ~3 seconds and has a «Обновить» button.
- Ctrl+C in the terminal running `panel web` closes the page.

## Checks

From `cases/process-panel/`, run `uv run mypy` and `uv run pytest`. The one integration test starts a real `npm run dev`, so it needs Node and npm; without them it is skipped.

## Verifying by hand

The spec's acceptance scenario, run by an agent. Leave the author's own projects untouched, and run `panel web` never: it opens the author's browser. The author checks the browser opening and the page's look; list those in your report. When a ticket's check says to run `panel web`, verify by this section instead. For a change to the page's look alone (styles, labels), run step 4 up to the server start, check that `GET http://127.0.0.1:4747/` serves the change, then do step 5.

1. **Project.** Create a throwaway npm project in your scratchpad, e.g. `npx create-expo-app@latest expo-demo --template blank --yes`, or a `package.json` whose `dev` script starts a Node HTTP server on a port.
2. **Run.** Start its script from a subfolder of the project, in a hidden window: `Start-Process npm.cmd -ArgumentList "start" -WorkingDirectory <project>\<subfolder> -WindowStyle Hidden`. For Expo, set `$env:CI = "1"` first so it asks nothing.
3. **Terminal.** From the repo root, `uv run --directory cases/process-panel panel` lists the **Run** with the **Project** folder name, script and port. `uv run --directory cases/process-panel panel stop <port>` prints «Запуск остановлен…» and exits 0. The port is then free and no `node.exe` of the project is left.
4. **Page.** If port 4747 is already taken, the author is probably running `panel web`: ask before going on. Start the script again, then the page without a browser: `uv run --directory cases/process-panel python scripts/serve_without_browser.py` in a hidden window (`--directory` makes the case folder the working folder). `Start-Process -ArgumentList` with an array joins arguments without quotes, so pass one string with explicit quotes around paths with spaces (`Agent Kit`). Then drive the API as the page does:
   - `GET http://127.0.0.1:4747/api/runs`: the **Run** with `status_text` «Работает».
   - `POST /api/stop` with `{"pid": <root_pid>, "started_at": <started_at>}`: `outcome` is `stopped`.
   - `GET /api/runs` again, as a page refresh does: the same **Run** «Остановлен»; `http://localhost:<port>` no longer answers.
   - A second `serve_without_browser.py` prints «Порт 4747 занят…» and exits 1.
5. **Clean up.** End the page server and everything the project started; ports 4747 and the project's port are free.

**Runs** started as administrator cannot be produced on the author's machine: UAC is off there (`EnableLUA = 0`). The service tests on the fake adapter cover them; a UAC prompt is the author's to answer, so trigger none.

