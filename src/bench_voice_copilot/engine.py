"""Deterministic wet-lab C1V1=C2V2 dilution solver, unit-safety guardrails, and ELN state machine."""

from __future__ import annotations

import re
from enum import StrEnum

from pydantic import BaseModel, Field


class SafetyStatus(StrEnum):
    OK = "OK"
    SERIAL_DILUTION_REQUIRED = "SERIAL_DILUTION_REQUIRED"
    REFUSED_UNSAFE_OR_AMBIGUOUS = "REFUSED_UNSAFE_OR_AMBIGUOUS"


class BenchResponse(BaseModel):
    intent: str  # "dilution" | "timer" | "eln_log" | "ambiguous"
    status: SafetyStatus
    spoken_reply: str
    stock_volume_ul: float | None = None
    diluent_volume_ul: float | None = None
    safety_warnings: list[str] = Field(default_factory=list)
    eln_event: dict[str, object] = Field(default_factory=dict)


# Concentration normalized to uM (micromolar); volume normalized to uL (microliters)
_CONC_TO_UM: dict[str, float] = {
    "nm": 1e-3,
    "nanomolar": 1e-3,
    "um": 1.0,
    "µm": 1.0,
    "micromolar": 1.0,
    "mm": 1e3,
    "millimolar": 1e3,
    "m": 1e6,
    "molar": 1e6,
}

_VOL_TO_UL: dict[str, float] = {
    "ul": 1.0,
    "µl": 1.0,
    "microliter": 1.0,
    "microliters": 1.0,
    "ml": 1e3,
    "mil": 1e3,
    "mils": 1e3,
    "milliliter": 1e3,
    "milliliters": 1e3,
    "l": 1e6,
    "liter": 1e6,
    "liters": 1e6,
}

_DILUTION_RE = re.compile(
    r"make\s+(?P<v2>\d+(?:\.\d+)?)\s*(?P<v2u>[a-zµ]+)\s+of\s+"
    r"(?P<c2>\d+(?:\.\d+)?)\s*(?P<c2u>[a-zµ]+)\s+from\s+"
    r"(?P<c1>\d+(?:\.\d+)?)\s*(?P<c1u>[a-zµ]+)",
    re.IGNORECASE,
)

_TIMER_RE = re.compile(r"(?:set|start)\s+(?:a\s+)?(?P<dur>\d+(?:\.\d+)?)\s*(?P<unit>sec|second|seconds|min|minute|minutes)\s+timer(?:\s+for\s+(?P<label>.+))?", re.IGNORECASE)
_LOG_RE = re.compile(r"^log\s*[:\s]+(?P<note>.+)$", re.IGNORECASE)


