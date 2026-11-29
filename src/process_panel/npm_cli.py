"""Reading an npm process's command line: is it npm, and which script does it run."""

from pathlib import PureWindowsPath

COMMANDS = frozenset(
    {
        "access", "adduser", "audit", "bugs", "cache", "ci", "completion", "config", "dedupe", "deprecate",
        "diff", "dist-tag", "docs", "doctor", "edit", "exec", "explain", "explore", "find-dupes", "fund",
        "get", "help", "help-search", "init", "install", "install-ci-test", "install-test", "link", "ll",
        "login", "logout", "ls", "org", "outdated", "owner", "pack", "ping", "pkg", "prefix", "profile",
        "prune", "publish", "query", "rebuild", "repo", "restart", "root", "run", "sbom", "search", "set",
        "shrinkwrap", "star", "stars", "start", "stop", "team", "test", "token", "undeprecate", "uninstall",
        "unpublish", "unstar", "update", "version", "view", "whoami",
    }
)  # fmt: skip
"""npm's commands, from npm 11's `lib/utils/cmd-list.js`."""

ALIASES = {
    "author": "owner", "home": "docs", "issues": "bugs", "info": "view", "show": "view", "find": "search",
    "add": "install", "unlink": "uninstall", "remove": "uninstall", "rm": "uninstall", "r": "uninstall",
    "un": "uninstall", "rb": "rebuild", "list": "ls", "ln": "link", "create": "init", "i": "install",
    "it": "install-test", "cit": "install-ci-test", "up": "update", "c": "config", "s": "search",
    "se": "search", "tst": "test", "t": "test", "ddp": "dedupe", "v": "view", "run-script": "run",
    "clean-install": "ci", "clean-install-test": "install-ci-test", "x": "exec", "why": "explain",
    "la": "ll", "verison": "version", "ic": "ci", "innit": "init", "in": "install", "ins": "install",
    "inst": "install", "insta": "install", "instal": "install", "isnt": "install", "isnta": "install",
    "isntal": "install", "isntall": "install", "install-clean": "ci", "isntall-clean": "ci", "hlep": "help",
    "dist-tags": "dist-tag", "upgrade": "update", "udpate": "update", "rum": "run", "sit": "install-ci-test",
    "urn": "run", "ogr": "org", "add-user": "adduser",
}  # fmt: skip
"""npm's command aliases, from the same file."""

SHORTHAND_SCRIPTS = {
    "start": "start",
    "stop": "stop",
    "restart": "restart",
    "test": "test",
    "install-test": "test",
    "install-ci-test": "test",
}
"""Commands that run a script themselves, and that script: `npm start` runs `start`, `npm cit` runs `test`."""

FLAGS_WITH_VALUE = frozenset({"--prefix", "-C", "--workspace", "-w", "--userconfig", "--cache", "--loglevel", "--script-shell"})
"""Common npm flags whose value comes as the next argument (`--prefix web`)."""


def _is_npm_cli(arg: str) -> bool:
    """npm is recognised by `npm-cli.js`, not by the node path, so volta and fnm shims work too."""
    return PureWindowsPath(arg).name.lower() == "npm-cli.js"


def script_of(cmdline: tuple[str, ...]) -> str | None:
    """The script an npm process runs; None for a process that is not npm or runs no script (`npm install`).

    The script is the argument after `run` / `run-script`; for a shorthand such
    as `npm start` or `npm t`, the script that shorthand runs.
    """
    cli_index = next((i for i, arg in enumerate(cmdline) if _is_npm_cli(arg)), None)
    if cli_index is None:
        return None
    args = cmdline[cli_index + 1 :]
    if "--" in args:
        args = args[: args.index("--")]
    words = _words(args)
    for i, word in enumerate(words):
        command = ALIASES.get(word, word)
        if command not in COMMANDS:
            continue  # the value of a flag missing from FLAGS_WITH_VALUE, such as `--registry <url>`
        if command == "run":
            return words[i + 1] if i + 1 < len(words) else None
        return SHORTHAND_SCRIPTS.get(command)
    return None


def _words(args: tuple[str, ...]) -> list[str]:
    """Arguments without flags and without the values of `FLAGS_WITH_VALUE`."""
    words = []
    skip_value = False
    for arg in args:
        if skip_value:
            skip_value = False
        elif arg in FLAGS_WITH_VALUE:
            skip_value = True
        elif not arg.startswith("-"):
            words.append(arg)
    return words
