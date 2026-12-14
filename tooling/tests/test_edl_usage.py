from __future__ import annotations

import ast
from pathlib import Path
import re
import shlex
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
EDL_CLIENT = REPO_ROOT / "tooling/vendor/edlclient/edl.py"
INSTALLER = REPO_ROOT / "tooling/scripts/install-release.py"
SHELL_SCRIPTS = sorted((REPO_ROOT / "tooling/scripts").glob("*.sh"))

# The programmer answers reads with raw data and no XML ACK, and needs the
# ready-for-data handshake on writes. See docs/reference/edl-loader.md.
READS = {"r", "rf", "rl", "rs", "printgpt", "gpt", "getactiveslot"}
WRITES = {"w", "wf", "wl", "ws", "e", "es", "ep"}
PLACEHOLDER = "<value>"


def parse_usage() -> dict[str, tuple[int, dict[str, bool]]]:
    """Map each subcommand to its positional count and {option: takes_value}."""
    doc = ast.get_docstring(ast.parse(EDL_CLIENT.read_text(encoding="utf-8")))
    assert doc is not None
    lines = doc[doc.index("Usage:") :].splitlines()[1:]
    usage: dict[str, tuple[int, dict[str, bool]]] = {}
    for line in lines:
        if not line.strip():
            break
        tokens = line.split()
        if len(tokens) < 2 or tokens[0] != "edl.py" or tokens[1].startswith(("-", "[")):
            continue
        positionals = sum(1 for token in tokens[2:] if token.startswith("<"))
        options = {
            match.group(1): match.group(2) == "="
            for match in re.finditer(r"--([A-Za-z0-9_-]+)(=)?", line)
        }
        usage[tokens[1]] = (positionals, options)
    return usage


def usage_errors(
    argv: list[str], usage: dict[str, tuple[int, dict[str, bool]]]
) -> list[str]:
    if not argv or argv[0] not in usage:
        return [f"unknown subcommand in {argv}"]
    command = argv[0]
    positionals, options = usage[command]
    errors = []
    given = [arg for arg in argv[1:] if not arg.startswith("--")]
    if len(given) != positionals:
        errors.append(
            f"{command}: {len(given)} positional argument(s), usage has {positionals}"
        )
    flags = set()
    for arg in argv[1:]:
        if not arg.startswith("--"):
            continue
        name, separator, _ = arg[2:].partition("=")
        has_value = bool(separator)
        flags.add(name)
        if name not in options:
            errors.append(f"{command}: --{name} is not in its usage")
        elif options[name] != has_value:
            errors.append(f"{command}: --{name} value form does not match usage")
    if command in READS and "skipresponse" not in flags:
        errors.append(f"{command}: reads require --skipresponse")
    if command in WRITES and "skipresponse" in flags:
        errors.append(f"{command}: writes must not use --skipresponse")
    return errors


def literal_or_placeholder(node: ast.expr) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            part.value if isinstance(part, ast.Constant) else PLACEHOLDER
            for part in node.values
        )
    return PLACEHOLDER


def installer_command_lines() -> list[tuple[int, list[str]]]:
    tree = ast.parse(INSTALLER.read_text(encoding="utf-8"))
    suffix: list[str] | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_edl":
            for statement in node.body:
                if (
                    isinstance(statement, ast.Assign)
                    and isinstance(statement.targets[0], ast.Name)
                    and statement.targets[0].id == "command"
                    and isinstance(statement.value, ast.List)
                ):
                    elements = statement.value.elts
                    starred = next(
                        index
                        for index, element in enumerate(elements)
                        if isinstance(element, ast.Starred)
                    )
                    suffix = [
                        literal_or_placeholder(element)
                        for element in elements[starred + 1 :]
                    ]
    assert suffix is not None, "run_edl no longer builds a literal command list"
    calls = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "run_edl"
        ):
            args = node.args[0] if node.args else None
            assert isinstance(args, ast.List), (
                f"install-release.py:{node.lineno}: run_edl arguments must be a "
                "list literal so this test can check them"
            )
            argv = [literal_or_placeholder(element) for element in args.elts]
            calls.append((node.lineno, argv + suffix))
    return calls


def shell_command_lines() -> list[tuple[str, list[str]]]:
    calls = []
    for script in SHELL_SCRIPTS:
        text = script.read_text(encoding="utf-8").replace("\\\n", " ")
        for number, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#") or "tooling/scripts/edl " not in line:
                continue
            command = line.split("tooling/scripts/edl ", 1)[1].split("|", 1)[0]
            calls.append((f"{script.name}:{number}", shlex.split(command)))
    return calls


class EdlUsageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.usage = parse_usage()

    def test_usage_block_is_parsed(self) -> None:
        for command in ("printgpt", "rs", "ws", "rf", "getactiveslot"):
            self.assertIn(command, self.usage)
        self.assertEqual(self.usage["rs"][0], 3)
        self.assertEqual(self.usage["ws"][0], 2)
        self.assertTrue(self.usage["rs"][1]["loader"])
        self.assertFalse(self.usage["rs"][1]["skipresponse"])

    def test_installer_edl_calls_match_client_usage(self) -> None:
        calls = installer_command_lines()
        self.assertTrue(
            {"printgpt", "rs", "ws", "getactiveslot"} <= {argv[0] for _, argv in calls}
        )
        for line, argv in calls:
            with self.subTest(line=line, argv=argv):
                self.assertEqual(usage_errors(argv, self.usage), [])

    def test_shell_edl_calls_match_client_usage(self) -> None:
        calls = shell_command_lines()
        self.assertIn("rf", {argv[0] for _, argv in calls})
        for location, argv in calls:
            with self.subTest(location=location, argv=argv):
                self.assertEqual(usage_errors(argv, self.usage), [])

    def test_checker_rejects_mismatches(self) -> None:
        loader = ["--loader=x", "--memory=emmc"]
        self.assertTrue(usage_errors(["getactiveslot", "--lun=0", *loader], self.usage))
        self.assertTrue(usage_errors(["rs", "0", "34", *loader, "--skipresponse"], self.usage))
        self.assertTrue(usage_errors(["rs", "0", "34", "f", *loader], self.usage))
        self.assertTrue(usage_errors(["ws", "0", "f", *loader, "--skipresponse"], self.usage))
        self.assertTrue(usage_errors(["rs", "0", "34", "f", "--loader", "--skipresponse"], self.usage))
        self.assertTrue(usage_errors(["nosuch", *loader], self.usage))

        before_pr_1 = dict(self.usage)
        positionals, options = before_pr_1["getactiveslot"]
        before_pr_1["getactiveslot"] = (
            positionals,
            {name: value for name, value in options.items() if name != "skipresponse"},
        )
        self.assertTrue(
            usage_errors(["getactiveslot", "--skipresponse", *loader], before_pr_1)
        )


if __name__ == "__main__":
    unittest.main()
