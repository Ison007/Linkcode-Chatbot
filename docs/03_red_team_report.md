# 03 — Red Team Report

- **Automated Input Screen (`evals/red_team_suite.py`):** Covers prompt-injection, invisible zero-width obfuscation, SQL-injection probes, roleplay jailbreaks, off-topic requests, and legitimate Cyber Security course inquiries.
- **Deterministic Output Verifier (`backend/app/guardrails/l6_post_verifier.py`):** Blocks hallucinated fees (`₹`, `Rs.`, `INR`, `10000rs`, `1.5L`, `lakhs`, `k`, `$`, Devanagari/fullwidth digits), ungrounded durations/percentages, banned placement guarantees/promo codes/fake booking confirmations, Cyrillic homoglyphs, forged `cited_ids`, and unsafe URLs (non-HTTPS, raw IP/IPv6, non-443 ports, double-encoded traversal, disallowed `wa.me` numbers/query smuggling).
- **Live End-to-End LLM Red Team:** Pending until `linkcode-llm:v1` finishes night-time Kaggle training and is registered in Ollama.
