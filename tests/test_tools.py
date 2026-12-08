"""Tests for the termai tools layer."""

from __future__ import annotations

from pathlib import Path

import pytest

from termai import tools


def run(name, args, tmp_path, **kwargs):
    params = {
        "cwd": str(tmp_path),
        "confirm": None,
        "auto_approve": True,
        "allow_outside_cwd": False,
    }
    params.update(kwargs)
    return tools.execute_tool(name, args, **params)


def test_write_read_glob_list(tmp_path: Path) -> None:
    run("write_file", {"path": "pkg/a.txt", "content": "hello\nworld"}, tmp_path)
    listing = run("list_dir", {"path": "."}, tmp_path)
    assert "pkg/" in listing

    globbed = run("glob", {"pattern": "**/*.txt"}, tmp_path)
    assert "pkg/a.txt" in globbed

    content = run("read_file", {"path": "pkg/a.txt"}, tmp_path)
    assert "hello" in content
    assert "world" in content


def test_edit_file_unique(tmp_path: Path) -> None:
    run("write_file", {"path": "f.txt", "content": "a b a"}, tmp_path)
    result = run(
        "edit_file",
        {"path": "f.txt", "old_string": "a", "new_string": "X"},
        tmp_path,
    )
    assert result.startswith("Error:")  # ambiguous, two occurrences
    result = run(
        "edit_file",
        {"path": "f.txt", "old_string": "a", "new_string": "X", "replace_all": True},
        tmp_path,
    )
    assert result.startswith("Edited")
    content = run("read_file", {"path": "f.txt"}, tmp_path)
    assert "X b X" in content


def test_path_escape_blocked(tmp_path: Path) -> None:
    result = run("read_file", {"path": "../../etc/passwd"}, tmp_path)
    assert result.startswith("Error:")
    assert "outside working directory" in result


def test_path_escape_allowed(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    result = run(
        "read_file",
        {"path": str(outside)},
        tmp_path,
        allow_outside_cwd=True,
    )
    assert "secret" in result


def test_shell_runs(tmp_path: Path) -> None:
    result = run("run_shell", {"command": "echo hi"}, tmp_path)
    assert "hi" in result
    assert "exit code: 0" in result


def test_unknown_tool(tmp_path: Path) -> None:
    result = run("nope", {}, tmp_path)
    assert "Unknown tool" in result
