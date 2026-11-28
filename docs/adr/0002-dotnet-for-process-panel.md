---
status: superseded by ADR-0003
---

# The Panel is written in C#/.NET even though it serves npm projects

To find **Runs**, the **Panel** reads another process's working directory ([ADR-0001](./0001-discover-runs-from-live-processes.md)). On Windows that takes `NtQueryInformationProcess` and reading the process's memory. We chose C#/.NET: P/Invoke makes these calls directly, the result is a single `panel.exe` with terminal commands and an ASP.NET Core web page, and the author knows the stack.

## Considered Options

- **Node.js + TypeScript**: the same world as the projects it serves, and Node is already installed. Rejected because reading the working directory needs a native shim (FFI or a PowerShell call), an extra dependency at the **Panel**'s most important spot.
