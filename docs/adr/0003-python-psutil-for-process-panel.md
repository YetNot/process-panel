---
status: accepted
---

# The Panel is written in Python + psutil

The riskiest part of the **Panel** is low-level Windows work: reading another process's working directory ([ADR-0001](./0001-discover-runs-from-live-processes.md)), building a **Run**'s tree, finding its **Run ports** and performing a **Stop**. We chose Python 3.13 + `psutil` because the library does all of this itself and is long proven on Windows, leaving our code as domain logic. The web page runs on FastAPI, `panel` is installed with `uv tool install`, tests use `pytest`. This ADR supersedes [ADR-0002](./0002-dotnet-for-process-panel.md).

## Considered Options

Python + `psutil` and Node + `koffi` were compared on the same test **Runs**: two **Runs** of one **Project**, a **Run** started from a subfolder, a nested `npm run`, and a **Run** without a port. Both gave the same correct result, **Stop** included.

- **Python 3.13 + psutil + FastAPI**: chosen. Working directory, process tree, ports and termination come from the library, and missing access is a clear `AccessDenied` exception. Shorter code (83 lines vs 121 for Node). Downsides: the full command start takes ~270 ms, and Python must be installed.
- **Node 24 + TypeScript + koffi**: rejected. Starts faster (~80 ms), shares the page's language and the served **Projects**' world. But the working directory and command line have to be read at undocumented offsets in process memory, and ports parsed from `netstat` text. A wrong offset yields garbage rather than a clear error, at the **Panel**'s most important spot.
- **C#/.NET 10 + ASP.NET Core**: rejected, though chosen first, before the stacks were compared ([ADR-0002](./0002-dotnet-for-process-panel.md)). Gives a single `panel.exe`, and P/Invoke is sturdier than FFI in Node. But the system code is still hand-written, as in Node, with no ready equivalent of `psutil`.
- **Go**: rejected without a comparison. Gives a single `.exe` and simple system calls through `x/sys/windows`, but the system code is hand-written too, and the language is new to the author.

## Consequences

- With `psutil` on Windows, asking for `ppid` of every process at once costs about a second. Iterate processes by name only and fetch parents and details for `node.exe` alone; then `panel` takes ~50 ms.
- `panel` needs Python and uv installed. There is no single `.exe`.