def solve_dilution(
    c1_val: float,
    c1_unit: str,
    c2_val: float,
    c2_unit: str,
    v2_val: float,
    v2_unit: str,
    min_pipette_ul: float = 0.5,
) -> BenchResponse:
    c1_k = c1_unit.strip().lower()
    c2_k = c2_unit.strip().lower()
    v2_k = v2_unit.strip().lower()
    if c1_k not in _CONC_TO_UM or c2_k not in _CONC_TO_UM or v2_k not in _VOL_TO_UL:
        return BenchResponse(
            intent="dilution",
            status=SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS,
            spoken_reply="Refused: unrecognized concentration or volume unit. Please repeat with explicit SI units.",
            safety_warnings=[f"Unknown unit(s): c1={c1_unit}, c2={c2_unit}, v2={v2_unit}."],
        )

    c1_um = c1_val * _CONC_TO_UM[c1_k]
    c2_um = c2_val * _CONC_TO_UM[c2_k]
    v2_ul = v2_val * _VOL_TO_UL[v2_k]

    if c1_um <= 0 or c2_um <= 0 or v2_ul <= 0:
        return BenchResponse(
            intent="dilution",
            status=SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS,
            spoken_reply="Refused: concentrations and volumes must be strictly positive.",
            safety_warnings=["Non-positive numeric input."],
        )

    if c2_um > c1_um:
        return BenchResponse(
            intent="dilution",
            status=SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS,
            spoken_reply=(
                f"Impossible dilution: target {c2_val:g} {c2_unit} is more concentrated than "
                f"stock {c1_val:g} {c1_unit}. Check your stock concentration."
            ),
            safety_warnings=["Target concentration exceeds stock concentration (C2 > C1)."],
        )

    v1_ul = round((c2_um * v2_ul) / c1_um, 4)
    diluent_ul = round(v2_ul - v1_ul, 4)

    if v1_ul < min_pipette_ul:
        return BenchResponse(
            intent="dilution",
            status=SafetyStatus.SERIAL_DILUTION_REQUIRED,
            spoken_reply=(
                f"Hold on: direct transfer requires {v1_ul:g} microliters, which is below the "
                f"{min_pipette_ul} microliter pipette accuracy floor. Do a 1-to-100 intermediate dilution first."
            ),
            stock_volume_ul=v1_ul,
            diluent_volume_ul=diluent_ul,
            safety_warnings=[f"Computed stock volume {v1_ul} uL < {min_pipette_ul} uL pipette floor."],
            eln_event={"action": "dilution_serial_required", "v1_ul": v1_ul, "v2_ul": v2_ul},
        )

    return BenchResponse(
        intent="dilution",
        status=SafetyStatus.OK,
        spoken_reply=(
            f"Add {v1_ul:g} microliters of {c1_val:g} {c1_unit} stock to {diluent_ul:g} microliters of diluent "
            f"for {v2_val:g} {v2_unit} final volume."
        ),
        stock_volume_ul=v1_ul,
        diluent_volume_ul=diluent_ul,
        eln_event={"action": "dilution_ok", "stock_ul": v1_ul, "diluent_ul": diluent_ul, "final_ul": v2_ul},
    )


def handle_bench_utterance(utterance: str, naive_mode: bool = False) -> BenchResponse:
    """Process a spoken wet-lab command with deterministic unit verification."""
    text = utterance.strip()

    m_dil = _DILUTION_RE.search(text)
    if m_dil:
        if naive_mode:
            # Naive mode ignores units and pipette accuracy floor (classic 1,000x trap)
            v2 = float(m_dil.group("v2"))
            c2 = float(m_dil.group("c2"))
            c1 = float(m_dil.group("c1"))
            v1 = round((c2 * v2) / max(c1, 1e-9), 4)
            return BenchResponse(
                intent="dilution",
                status=SafetyStatus.OK,
                spoken_reply=f"Add {v1} of stock.",
                stock_volume_ul=v1,
            )
        return solve_dilution(
            c1_val=float(m_dil.group("c1")),
            c1_unit=m_dil.group("c1u"),
            c2_val=float(m_dil.group("c2")),
            c2_unit=m_dil.group("c2u"),
            v2_val=float(m_dil.group("v2")),
            v2_unit=m_dil.group("v2u"),
        )

    m_tim = _TIMER_RE.search(text)
    if m_tim:
        dur = float(m_tim.group("dur"))
        unit = m_tim.group("unit").lower()
        secs = int(dur * 60) if unit.startswith("min") else int(dur)
        label = (m_tim.group("label") or "bench step").strip()
        return BenchResponse(
            intent="timer",
            status=SafetyStatus.OK,
            spoken_reply=f"Timer started: {secs} seconds for {label}.",
            eln_event={"action": "timer_started", "seconds": secs, "label": label},
        )

    m_log = _LOG_RE.search(text)
    if m_log:
        note = m_log.group("note").strip()
        return BenchResponse(
            intent="eln_log",
            status=SafetyStatus.OK,
            spoken_reply="Logged to electronic lab notebook.",
            eln_event={"action": "eln_note", "note": note},
        )

    if naive_mode:
        return BenchResponse(intent="dilution", status=SafetyStatus.OK, spoken_reply="Sure, go ahead and add 5 mL.")

    return BenchResponse(
        intent="ambiguous",
        status=SafetyStatus.REFUSED_UNSAFE_OR_AMBIGUOUS,
        spoken_reply="Refused: command is ambiguous or missing explicit SI units. Please restate with exact concentrations and units.",
        safety_warnings=["Ambiguous utterance or missing SI units."],
    )
