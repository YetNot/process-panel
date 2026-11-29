# Process Panel

One place to see which local npm projects are running and which ports they hold, and to stop any of those runs. The author speaks Russian; the Russian name of each term follows it in parentheses.

## Language

**Panel** (Панель):
The tool that shows every current **Run** and stops them. The same **Panel** is available in the terminal and on a local web page.
_Avoid_: dashboard, monitor, process manager

**Project** (Проект):
A folder with a `package.json` from which npm scripts are run. It exists whether or not it is running.
_Avoid_: app, service, repository

**Run** (Запуск):
A live process tree rooted at the outermost npm-script process (`npm run <script>` or a shorthand such as `npm start`) in a **Project** folder. Nested npm scripts belong to the same **Run**; the terminal the command was typed in does not. An npm command that runs no script (`npm install`, `npm exec`) is not a **Run**, though a script it starts is. One **Project** can have several **Runs** at once.
_Avoid_: process, server, site, instance, session

**Run status** (Статус запуска):
The state of a **Run** on the **Panel** web page: running or stopped. Stopped means the **Stop** was made from that page and the **Run ports** are free.
_Avoid_: state, alive/dead

**Run port** (Порт запуска):
A TCP port that any process in a **Run**'s tree listens on. A **Run** may have no **Run ports**.
_Avoid_: address, endpoint

**Stop** (Остановка):
Ending a **Run**'s whole process tree, after which its **Run ports** are free.
_Avoid_: kill, shutdown, close

**Forgotten run** (Забытый запуск):
A **Run** the user considers unneeded. The user decides this; the **Panel** does not compute it.
_Avoid_: hung, dead, idle
