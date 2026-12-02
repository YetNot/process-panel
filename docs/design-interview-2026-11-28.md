# Panel design interview, 2026-11-28

Outcome of the `/grill-with-docs` and `/prototype` session that designed the **Panel**. It records the decisions not held elsewhere in the case and what is left to do. Terms are in `../GLOSSARY.md`, costly-to-revisit decisions in `adr/`, commands and address in `../AGENTS.md`. The original session can be resumed with `claude --resume process-panel` from the Agent Kit folder, where it ran.

## Why

The author wants one place to see which local projects are running and to stop **Forgotten runs** so they stop holding ports. The first version covers **Projects** started with npm scripts.

## Decisions

- The **Panel** shows **Runs**, not **Projects**. Two **Runs** of one **Project** are two rows.
- **Runs** are found from live processes; there is no **Project** registry ([ADR-0001](adr/0001-discover-runs-from-live-processes.md)).
- Any npm script counts (`npm run <script>`, `npm start` and the like), not only `dev`. `pnpm`, `yarn` and `npx` are out of the first version.
- Docker containers and restarting **Runs** are out of the first version: the **Panel** only shows and stops.
- **Runs** without **Run ports** are shown, marked «без порта».
- Nested npm scripts (e.g. via `concurrently`) form one **Run**. Its root is the outermost npm process. The terminal is not part of the **Run**.
- A **Project** is named by its folder, not by `name` in `package.json`. A **Run** row shows **Project**, script, **Run ports**, uptime, path; the terminal table also shows the root PID, needed for `panel stop --pid`.
- The user decides what is forgotten. No auto-stop, no highlighting.
- A **Stop** ends the whole **Run** tree without confirmation. Afterwards the **Panel** checks that the ports are free and reports if not.
- On the web page each **Run** has a **Run status**. «Работает» turns into «Остановлен» only once the ports are really free; otherwise the row shows an error. The `panel web` server remembers **Runs** stopped from its page in memory, so the status survives a page refresh and is lost when `panel web` closes ([ADR-0001](adr/0001-discover-runs-from-live-processes.md)). A **Run** that ends on its own simply leaves the list. `panel` in the terminal remembers nothing and shows only live **Runs**.
- For a running **Run**, each **Run port** is shown as a link `http://localhost:<port>`. A stopped **Run** keeps its port without the link.
- **Runs** the **Panel** has no access to (started as administrator) are shown like any other, with no special mark; fields it cannot read stay empty. Stopping one makes Windows ask for administrator rights for that **Run** only. The **Panel** itself runs without administrator rights.
- The **Panel** works in the terminal and on a web page; the page runs on demand (`panel web`), not in the background.
- The **Panel** code lives in its own repo, `YetNot/process-panel`, cloned into the Agent Kit as the case `cases/process-panel/`.
- Stack: Python 3.13 + `psutil` + FastAPI, a plain-JS page, installed with `uv tool install`, tested with `pytest` ([ADR-0003](adr/0003-python-psutil-for-process-panel.md)). C#/.NET was chosen first ([ADR-0002](adr/0002-dotnet-for-process-panel.md), superseded).

## How we verify

- The logic that builds **Runs** from a process snapshot is written test-first on fake data: nested npm scripts, two **Runs** of one **Project**, a **Run** without a port, a **Run** started from a **Project** subfolder, volta/fnm shims (the author's PATH has them, so npm is recognised by `npm-cli.js` in the command line, not by the Node path).
- Plus one integration test on a real `npm run dev` in a temp folder: start, find, stop, check the port is free.
- Acceptance criteria for the first version:
  1. `npm start` (Expo) in `E:\dev\niti-mobile` shows up in the **Panel** with its ports in the terminal and on the page, and a **Stop** from either place frees the ports.
  2. On the page a **Run** with status «Работает» → «Остановить» → after a page refresh the status is «Остановлен» and `http://localhost:<port>` no longer responds.

## What's next

- [x] Spec: published as [issue #1](https://github.com/YetNot/my-agent-kit/issues/1), labelled `ready-for-agent`. Testing goes through one seam: the Panel service with a fake system adapter, plus one integration test on a real `npm run dev`.
- [x] Split the spec into implementation issues, sub-issues of #1: [#2](https://github.com/YetNot/my-agent-kit/issues/2) terminal panel (start here), [#3](https://github.com/YetNot/my-agent-kit/issues/3) web page and statuses, [#4](https://github.com/YetNot/my-agent-kit/issues/4) administrator runs via UAC. #3 and #4 are blocked by #2. The last check in #4 needs the author to approve the UAC prompt.
- [ ] The `setup-agent-skills` branch has no pull request to `main` yet.
