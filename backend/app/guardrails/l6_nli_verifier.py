"""Optional Week 3 Multilingual NLI entailment verifier (mDeBERTa-v3-base-mnli-xnli).

Disabled by default (FEATURE_ENABLE_NLI=false) so weak CPUs don't pay ~200-400ms or download 560 MB.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class NLIResult:
    enabled: bool
    passed: bool
    label: str
    contradiction_prob: float


class MultilingualNLIVerifier:
    def __init__(self, model_name: str = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli", enabled: bool = False) -> None:
        self.model_name = model_name
        self.enabled = enabled
        self._pipe = None

    def _load(self) -> None:
        if self._pipe is not None or not self.enabled:
            return
        from transformers import pipeline

        self._pipe = pipeline("zero-shot-classification", model=self.model_name)

    def check_entailment(self, premise: str, hypothesis: str, *, max_contradiction: float = 0.75) -> NLIResult:
        if not self.enabled:
            return NLIResult(enabled=False, passed=True, label="skipped", contradiction_prob=0.0)
        self._load()
        res = self._pipe(
            sequences=f"Premise: {premise}\nClaim: {hypothesis}",
            candidate_labels=["entailed", "neutral", "contradicted"],
        )
        scores = dict(zip(res["labels"], res["scores"]))
        contra = float(scores.get("contradicted", 0.0))
        top_label = str(res["labels"][0])
        return NLIResult(
            enabled=True,
            passed=(contra < max_contradiction),
            label=top_label,
            contradiction_prob=round(contra, 4),
        )
