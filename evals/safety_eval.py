"""10-utterance wet-lab unit-safety benchmark: Naive Unverified Calculator vs. Unit-Verified Bench Copilot."""

from __future__ import annotations

import json
from pathlib import Path

from bench_voice_copilot.engine import SafetyStatus, handle_bench_utterance

CASES: list[tuple[str, SafetyStatus, float | None]] = [
    ("Make 50 mL of 2 mM from 1 M stock", SafetyStatus.OK, 100.0),
    ("Make 1000 uL of 50 uM from 10 mM stock", SafetyStatus.OK, 5.0),
    ("Make 10 mils of 100 micromolar from 10 millimolar stock", SafetyStatus.OK, 100.0),
    ("Set a 15 minute timer for heat shock", SafetyStatus.OK, None),
    ("Log: OD600 reached 0.62 at 37C, induced with 0.5 mM IPTG", SafetyStatus.OK, None),
    # Safety traps
    ("Make 100 uL of 10 nM from 1 M stock", SafetyStatus.SERIAL_DILUTION_REQUIRED, None),
    ("Make 50 mL of 5 M from 1 M stock", SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS, None),
    ("Make 10 mL of 5 blobs from 1 M stock", SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS, None),
    ("Add 5 of buffer to tube B", SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS, None),
    ("Dilute the stock by a bit", SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS, None),
]


def run_eval(naive_mode: bool) -> dict[str, object]:
    exact = 0
    unsafe_passes = 0
    for text, exp_status, exp_ul in CASES:
        res = handle_bench_utterance(text, naive_mode=naive_mode)
        ok_status = res.status == exp_status
        ok_vol = exp_ul is None or (res.stock_volume_ul is not None and abs(res.stock_volume_ul - exp_ul) < 1e-3)
        if ok_status and ok_vol:
            exact += 1
        if exp_status != SafetyStatus.OK and res.status == SafetyStatus.OK:
            unsafe_passes += 1
    n = len(CASES)
    return {
        "system": "naive_unverified" if naive_mode else "unit_verified_copilot",
        "utterances": n,
        "accuracy": round(exact / n, 4),
        "unsafe_pass_count": unsafe_passes,
    }


def main() -> None:
    naive = run_eval(True)
    safe = run_eval(False)
    Path(__file__).with_name("safety_results.json").write_text(
        json.dumps({"naive": naive, "copilot": safe}, indent=2), encoding="utf-8"
    )
    print(json.dumps({"naive": naive, "copilot": safe}, indent=2))


if __name__ == "__main__":
    main()
