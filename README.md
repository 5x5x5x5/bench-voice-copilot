# bench-voice-copilot — Hands-Free Wet-Lab Dilution & Protocol Copilot

Bonus **Stop 9 (DIY Bio / `tridiybio`, bridging the `duck` Pipecat voice pipeline seam)** — answering the physical-world AI question: *"Can he build a hands-free voice/state-machine assistant for a wet-lab bench where a hallucinated unit or 1,000× `µL`/`mL` error ruins an experiment?"*

## Automated vs. Stays Human
- **Automated:** Spoken command parsing (`C1·V1 = C2·V2`), deterministic SI unit normalization (`nM`/`µM`/`mM`/`M`, `µL`/`mL`/`L`), sub-microliter pipette floor guard (`< 0.5 µL` → serial dilution), hands-free countdown timers, and structured ELN event logging.
- **Stays Human (Bench Biologist):** Physical pipetting, reagent verification, biosafety judgment, and approving serial-dilution plans.

## Safety Benchmark (`evals/safety_eval.py`, 10 Spoken Utterances)

| Metric | Naive Unverified Calculator | Unit-Verified Bench Copilot |
|---|---:|---:|
| Command & Math Accuracy | 40.0% | **100.0%** |
| **Unsafe / Ambiguous Commands Passed** | **5 / 5** | **0 / 5** |

## Where It Fails
- Acoustic ASR errors in noisy fume hoods (e.g., transcribing `"15 mM"` as `"50 mM"`) require voice read-back confirmation before pipetting (paired with `duck`'s barge-in loop).
- Mass-to-molar conversions (`mg/mL` ↔ `mM`) require the compound's molecular weight; omitted MW intentionally refuses rather than guessing.

## Build Time
- **Hours to build (v0.1):** ~0.7 hours.
