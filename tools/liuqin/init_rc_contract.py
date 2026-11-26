#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only checks for the liuqin wrapper's Android init/shell boundary.

This is not a replacement for Android's host_init_verifier. It checks the
tokenizer boundary, property expansion and inert shell syntax before packaging.
The tests independently witness tokenization using AOSP's native tokenizer.
Nothing here loads modules, accesses a device or executes a supplied script.
"""
from dataclasses import dataclass
import subprocess


class RcContractError(ValueError):
    pass


@dataclass(frozen=True)
class RcLine:
    number: int
    args: tuple[str, ...]


def tokenize(text):
    """Tokenize the wrapper like init, but reject an unterminated quoted token.

    In particular, a backslash INSIDE a double-quoted span is literal. shlex
    and JSON quoting do not have Android init's semantics and are not used.
    """
    if not isinstance(text, str) or "\0" in text:
        raise RcContractError("literal NUL-free init text required")
    source = text + "\n"
    i, line = 0, 1
    args, result = [], []
    while i < len(source):
        char = source[i]
        if char in " \t\r":
            i += 1
            continue
        if char == "#":
            i = source.index("\n", i)
            continue
        if char == "\n":
            if args:
                result.append(RcLine(line, tuple(args)))
                args.clear()
            line += 1
            i += 1
            continue
        token, start = [], line
        while i < len(source) and source[i] not in " \t\r\n":
            char = source[i]
            if char == '"':
                i += 1
                end = source.find('"', i)
                if end < 0:
                    raise RcContractError(f"line {start}: unterminated quoted token")
                token.append(source[i:end])
                # init does not count newlines inside its quoted-copy loop.
                i = end + 1
            elif char == "\\":
                i += 1
                if i >= len(source):
                    break
                char = source[i]
                if char == "\r" and source[i:i + 2] == "\r\n":
                    i += 1
                    char = "\n"
                if char == "\n":
                    line += 1
                    i += 1
                    while i < len(source) and source[i] in " \t":
                        i += 1
                else:
                    token.append({"n": "\n", "r": "\r", "t": "\t"}.get(char, char))
                    i += 1
            else:
                token.append(char)
                i += 1
        args.append("".join(token))
    if args:
        raise RcContractError("arguments left at EOF")
    return result


def expand_props(value, properties=None):
    """AOSP ExpandProps semantics for vendor API >= R; no device properties."""
    properties = properties or {}
    result, i = [], 0
    while i < len(value):
        if value[i] != "$":
            result.append(value[i])
            i += 1
            continue
        i += 1
        if i == len(value):
            break
        if value[i] == "$":
            result.append("$")
            i += 1
            continue
        if value[i] != "{":
            raise RcContractError("deprecated/unescaped property syntax: " + value[i:])
        end = value.find("}", i + 1)
        if end < 0:
            raise RcContractError("unterminated ${property}")
        name, separator, default = value[i + 1:end].partition(":-")
        if not name:
            raise RcContractError("empty property name")
        selected = properties.get(name, "")
        if not selected:
            if not separator or not default:
                raise RcContractError("property is unavailable: " + name)
            selected = default
        result.append(selected)
        i = end + 1
    return "".join(result)


def init_word(value):
    """Encode ONE init token, including literal shell quotes and backslashes."""
    if any(char in value for char in "\0\n\r"):
        raise RcContractError("single-line init argument required")
    # Close a quoted span, copy a quote via an UNQUOTED escape, then reopen.
    return '"' + value.replace('"', '"\\""') + '"'


def exec_shell_word(shell):
    # exec/exec_background expand once in RunBuiltinFunction, then again in
    # Service::RunService -> ExpandArgsAndExecv (witnessed in shipped init).
    return init_word(shell.replace("$", "$$$$"))


def check_shell_syntax(shell):
    result = subprocess.run(["bash", "-n"], input=shell, text=True,
                            capture_output=True, timeout=10)
    if result.returncode:
        raise RcContractError("shell syntax failed: " + result.stderr.strip())


def validate(text, properties=None):
    lines = tokenize(text)
    section = None
    actions, imports, services, shell_commands = [], [], [], []

    def check_command(command, row, passes):
        if "-c" not in command or command[0] not in ("/vendor/bin/sh", "/system/bin/sh"):
            return
        index = command.index("-c")
        if len(command) != index + 2:
            raise RcContractError(f"line {row.number}: shell -c is not ONE argument")
        script = command[index + 1]
        check_shell_syntax(script)
        shell_commands.append({"line": row.number, "script": script,
                               "property_expansion_passes": passes})

    for row in lines:
        args = row.args
        keyword = args[0]
        if keyword == "on":
            if len(args) < 2:
                raise RcContractError(f"line {row.number}: missing action trigger")
            actions.append(" ".join(args[1:]))
            section = "action"
        elif keyword == "import":
            if len(args) != 2:
                raise RcContractError(f"line {row.number}: invalid import")
            imports.append(args[1])
            section = None
        elif keyword == "service":
            if len(args) < 3 or args[1] in services:
                raise RcContractError(f"line {row.number}: invalid/duplicate service")
            services.append(args[1])
            command = [args[2], *(expand_props(arg, properties) for arg in args[3:])]
            check_command(command, row, 1)
            section = "service"
        elif section is None:
            raise RcContractError(f"line {row.number}: command outside section")
        elif section == "action":
            expanded = [args[0], *(expand_props(arg, properties) for arg in args[1:])]
            if keyword not in ("exec", "exec_background"):
                continue
            try:
                begin = expanded.index("--") + 1
            except ValueError:
                begin = 1
            if begin >= len(expanded):
                raise RcContractError(f"line {row.number}: exec has no executable")
            command = [expanded[begin], *(expand_props(arg, properties)
                                         for arg in expanded[begin + 1:])]
            check_command(command, row, 2)
    return {"lines": len(lines), "actions": actions, "imports": imports,
            "services": services, "shell_commands": shell_commands,
            "scope": "wrapper-tokenization/expansion/inert-shell-syntax-only",
            "device_operations": False, "runtime_validated": False}
