"""Tests for agent modes / system prompts."""

from __future__ import annotations

from termai.prompts import MODES, build_system_prompt


def test_all_modes_build() -> None:
    for mode in MODES:
        prompt = build_system_prompt(mode, "/tmp/work", "Linux")
        assert "/tmp/work" in prompt
        assert "Linux" in prompt
        assert len(prompt) > 200


def test_unknown_mode_falls_back() -> None:
    prompt = build_system_prompt("does-not-exist", "/tmp", "Linux")
    assert "cyberai" in prompt.lower()


def test_hacker_mode_has_ethics() -> None:
    prompt = build_system_prompt("hacker", "/tmp", "Linux")
    lowered = prompt.lower()
    assert "authoriz" in lowered
    assert "refuse" in lowered


def test_reverse_mode_mentions_ghidra() -> None:
    prompt = build_system_prompt("reverse", "/tmp", "Linux")
    assert "ghidra" in prompt.lower()
