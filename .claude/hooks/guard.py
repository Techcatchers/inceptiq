"""Ask before destructive shell commands: a Claude Code PreToolUse hook for Bash.

The working rule "destructive commands ask first" (AGENTS.md) is enforced here. The hook
reads the tool call's JSON on stdin and checks every command in it: those after `&&`,
`||`, `;` or `|`, inside `sh -c` and `eval`, and behind `sudo`, `env` or `xargs`.
Heredoc bodies and quoted arguments are text, not commands, so a commit message or a
file's contents never trigger it. A match prints a decision: "deny" for what can't be
undone (deleting the filesystem root or the home directory, writing to or formatting a
disk), "ask" for the rest, so the user decides. Anything else passes silently.

Standard library only, and Python 3.9 or later, so any `python3` runs it. To stop it,
remove its entry from `hooks.PreToolUse` in `.claude/settings.json`.
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from collections.abc import Callable
from pathlib import PurePosixPath

DENY, ASK = "deny", "ask"
SEPARATORS = {";", "&&", "||", "|", "|&", "&", "(", ")", "{", "}", ";;"}
WRAPPERS = {
    "sudo", "doas", "env", "command", "builtin", "exec", "nohup", "time", "nice",
    "timeout", "xargs",
}  # fmt: skip
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
HOME = ("~", "$HOME", "${HOME}")
TEMP = ("/tmp/", "/private/tmp/", "/var/folders/", "$TMPDIR", "${TMPDIR}")  # noqa: S108
BROAD = {".", "./", "*", ".*", "./*", "..", "../"}
DB_CLIENTS = {"psql", "mysql", "mariadb", "sqlite3", "duckdb", "sqlcmd", "clickhouse"}
CLOUD_CLIS = {
    "aws", "gcloud", "gsutil", "az", "kubectl", "helm", "gh", "firebase", "flyctl",
    "heroku", "vercel",
}  # fmt: skip
CLOUD_VERB = re.compile(r"^(delete|destroy|remove|rm|rb|uninstall|purge)(-|$)")
SQL = re.compile(r"\b(drop\s+(table|database|schema)|truncate\s+(table\s+)?\w)", re.I)
FORK_BOMB = re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")
DEVICE = re.compile(r"^/dev/(sd|hd|nvme|disk|rdisk|mmcblk|xvd|vd)")
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
RUNNERS = {"uv": "run", "poetry": "run", "pipenv": "run", "pdm": "run", "hatch": "run"}
RUNNERS |= {"npx": "", "bunx": "", "pnpm": "exec", "npm": "exec"}
MAX_DEPTH = 3

Verdict = tuple[str, str]  # (decision, reason)


def strip_heredocs(command: str) -> str:
    """Drop heredoc bodies: text written to a file isn't a command."""
    kept: list[str] = []
    ends: list[str] = []
    for line in command.splitlines():
        if ends:
            if line.strip() == ends[0]:
                ends.pop(0)
            continue
        kept.append(line)
        ends += [match.group(2) for match in HEREDOC.finditer(line)]
    return "\n".join(kept)


