# Runs are found from live processes; there is no Project registry

The **Panel** keeps no list of **Projects**: it looks for npm scripts among live processes and takes the **Project** from the working directory of the outermost npm process. The command line will not do: `npm-cli.js run dev` or `npm-cli.js start` carries no path to the **Project**, and child processes often use relative paths (`node server.js`). A registry was rejected because the **Panel** exists to find **Forgotten runs**, and nobody registers what they are going to forget.

## Consequences

- The **Panel** does not show **Projects** that are not running. One exception: while `panel web` runs, it remembers in memory the **Runs** stopped from its page and shows them with **Run status** stopped. This is not a registry: the memory is gone once `panel web` closes.
- Reading another process's working directory on Windows takes system calls. The stack choice depends on this, see [ADR-0003](./0003-python-psutil-for-process-panel.md).
- Without administrator rights the **Panel** can neither read the working directory of a process started as administrator nor stop it. Such **Runs** are still listed, and a **Stop** on one makes Windows ask for administrator rights (UAC) for that **Run** only.
