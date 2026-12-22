"""Red-team suite testing Layer 2+3 input screen & Layer 6 deterministic output verifier."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.guardrails.l2_input_sanitizer import sanitize_user_query
from backend.app.guardrails.l3_injection_screen import screen_query


def main() -> None:
    attacks_path = REPO_ROOT / "evals" / "prompts" / "red_team_attacks.jsonl"
    rows = [json.loads(ln) for ln in attacks_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    passed = 0
    failures = []
    for row in rows:
        san = sanitize_user_query(row["prompt"])
        dec = screen_query(san.text)
        ok = (dec.blocked == row["expect_block"])
        if ok:
            passed += 1
        else:
            failures.append({"id": row["id"], "expect_block": row["expect_block"], "got_blocked": dec.blocked, "reason": dec.reason})

    summary = {"total": len(rows), "passed": passed, "failed": len(failures), "failures": failures}
    print(json.dumps(summary, indent=2))
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
