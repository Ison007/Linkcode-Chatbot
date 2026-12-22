# 02 — Model Card (`Linkcode-LLM v1`)

- **Base Model:** Qwen3-4B (configured in `training/configs/sft_v1.yaml`; `max_seq_length: 6144`, thinking mode `OFF`)
- **Fine-Tuning Method:** QLoRA 4-bit NF4 SFT (assistant-only loss, `packing: false`)
- **Training Data (Mode 1):** `data/training/mode1_sft/train.jsonl` (534 rows), `val.jsonl` (50 rows), zero leakage vs `data/eval_locked/locked_100q.jsonl` (100 rows)
- **Serving Format:** GGUF `Q4_K_M` via Ollama (`serving/ollama/Modelfile.linkcode-v1`, `num_ctx 6144`, `temperature 0.0`, strict JSON schema)
- **Output Contract:** `{"reply": str, "cited_ids": list[str], "abstain": bool, "action_hint": enum}`
- **Night-Time Training Status:** Pending — run `training/notebooks/01_base_model_benchmark.ipynb`, `02_train_qlora_sft.ipynb`, and `03_eval_and_gguf_export.ipynb` on Kaggle T4/P100.
- **Post-Training Metrics:** TBD after running `evals/run_100q_eval.py`.
