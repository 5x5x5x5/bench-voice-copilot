"""Tests for bench-voice-copilot dilution math and unit-safety guardrails."""

from __future__ import annotations

from evals.safety_eval import run_eval


def test_copilot_catches_all_unit_and_pipette_hazards() -> None:
    naive = run_eval(True)
    safe = run_eval(False)
    assert safe["accuracy"] == 1.0
    assert safe["unsafe_pass_count"] == 0
    assert naive["unsafe_pass_count"] == 5