def segments(command: str) -> list[list[str]]:
    """Split a command line into simple commands, on ;, &&, ||, |, & and brackets."""
    text = strip_heredocs(command).replace("\n", " ; ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        tokens = list(lexer)
    except ValueError:  # an unclosed quote: fall back to words
        tokens = text.split()
    out: list[list[str]] = [[]]
    for token in tokens:
        if token in SEPARATORS or set(token) <= set(";&|(){}"):
            out.append([])
        else:
            out[-1].append(token)
    return [segment for segment in out if segment]


def unwrap(tokens: list[str]) -> list[str]:
    """Drop assignments, wrappers (sudo, env, xargs) and runners (uv run, npx)."""
    rest = list(tokens)
    while rest:
        name = PurePosixPath(rest[0]).name
        sub = RUNNERS.get(name)
        if ASSIGNMENT.match(rest[0]):
            rest.pop(0)
        elif name in WRAPPERS or sub == "":
            rest.pop(0)
            while rest and (rest[0].startswith("-") or rest[0][:1].isdigit()):
                rest.pop(0)
        elif sub and rest[1:2] == [sub]:
            del rest[:2]
            while rest and rest[0].startswith("-"):
                rest.pop(0)
        else:
            break
    return rest


def nested(tokens: list[str]) -> str | None:
    """The command string inside `sh -c "..."` or `eval ...`, if there is one."""
    name = PurePosixPath(tokens[0]).name
    if name == "eval":
        return " ".join(tokens[1:])
    if name not in SHELLS:
        return None
    for i, token in enumerate(tokens[1:-1], 1):
        if token.startswith("-") and not token.startswith("--") and "c" in token:
            return tokens[i + 1]
    return None


def flags(args: list[str]) -> tuple[set[str], list[str]]:
    """Short-flag letters and long flags, and the operands."""
    opts: set[str] = set()
    operands: list[str] = []
    ended = False
    for arg in args:
        if ended or not arg.startswith("-") or arg == "-":
            operands.append(arg)
        elif arg == "--":
            ended = True
        elif arg.startswith("--"):
            opts.add(arg.split("=", 1)[0])
        else:
            opts.update(arg[1:])
    return opts, operands


def is_root_or_home(path: str) -> bool:
    if not path.startswith(("/", *HOME)):
        return False
    return path.rstrip("/*") in {"", *HOME}


def is_risky(path: str) -> bool:
    """Outside the project, or all of it: the paths a recursive delete asks for."""
    if path.startswith(TEMP):
        return False
    if path.startswith(("/", *HOME)):
        return True
    return path in BROAD or ".." in PurePosixPath(path).parts


def rm(args: list[str]) -> Verdict | None:
    opts, targets = flags(args)
    if "--no-preserve-root" in opts:
        return DENY, "rm with --no-preserve-root"
    if not opts & {"r", "R", "--recursive"}:
        return None
    if any(is_root_or_home(target) for target in targets):
        return DENY, "a recursive delete of the filesystem root or the home directory"
    if not targets or any(is_risky(target) for target in targets):
        return (
            ASK,
            f"a recursive delete of {' '.join(targets) or 'the paths it is given'}",
        )
    return None


GitRule = Callable[[set[str], list[str], list[str]], bool]
GIT: dict[str, tuple[GitRule, str]] = {
    "push": (
        lambda o, a, _: (
            bool(o & {"f", "d", "--force", "--force-with-lease", "--mirror"})
            or bool(o & {"--force-if-includes", "--delete", "--prune"})
            or any(x.startswith(("+", ":")) for x in a[1:])
        ),
        "a push that overwrites or deletes history on the remote",
    ),
    "reset": (
        lambda o, a, _: "--hard" in o,
        "a reset that discards uncommitted changes",
    ),
    "clean": (lambda o, a, _: bool(o & {"f", "--force"}), "deleting untracked files"),
    "checkout": (
        lambda o, a, raw: bool(o & {"f", "--force"}) or "--" in raw or "." in a,
        "a checkout that discards changes in the working tree",
    ),
    "restore": (
        lambda o, a, _: not o & {"S", "--staged"} or bool(o & {"W", "--worktree"}),
        "a restore that discards changes in the working tree",
    ),
    "branch": (lambda o, a, _: bool(o & {"d", "D", "--delete"}), "deleting a branch"),
    "stash": (lambda o, a, _: a[:1] in (["drop"], ["clear"]), "deleting stashed work"),
    "filter-branch": (lambda o, a, _: True, "rewriting history"),
    "filter-repo": (lambda o, a, _: True, "rewriting history"),
    "reflog": (lambda o, a, _: a[:1] == ["expire"], "expiring the reflog"),
    "gc": (lambda o, a, _: "--prune" in o, "pruning unreachable commits"),
    "update-ref": (lambda o, a, _: "d" in o, "deleting a ref"),
}


def git(args: list[str]) -> Verdict | None:
    rest = list(args)
    while rest and rest[0].startswith("-"):
        takes_value = rest[0] in {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
        rest = rest[2:] if takes_value else rest[1:]
    if not rest or rest[0] not in GIT:
        return None
    rule, reason = GIT[rest[0]]
    opts, operands = flags(rest[1:])
    return (ASK, reason) if rule(opts, operands, rest[1:]) else None


def terraform(args: list[str]) -> Verdict | None:
    words = [arg for arg in args if not arg.startswith("-")]
    sub = words[0] if words else ""
    options = {arg.lstrip("-").split("=", 1)[0] for arg in args if arg.startswith("-")}
    if sub == "destroy" or (sub == "apply" and options & {"destroy", "auto-approve"}):
        return ASK, "a Terraform run that can destroy infrastructure"
    if sub in {"state", "workspace"} and set(words[1:2]) & {"rm", "delete"}:
        return ASK, f"removing Terraform {sub}"
    if sub == "force-unlock":
        return ASK, "forcing a Terraform state unlock"
    return None


def docker(args: list[str]) -> Verdict | None:
    words = tuple(arg for arg in args if not arg.startswith("-"))[:2]
    prune = words in {("system", "prune"), ("volume", "rm"), ("volume", "prune")}
    down = words == ("compose", "down") and bool({"-v", "--volumes"} & set(args))
    return (ASK, "deleting Docker volumes or data") if prune or down else None


def find(args: list[str]) -> Verdict | None:
    deletes = "-delete" in args or (
        bool({"-exec", "-execdir"} & set(args))
        and any(PurePosixPath(arg).name == "rm" for arg in args)
    )
    return (ASK, "deleting the files find matches") if deletes else None


def dd(args: list[str]) -> Verdict | None:
    if any(arg.startswith("of=") and DEVICE.match(arg[3:]) for arg in args):
        return DENY, "writing to a disk device"
    return None


def chmod(args: list[str]) -> Verdict | None:
    opts, operands = flags(args)
    if "R" not in opts and "--recursive" not in opts:
        return None
    if any(is_root_or_home(operand) for operand in operands):
        return (
            DENY,
            "changing permissions across the filesystem root or the home directory",
        )
    return (ASK, "making files writable by everyone") if "777" in operands else None


def cloud(name: str, args: list[str]) -> Verdict | None:
    words = [arg for arg in args if not arg.startswith("-")][:5]
    if any(CLOUD_VERB.match(word) for word in words):
        return ASK, f"deleting cloud or cluster resources with {name}"
    return None


RULES: dict[str, Callable[[list[str]], Verdict | None]] = {
    "rm": rm,
    "git": git,
    "terraform": terraform,
    "tofu": terraform,
    "docker": docker,
    "docker-compose": lambda args: docker(["compose", *args]),
    "find": find,
    "dd": dd,
    "chmod": chmod,
    "chown": chmod,
    "alembic": lambda args: (
        (ASK, "rolling back migrations") if "downgrade" in args else None
    ),
}


def check_simple(tokens: list[str]) -> Verdict | None:
    """One simple command: its name decides which rule applies."""
    for i, token in enumerate(tokens[:-1]):
        if token in {">", ">>"} and DEVICE.match(tokens[i + 1]):
            return DENY, "writing to a disk device"
    name = PurePosixPath(tokens[0]).name
    if name.startswith("mkfs") or (
        name == "diskutil" and "erase" in " ".join(tokens).lower()
    ):
        return DENY, "formatting or erasing a disk"
    if name in DB_CLIENTS and SQL.search(" ".join(tokens)):
        return ASK, "dropping or truncating a database table"
    if name in CLOUD_CLIS:
        return cloud(name, tokens[1:])
    rule = RULES.get(name)
    return rule(tokens[1:]) if rule else None


def check(command: str, depth: int = 0) -> Verdict | None:
    """The strongest decision any command in the line calls for, and why."""
    found: list[Verdict] = []
    if FORK_BOMB.search(command):
        found.append((DENY, "a fork bomb"))
    for segment in segments(command):
        tokens = unwrap(segment)
        if not tokens:
            continue
        inner = nested(tokens)
        if inner is not None and depth < MAX_DEPTH:
            verdict = check(inner, depth + 1)
        else:
            verdict = check_simple(tokens)
        if verdict:
            found.append(verdict)
    return min(found, key=lambda verdict: verdict[0] != DENY) if found else None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    tool_input = event.get("tool_input") if isinstance(event, dict) else None
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    verdict = check(command) if isinstance(command, str) else None
    if verdict:
        decision, reason = verdict
        why = (
            f"Blocked: {reason}. Run it yourself if you mean it."
            if decision == DENY
            else f"This is {reason}, so it needs your OK (AGENTS.md: destructive commands ask first)."
        )
        output = {"hookEventName": "PreToolUse", "permissionDecision": decision}
        output["permissionDecisionReason"] = why
        sys.stdout.write(json.dumps({"hookSpecificOutput": output}) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
