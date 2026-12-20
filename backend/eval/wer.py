"""Word Error Rate (WER) evaluation using plain Levenshtein edit distance (no heavy deps)."""

from __future__ import annotations

import json
from pathlib import Path


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref = reference.lower().split()
    hyp = hypothesis.lower().split()
    if not ref:
        return 0.0 if not hyp else 1.0
    dp = list(range(len(hyp) + 1))
    for i, r_word in enumerate(ref, start=1):
        prev = dp[0]
        dp[0] = i
        for j, h_word in enumerate(hyp, start=1):
            temp = dp[j]
            cost = 0 if r_word == h_word else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = temp
    return dp[len(hyp)] / len(ref)


def main() -> int:
    fixtures_path = Path(__file__).resolve().parent / "fixtures.json"
    samples = json.loads(fixtures_path.read_text(encoding="utf-8"))["wer_samples"]
    scores = [word_error_rate(s["reference"], s["hypothesis"]) for s in samples]
    avg = sum(scores) / len(scores) if scores else 0.0
    for idx, score in enumerate(scores, start=1):
        print(f"sample {idx}: WER={score:.2%}")
    print(f"Average WER: {avg:.2%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
