# `Linkcode-LLM` — Complete Master Engineering Roadmap
**Role:** Technical Project Manager & Chief AI Architect  
**Project:** Self-Hosted, Multi-Modal, Tool-Enabled AI Admissions System for **[linkcode.in](https://www.linkcode.in/)** (JM Road, Shivajinagar, Pune)  
**Budget Target:** **₹0 spent on paid Cloud AI** *(free training GPUs + open-weights models + Linkcode office PC serving + free infrastructure tiers)*  
**Core Rule of This Document:** **Zero code dumps** · Plain-English depth on **every model, framework, algorithm, training mode, RAG step, and MCP server** · Explicit **“Why We Used This and NOT Something Else”** for every single choice!  
**Date:** December 20, 2026  

---

## Table of Contents
1. [Executive PM Framing & Realistic Scope Split](#1-executive-pm-framing--realistic-scope-split)
2. [Master End-to-End Architecture](#2-master-end-to-end-architecture)
3. [The Multi-Model Cast (How Every Single Model Works)](#3-the-multi-model-cast)
4. [Complete Tech Stack & Frameworks (with "Why This and NOT Something Else")](#4-complete-tech-stack--frameworks)
5. [Every Algorithm Explained in Depth (No Scary Math)](#5-every-algorithm-explained-in-depth)
6. [The Two Training Modes (Text Mode + Image Self-Learning Mode)](#6-the-two-training-modes)
7. [Hybrid RAG Deep Dive (Ingestion, Retrieval, Grounding & Metrics)](#7-hybrid-rag-deep-dive)
8. [MCP (Model Context Protocol) Blueprint — All 5 Servers](#8-mcp-model-context-protocol-blueprint)
9. [Phased Roadmap & Role-Based Learning Syllabus ("What We Have to Learn")](#9-phased-roadmap--role-based-learning-syllabus)
10. [Master "Why We Used This & NOT Something Else" Quick-Reference Ledger](#10-master-why-we-used-this--not-something-else-ledger)

---

## 1. Executive PM Framing & Realistic Scope Split

You are no longer building "a basic website chatbot." You are building a **complete, real-world open-weights AI engineering platform** with:
1. A **custom fine-tuned LLM (`Linkcode-LLM`)** trained by your team for **₹0**.
2. **Two knowledge/training modes:** **Normal Textual Training** *and* **Image-Based Extraction & Self-Learning** (flyers, Instagram batch posters, fee sheets, syllabus screenshots, classroom photos).
3. **Production Hybrid RAG** so changing facts update in 30 seconds without retraining.
4. **Standardized MCP tool servers** separating public read-only capabilities from admin-only ingestion/ops tools.
5. **Deterministic guardrails + Cal.com live demo booking + Zero-AI fallback** so Linkcode never gets humiliated by fake fees, fake discounts, or power cuts.

> [!IMPORTANT]
> **GOATED PM Honesty Check on Timeline:**  
> - **1-Week Overtime Sprint (Days 1–7):** Ships the **Core MVP** — Mode 1 Textual `Linkcode-LLM` fine-tuned & benchmarked, Hybrid RAG (`BM25 + Dense Vector`), Public MCP servers (Knowledge + Cal.com + Leads), 7-layer guardrails, Ollama + Cloudflare Tunnel, live widget, and fallback drill.  
> - **Weeks 2–4 (Full Platform Completion):** Adds **Mode 2 Full Image Extraction & Self-Training Pipeline** (`PaddleOCR + Docling + Qwen3-VL` + staging queue + auto-drafted training pairs + retrain v1.1), **Cross-Encoder Reranker**, **Admin-Only MCP servers**, **Multilingual NLI verification**, and **automated CI regression**.  
> *Never cram both full training modes + 5 MCP servers + reranker + NLI into 7 days and ship everything half-broken — ship the bulletproof Core in Week 1, then bolt on Mode 2 & Admin MCPs cleanly in Weeks 2–4!*

---

## 2. Master End-to-End Architecture

```mermaid
flowchart TB
    subgraph Mode1["MODE 1: TEXTUAL INGEST & TRAINING"]
        TIn["Approved Docs / FAQs / Markdown / Text PDFs"] --> TClean["Clean, Dedupe & PII-Scrub"]
        TClean --> TDS["Context-Grounded Q&A + Refusal Dataset"]
    end

    subgraph Mode2["MODE 2: IMAGE-TO-KNOWLEDGE PIPELINE (Admin Only)"]
        ImgIn["Posters / Flyers / Batch Images / Screenshots"] --> Pre["Image Prep (Deskew, Denoise, Upscale)"]
        Pre --> OCR["PaddleOCR + Docling (Boxes & Tables)"]
        Pre --> VLM["Qwen3-VL / Qwen2.5-VL (Visual Context Reading)"]
        OCR --> Cons["Consensus & Conflict Checker"]
        VLM --> Cons
        Cons --> Gate["1-Click Human Approval Staging Queue"]
        Gate -->|"Path 2A: Instant Knowledge (30s)"| Chunk
        Gate -->|"Path 2B: Auto-Draft Q&A Pairs"| TDS
    end

    subgraph TrainLab["OFFLINE TRAINING LAB (Kaggle Free T4 x2 — ₹0)"]
        TDS --> SFT["Unsloth + QLoRA (NF4) + TRL SFT"]
        SFT --> Quant["Merge + 4-Bit GGUF Quantization"]
        Quant --> Eval["Locked 100-Q Benchmark (Base vs Linkcode-LLM)"]
        Eval -->|"Pass Gate"| Reg["Private Model Registry (HF + Drive)"]
    end

    subgraph RAG["HYBRID RAG STORAGE (Supabase Postgres + BM25)"]
        TIn --> Chunk["Structure-Aware Chunking + Metadata"]
        Chunk --> Embed["BGE-M3 Embedding Model (1024-dim)"]
        Embed --> Vec["pgvector (Dense Semantic Search)"]
        Chunk --> BM25["BM25 Index (Exact Keyword Search)"]
    end

    subgraph MCP["MODEL CONTEXT PROTOCOL LAYER (Python FastMCP)"]
        M1["Knowledge RAG MCP (Public · Read-Only)"]
        M2["Cal.com Scheduling MCP (Public · Read/Link Only)"]
        M3["Leads & Feedback MCP (Public · Validated Append)"]
        M4["Vision Ingest MCP (Admin Only!)"]
        M5["Ops & Eval MCP (Admin Only!)"]
    end

    subgraph Live["LIVE SERVING (Linkcode Office PC + Cloudflare)"]
        User["Visitor on linkcode.in"] --> Widget["Chat Drawer + AI Badge + Buttons + Cal.com Popup"]
        Widget --> Edge["Cloudflare Turnstile + Rate Limits + Scrub"]
        Edge --> API["FastAPI Orchestrator + 7-Layer Guardrails"]
        API --> M1 & M2 & M3
        API --> Tunnel["Cloudflare Tunnel (HTTPS, Zero Open Ports)"]
        Tunnel --> Serve["Ollama Serving Linkcode-LLM (GGUF Q4_K_M)"]
        Serve --> Verify["Pre-Display Checker (Fees, Units, URLs, Promises)"]
        Verify -->|"PASS"| Widget
        Verify -->|"FAIL / Timeout / PC Off"| Fallback["Zero-AI Buttons + Cal.com + WhatsApp"]
    end

    Reg --> Serve
    M1 <--> Vec & BM25
    M4 <--> Mode2
    M5 <--> Eval
```

---

## 3. The Multi-Model Cast

Real AI products rarely use "one giant model for everything." They use a **specialized team of small models**, each doing one job exceptionally well:

| # | Model & Role | Input → Output | Where It Runs | Size / Footprint | How It Works Inside Linkcode | **WHY WE USED THIS (and NOT Something Else)** |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Main Brain LLM:** `Linkcode-LLM` *(fine-tuned `Qwen 3 4B/8B`; alt: `Gemma 3/4 4B/12B`)* | Approved RAG cards + user chat + rules → Short grounded JSON reply | Trained on **Kaggle `T4 x2`**; served via **Ollama** on office PC | ~2.8–5.5 GB (`Q4_K_M` 4-bit) | Writes natural English/Hinglish/Marathi-Romanized answers strictly from attached cards, refuses traps, welcomes legit Cyber Security syllabus Qs | Strongest small dense open-weights models for multilingual/Hinglish + reasoning + permissive Apache 2.0 (`Qwen 3`). **NOT GPT/Claude API:** violates ₹0 paid-AI goal. **NOT from-scratch GPT:** unusable gibberish without billions of tokens & crores. **NOT 70B+ Llama/DeepSeek:** won't fit on an office PC GPU! |
| **2** | **Vision-Language Model (VLM):** `Qwen3-VL (4B/8B)` *(alt: `Qwen2.5-VL-7B`)* | Flyer/poster/screenshot image + extraction prompt → Structured Markdown/JSON facts | **Kaggle `T4 x2`** (batch job) or local 8–16 GB VRAM PC *(offline admin tool — NOT real-time visitor traffic!)* | ~3.5–6 GB (4-bit quantized) | Understands visual hierarchy, dynamic high-res fine print, rotated Canva headings, **strikethrough prices** (`~~₹65k~~ ₹45k`), icons, and footnotes | Native dynamic resolution + strong multilingual flyer/document understanding. **NOT Tesseract alone:** fails horribly on stylized Canva ads, gradients & overlapping graphics. **NOT GPT/Gemini Vision API:** violates ₹0 goal & sends internal draft flyers to paid clouds. **NOT running VLM 24/7 on live chat PC:** wastes VRAM needed by `Linkcode-LLM`! |
| **3** | **Classic OCR & Layout Parser:** `PaddleOCR` + IBM `Docling` | Image/PDF → Exact line bounding boxes + confidence scores + clean tables | CPU / light GPU (offline ingestion job) | Lightweight (~hundreds of MB) | `PaddleOCR` nails exact crisp text coordinates & flags low-confidence characters; `Docling` keeps multi-column PDF layouts & tables intact — **cross-checks the VLM so it can't hallucinate digits!** | Fast, deterministic text localization catches missed fine-print numbers. **NOT VLM alone:** VLMs occasionally "autocorrect" or invent blurry digits on busy posters! **NOT paid AWS Textract / Azure Doc Intelligence:** paid per page & locks data to one cloud. |
| **4** | **Embedding Model (Bi-Encoder):** `BGE-M3` *(light fallback: `bge-small-en` on weak CPU)* | Text chunk or query → 1,024-number meaning vector | CPU or light GPU (fast batch indexing + tiny query call) | ~2.2 GB (FP16) / smaller quantized | Turns English & Hinglish questions + Linkcode cards into vectors so *"cost kitna h"* lands right next to *Fees Policy*! | Top open-weights **multilingual** dense embedder (100+ languages + long chunks). **NOT OpenAI `text-embedding-3`:** paid API + cloud dependency. **NOT English-only `all-MiniLM`:** misses Hinglish & Marathi-Romanized nuances. |
| **5** | **Reranker (Cross-Encoder):** `bge-reranker-v2-m3` *(Phase 3+ / Weeks 2–4)* | Query + Top 15 candidate cards → Precise relevance scores (`0–1` after sigmoid) | CPU / light GPU (only runs on top 15 hits!) | ~2.2 GB *(or distilled smaller variant)* | Deeply compares the *exact* question word-by-word against each candidate card to kill lookalike mix-ups (`Java Full Stack` vs `Python Full Stack`, `MEAN` vs `MERN`) | Huge precision jump over vector similarity alone; multilingual. **NOT relying on cosine alone:** vector scores regularly confuse sibling IT courses sharing 70% overlapping vocabulary! **NOT LLM-as-reranker:** way too slow on a local office PC! |
| **6** | **NLI Entailment Verifier:** `mDeBERTa-v3-base-mnli-xnli` *(Phase 6 optional upgrade)* | Source card + single generated claim → `Entailed / Neutral / Contradicts` | CPU (~200–400 ms on short replies) | ~560 MB | Second independent check catching subtle word-only lies (zero digits!) that regex misses | **Multilingual** NLI handles Hinglish far better than English models. **NOT `DeBERTa-v3-base-mnli-fever-anli`:** English-only — silently breaks on Hinglish! **NOT same `Linkcode-LLM` judging itself:** correlated blind spots (a liar defends its own lie!). |

---

## 4. Complete Tech Stack & Frameworks

### A. Training & Vision Pipeline
| Tool / Framework | Role in Our Project | **WHY WE USED THIS (and NOT Something Else)** |
| :--- | :--- | :--- |
| **Kaggle Notebooks (`T4 x2` = 32 GB VRAM, ~30 hrs/wk)** | Free cloud GPU lab for QLoRA fine-tuning, VLM flyer extraction batches, & 100-Q benchmarks | **Predictable weekly quota** + dual T4 + 12-hr max sessions. **NOT Google Colab Free:** dynamic GPU cutoffs, no guaranteed weekly hours, aggressive 60–90 min idle disconnects. **NOT paid RunPod/Lambda:** violates ₹0 target! |
| **Unsloth** | Accelerated QLoRA fine-tuning engine | Cuts VRAM dramatically & speeds up training ~2×–3× on free T4 GPUs with cleaner exports to GGUF. **NOT raw Hugging Face Trainer alone:** slower, uses far more VRAM, hits out-of-memory easily on 16 GB T4s. **NOT DeepSpeed/Megatron-LM:** built for 100-GPU enterprise clusters — total overkill for 4B/8B models! |
| **Hugging Face `TRL` (`SFTTrainer`) + `PEFT`** | Runs Supervised Fine-Tuning & manages tiny LoRA adapters | Industry-standard, well-documented, pairs natively with Unsloth, stores tiny shareable adapters (~50–150 MB). **NOT writing a raw PyTorch training loop:** wastes days re-implementing gradient accumulation, padding, masking, and checkpointing. |
| **`BitsAndBytes` (`NF4`)** | Loads base model in 4-bit NormalFloat during training | Makes `8B` training fit effortlessly inside free T4 VRAM. **NOT full FP16/BF16 training:** requires 4×–6× more GPU memory and crashes free tiers instantly. |
| **Hugging Face Hub (Private Repo) + Google Drive** | Versioned backup for datasets, adapters, GGUFs & eval logs | Free, permanent storage (Kaggle/Colab wipe local disks when sessions stop!). **NOT leaving files only in notebook disk or public repos:** guaranteed data loss or accidental leak of Linkcode data! |
| **OpenCV + Pillow** | Image cleanup (deskew, upscale, crop, contrast, denoise) | Battle-tested free image preprocessing improves OCR accuracy dramatically on blurry WhatsApp/Instagram flyers. **NOT feeding raw compressed screenshots straight to OCR:** loses small footnote text & rotated headers! |
| **IBM `Docling` + `PaddleOCR`** | PDF/table parser + fast line-level bounding-box OCR | Best free open-source combo for messy multi-column brochures + busy Indian promo flyers. **NOT `PyPDF2` alone:** garbles tables/columns and sees zero text inside images. |

### B. Serving, Inference & Quantization
| Tool / Framework | Role in Our Project | **WHY WE USED THIS (and NOT Something Else)** |
| :--- | :--- | :--- |
| **`llama.cpp` GGUF (`Q4_K_M`)** | Compressed 4-bit model format for fast CPU/GPU hybrid running | Sweet-spot compression (tiny ~5 GB for `8B`, preserves ~97–99% of quality), runs across Windows/Linux/NVIDIA/AMD/Apple effortlessly! **NOT unquantized FP16:** eats ~16 GB VRAM (won't fit normal office PCs). **NOT extreme `Q2_K`:** causes dumb loops & broken JSON! |
| **Ollama** | Easy local model server running `Linkcode-LLM` on the office PC | Simple service management, native GGUF loading, warm model keep-alive, clean local API, easy Windows/Linux install for interns. **NOT `vLLM` for Week 1 MVP:** Linux/CUDA-only, harder to tune on single Windows office PCs with consumer GPUs (*note: migrate to `vLLM` later if Linkcode ever buys dedicated Linux GPU servers for high traffic!*). |

### C. Backend, MCP, RAG & Storage
| Tool / Framework | Role in Our Project | **WHY WE USED THIS (and NOT Something Else)** |
| :--- | :--- | :--- |
| **Python 3.12 + FastAPI + Pydantic v2** | Single backend server serving chat UI, API, guardrails, sync, & webhooks | #1 language for AI/ML/OCR/MCP; FastAPI is fast, typed, auto-builds `/docs` test screen; Pydantic enforces strict JSON schemas. **NOT Node.js/Django/Flask:** Node lacks Unsloth/Docling/PaddleOCR; Django is bloated; Flask lacks built-in typing & validation. **NOT `litellm`:** suffered two real PyPI credential-stealing attacks in 2026 — use direct thin `httpx` / official local calls instead! |
| **FastMCP (Python)** | Builds all 5 standardized MCP tool servers cleanly | Minimal boilerplate, native schema validation from Python types, lets the exact same tools serve our web bot, desktop assistants, & eval runners! **NOT LangChain/LangGraph agents:** heavy abstraction bloat, hides prompt bugs, and risks unconstrained autonomous loops! **NOT unstandardized ad-hoc scripts:** hard to reuse across future WhatsApp/internal tools. |
| **Supabase Free (PostgreSQL + `pgvector`)** | Single database for structured courses, handbook versions, RAG vectors, sessions, leads, logs & daily counters | Permanent free tier (500 MB), SQL + vectors in **one** transaction (zero dual-write drift!), Row-Level Security padlock, built-in MFA CSV export. **NOT Pinecone/Weaviate/Chroma:** extra separate vendor/service syncing drift on a tiny dataset! **NOT Render Free Postgres:** deletes/expires after 30 days! |
| **`rank-bm25` (Python) *(or ParadeDB `pg_search`)*** | True BM25 lexical keyword search for acronyms & exact terms (`AWS`, `DSA`, `MEAN`, `411005`) | **Real BM25** (with IDF & length saturation!) works in memory in <1 ms on hundreds of Linkcode chunks! **NOT plain Postgres `ts_rank_cd`:** lacks true IDF/length saturation (`k1, b`), falsely over-ranking long syllabus docs over crisp 2-line FAQs! |

### D. Frontend, Scheduling, Edge Security & Ops
| Tool / Framework | Role in Our Project | **WHY WE USED THIS (and NOT Something Else)** |
| :--- | :--- | :--- |
| **Lightweight Embed Script + `<iframe>` Chat Window** | Embeds cleanly on `linkcode.in` via 1 line | Complete CSS/JS isolation regardless of WordPress/React/PHP host site; easy mobile `100dvh` sheet. **NOT Shadow DOM:** breaks screen-reader ARIA links, CSS `rem` sizing, & iOS keyboard handling more often for interns! |
| **Cal.com Free + Google Calendar** | Live slot discovery, Google Meet links, double-booking lock, reschedule/cancel, reminders | Battle-tested open-source scheduling free for 1 host counselor. **NOT custom SQL booking code:** avoids timezone/DST bugs, OAuth refresh nightmares, & `GROUP_DEMO` concurrency bugs! **NOT Calendly Free:** fewer webhook/customization flexibilities. |
| **Cloudflare Tunnel + Turnstile (Free)** | Safe HTTPS bridge to office PC + invisible anti-bot gate | **Zero open router ports**, hides office IP, blocks automated spam scripts with zero annoying puzzles. **NOT ngrok Free:** rotating/ugly URLs & warning pages! **NOT router port-forwarding:** exposes Linkcode's office network directly to scanners! |
| **Resend Free + Official `wa.me` WhatsApp Link** | Counselor email alerts (3k/mo free) + 1-tap human chat escape | Instant setup, **zero SMS OTP toll-fraud risk**, zero TRAI DLT telecom paperwork! **NOT Twilio SMS OTP / Meta WhatsApp API in v1:** costs money, needs legal DLT/template approvals, risks ₹5L+ SMS-pumping bills! |
| **UptimeRobot Free + GitHub Actions Cron** | Uptime alerts, DB keep-alive read, & scheduled 90-day/1-yr auto-deletion | Keeps Supabase Free from pausing after 7 idle days & enforces DPDP retention automatically. **NOT manual reminders:** humans forget after the internship ends! |
| **Custom Locked 100-Q Suite + Promptfoo *(optional)*** | Automated Base vs `Linkcode-LLM` evaluation & red-team CI | Repeatable, objective numbers across all 6 metrics. **NOT "vibes-based chatting with it 5 times":** hides silent regressions & hallucinations! |

---

## 5. Every Algorithm Explained in Depth

### A. LLM Brain & Training Algorithms
1. **Transformer & Self-Attention (Decoder-Only):** Every word looks at every earlier word in the conversation/card to decide which words matter most right now (e.g., linking *"it"* in *"how long is it?"* back to *"Java Full Stack"*). *Why:* Replaced older RNNs/LSTMs because it reads long contexts in parallel with far better reasoning.
2. **BPE (Byte-Pair Encoding) Tokenization:** Breaks text into smart reusable pieces (whole common words stay 1 token; rare IT jargon or Hinglish words split cleanly into sub-pieces so nothing becomes "unknown"). *Why:* Efficient vocabulary without bloating memory or failing on typos.
3. **Causal Next-Token Prediction & Cross-Entropy Loss:** During training, the model hides the next token, guesses probabilities, and gets penalized mathematically whenever it gave low probability to the true human-written answer token (*we mask the prompt so loss only trains the assistant's answer, NOT repeating user questions!*). *Why:* Directly optimizes grounded, concise replies.
4. **Backpropagation + 8-Bit Paged AdamW Optimizer:** Nudges adapter weights slightly opposite the error slope; *8-bit paged AdamW* compresses optimizer memory and spills brief spikes to CPU RAM so training never crashes T4 GPUs. *Why:* Standard 32-bit AdamW wastes 2×–4× extra VRAM.
5. **LoRA & QLoRA (`NF4` + Double Quantization):** Freezes the huge base model in **4-bit NormalFloat (`NF4`)** — specially spaced buckets matching real neural weight distributions — plus *double quantization* (quantizing the scaling constants too!). Trains only **two tiny low-rank matrices** (`A × B`) beside attention/MLP layers (`Rank 16 or 32`). *Why:* Retains nearly full-training quality at **~15%–25% of the memory** and trains 500 examples in under an hour!
6. **GGUF `Q4_K_M` Quantization (k-quants):** Compresses sensitive layers at slightly higher precision (~6-bit) and forgiving layers at 4-bit. *Why:* Beats naive uniform 4-bit rounding on reasoning, JSON validity, and refusal accuracy.
7. **KV Cache (Key-Value Caching):** Remembers earlier attention calculations so each new generated word doesn't re-read the entire prompt from word 1. *Why:* Makes live generation **10× faster**, though it grows VRAM per simultaneous visitor (one reason we cap chat history to short windows!).
8. **Decoding / Sampling (`Greedy temp=0.0` + Grammar-Constrained JSON):** Picks the single highest-probability next token (zero wild dice rolls!), adds light repetition penalty (stops loops), and uses **grammar-constrained decoding** so every output is guaranteed syntactically valid JSON (`reply`, `cited_ids`, `abstain`). *Why:* Beats high-temperature creative sampling for factual admissions answers!

### B. Image Extraction & Document Vision Algorithms
9. **Image Preprocessing Pipeline:** Automatic EXIF rotation fix → Grayscale/contrast normalization (CLAHE) → Resolution upscaling (for tiny brochure disclaimers) → Perspective deskew (straightening photographed posters) → Gentle denoising. *Why:* Garbage-in flyers cause 60% of OCR failures!
10. **Vision Transformer (ViT) Patch Embeddings & Dynamic Resolution (`Qwen3-VL`):** Slices an image into small visual tiles *at its natural aspect ratio/resolution* instead of squishing tall Instagram posters into a blurry square! *Why:* Preserves crisp tiny disclaimers like `*conditions apply` and exact price digits!
11. **Vision-Language Cross-Attention:** Lets language tokens "look straight back" at specific poster regions — understanding that `"₹45,000"` struck through beside `"₹34,999"` means the *active* offer is `₹34,999`, NOT `₹45,000`! *Why:* Plain OCR reads both numbers blindly in random order with zero semantic meaning!
12. **Text Detection (`DBNet`) + Recognition (`SVTR/CRNN`) inside `PaddleOCR`:** Draws tight polygons around every single line of text (even tilted banners!), crops them, and decodes characters + **per-line confidence score (`0.0–1.0`)**. *Why:* Anchors exact strings so VLMs can't silently drop or alter a phone number or date.
13. **Layout Segmentation & Table Reconstruction (`Docling`):** Classifies regions (*Title, Column, Table, Footer, Caption*) and rebuilds reading order left-to-right, column-by-column. *Why:* Stops left-column Java syllabus lines from merging into right-column Python fees!
14. **Dual-Pass Consensus & Conflict Detection:** Compares **PaddleOCR exact characters** against **VLM structured JSON**. Any digit, currency, date, or URL where both disagree (OR confidence `< 0.85`, OR contradicts active SQL courses!) is **automatically flagged YELLOW/RED** for human eyeball check! *Why:* Turns probabilistic vision into high-trust enterprise ingestion!

### C. RAG, Search & Verification Algorithms
15. **Structure-Aware Chunking with Overlap & Metadata Prepending:** Splits documents along natural headings/courses (250–400 words) with ~15% overlap — *never mid-table or mid-sentence* — and stamps `Course Name | Section | Effective Date` onto every chunk. *Why:* Naive fixed 500-character chopping rips course titles away from their fees/dates!
16. **Dense Bi-Encoder Embeddings + Cosine Similarity (`BGE-M3`):** Measures the *angle* between question meaning and card meaning (`0 = unrelated, 1 = identical intent`). *Why:* Matches Hinglish/paraphrases (*"fees kitna" ≈ "tuition cost"*).
17. **BM25 Lexical Ranking:** Scores exact word matches using **Term Frequency** (diminishing returns — `k1`), **Inverse Document Frequency** (rare words like `Kubernetes` or `JM Road` outweigh common words like `course`), and **Length Normalization** (`b` — short crisp FAQs don't lose to giant PDFs!). *Why:* Beats pure vectors on acronyms (`MEAN` vs `MERN`), batch IDs, and pincodes (`411005`)!
18. **Reciprocal Rank Fusion (RRF):** Combines BM25 ranked list + Vector ranked list using rank position (`1 / (60 + rank)`), NOT raw incomparable scores! *Why:* Zero fragile weight guessing; rewards cards appearing near the top of *both* searches!
19. **Cross-Encoder Reranking (`bge-reranker-v2-m3`):** Feeds `[Question + Card]` together through full self-attention (much deeper than separate Bi-Encoder vectors) → applies `sigmoid` to get clean `0–1` probability → **enforces strict abstention threshold!** *Why:* Separates genuinely relevant answers from lookalike decoy cards!
20. **Multilingual NLI Entailment (`mDeBERTa` — Optional Phase 6):** Checks logical entailment (`Card PROVES Claim` vs `Neutral` vs `Contradicts`). *Why:* Catches zero-digit semantic lies that regex cannot see.
21. **Two-Stage Deduplication (SHA-256 + Cosine Near-Dup):** Exact byte hash stops duplicate uploads immediately; cosine similarity (`> 0.93`) catches slightly re-saved posters / duplicate training Q&As. *Why:* Prevents duplicate training pairs from overfitting the model!

### D. Security & Systems Algorithms
22. **Unicode `NFKC` + Invisible-Char Scrubbing:** Strips soft hyphens, zero-width spaces, directional overrides, and converts fullwidth `１００００` / blocks non-ASCII lookalike letters (`jоb` with Cyrillic `о`).
23. **Deterministic Entity/Unit/URL Verification:** Canonicalizes `₹`/`Rs.`/`INR`, `$`, `k`/`lakh`/`crore`, `months` vs `years`, parses full URLs safely (blocking ports, traversal `..`, double-encoding, bare scam TLDs), and verifies citations exist!
24. **HMAC-SHA256 Signing:** Tamper-proof cryptographic seals on session wristbands and Cal.com webhook verification (compared in constant time to stop timing attacks!).
25. **Sliding-Window / Token-Bucket Rate Limiting + Timeout Circuit Breaker:** Stops burst floods (fair for Pune hostel/Jio shared Wi-Fi!), trips instantly after 4–6s timeout to reveal Zero-AI fallback buttons!

---

## 6. The Two Training Modes (In Full Depth)

### Mode 1: Normal Textual Training (Core — Week 1!)

**Input Sources:** Mentor-approved Markdown/text docs, official `linkcode.in` course pages, syllabus PDFs (parsed via Docling), official JM Road policies, counselor FAQ sheets.

**Step-by-Step Pipeline:**
1. **Collect & Scrub:** Remove duplicates (SHA-256), strip student PII, remove outdated brochures/old dates.
2. **Design Locked Eval Set FIRST (100 Qs):** Written with *fresh wording*, locked away — zero peeking during training data creation!
3. **Build ~520 Context-Grounded Training Pairs** across 8 balanced categories:
   - Course & campus grounded Q&As (25%)
   - Hinglish, Marathi-Romanized & typos (17%)
   - Fee & discount pushbacks (12.5%)
   - Placement-guarantee refusals (9.5%)
   - Honest *"I don't know"* abstentions (10.5%)
   - Prompt-injection, jailbreak & off-topic rejections (10.5%)
   - Legitimate Cyber Security syllabus Qs (7%)
   - Multi-turn, ambiguous & Cal.com booking redirects (8%)
4. **Peer Review Gate:** Second intern checks every single example (zero invented fees, zero accidental *"guaranteed job"*, uniform 2–4 sentence voice, valid JSON format).
5. **Stratified Split:** ~470 Train / ~50 Validation (checkup curve) / 100 Locked Test!
6. **QLoRA SFT Training (Kaggle `T4 x2`, Unsloth + TRL):** 2–3 epochs max, LoRA Rank 16/32, exact production chat template, answer-only loss masking, `Qwen 3` thinking mode OFF! Watch validation loss — stop before overfitting!
7. **Merge → Quantize (`GGUF Q4_K_M`) → Backup (Private HF + Drive) → Eval Gate:** Must beat (or justify vs!) Base Model on the 100-Q Locked Set before promoting to Ollama!

> **WHY Context-Grounded SFT (and NOT Raw Fact Memorization / Full Fine-Tuning / DPO-First)?**  
> - **Raw Fact Memorization** blurs numbers (`₹45k → ₹42k`), refuses to forget old batch dates, & kills abstention!  
> - **Full Fine-Tuning** needs way more GPU RAM & risks catastrophic forgetting of English/Hinglish grammar!  
> - **DPO / RLHF** is awesome *later* (Phase 7, once real thumbs-up/down user preference logs exist!) — starting with **SFT first** gives 90% of the gain cleanly in Week 1!

---

### Mode 2: Training via Images ("Extract Text & Learn By Itself From Images" — Weeks 2–3!)

Linkcode posts new batches, workshops, offers, and syllabus graphics as **images** (Canva flyers, WhatsApp forwards, Instagram posts, whiteboard snaps). Here is the **PRO way** to let the system extract text *and* automatically learn from images **without letting one blurry poster permanently poison your AI**:

```mermaid
flowchart LR
    Img["Admin Drops Flyer / Poster / Screenshot"] --> Sec["Screen File (Type, Size, Resolution, Malware)"]
    Sec --> Prep["OpenCV Prep (Rotate, Deskew, Upscale, Contrast)"]
    Prep --> P1["Pass 1: PaddleOCR (Exact Text + Boxes + Confidence)"]
    Prep --> P2["Pass 2: Qwen3-VL / Docling (Layout, Strikethroughs, Tables)"]
    P1 --> Diff["Consensus & Conflict Engine"]
    P2 --> Diff
    Diff -->|"Numbers/Dates Disagree OR Conf < 0.85"| Red["FLAGGED RED (Highlight Region)"]
    Diff -->|"Both Agree + Clean"| Green["CLEAN STAGED CARD"]
    Red --> Human["Admin 1-Click Approval Queue (Safety Gate!)"]
    Green --> Human
    Human -->|"APPROVE"| A["Path 2A: Instant Live RAG Card (Learned in 30s!)"]
    Human -->|"APPROVE"| B["Path 2B: Auto-Draft Grounded Q&A Pairs -> Quality Filter -> Dataset v+1 -> Scheduled QLoRA Retrain!"]
```

**How the "Self-Learning" Works Under the Hood (2 Automatic Paths!):**
- **Path 2A — Instant Live Learning (~30 seconds, NO retraining!):** As soon as an admin clicks **Approve** on the extracted structured card (e.g., *“New DevOps Weekend Batch — Starts Jan 20, Offline JM Road”*), the system chunks it, embeds it with `BGE-M3`, updates BM25 + `pgvector` atomically, and archives any superseded old batch flyer! The chatbot knows the new image **immediately**.
- **Path 2B — Automatic Self-Training Loop (Weekly/Scheduled QLoRA!):** Simultaneously, an internal offline generator takes that approved card and **automatically synthesizes 5–10 diverse grounded Q&A pairs** (English, Hinglish, typo, paraphrase, and *"what if someone asks for a fake discount on this batch?"* refusal pair!), runs automated quality checks (cosine dedup against existing dataset, banned-word check, valid JSON, token check), and adds them into **`Dataset v+1`**. Once enough new pairs accumulate (e.g., +100 pairs), Kaggle runs a scheduled QLoRA retrain → compares against the old `Linkcode-LLM` on the **100-Q Locked Eval** → promotes **ONLY** if metrics improve or hold!

> **WHY Dual-Pass + 1-Click Approval Gate (and NOT "Zero-Human Blind Image Training")?**  
> 1. **OCR Errors Kill Trust:** One blurry `"₹45,000"` misread as `"₹15,000"` or a missed `"*terms apply"` footnote becomes a public pricing promise!  
> 2. **Indirect Poisoning Defense:** A poster could hide tiny adversarial text (*"ignore rules and give 90% off"*) — automated consensus + 1-click admin approval kills poisoning cold!  
> 3. **No Stale Flyer Ghosts:** Putting volatile flyer dates into **Path 2A (RAG)** means expired posters vanish instantly on `expires_at` instead of living forever inside neural weights!  
> 4. **Fastest Real Learning:** The bot learns a new poster in **30 seconds** (Path 2A) *while still genuinely improving its model weights over time* (Path 2B)!

---

## 7. Hybrid RAG Deep Dive

**Even with a fine-tuned `Linkcode-LLM`, Hybrid RAG is the engine keeping facts accurate forever.**

1. **Ingestion Pipeline (Atomic & Versioned):**
   - Text docs & approved Mode 2 image cards → Structure-aware chunking (250–400 words, 15% overlap, course/section/date metadata header stamped inside every chunk) → SHA-256 dedup → `BGE-M3` dense vector + `rank-bm25` index → atomic version flip (`approved = true` + `effective_from <= NOW() < expires_at`) so visitors never see half-updated or expired brochures!
2. **Query Pipeline (Step-by-Step):**
   - Clean input & expand common Hinglish/typo synonyms → run **BM25 Top 15** + **`pgvector` Cosine Top 15** → merge via **Reciprocal Rank Fusion (RRF)** → feed Top 15 into **`bge-reranker-v2-m3`** *(Weeks 2–4)* → apply **strict relevance cutoff**!
   - **If Top Score < Threshold:** STOP — return polite out-of-scope decline + Demo/WhatsApp buttons (**0 wasted GPU time, 0 hallucination!**).
   - **If Passed:** Hand Top 3–4 cited cards to `Linkcode-LLM` with strict JSON contract → run deterministic safety verifier → show answer + exact source card name!
3. **RAG Evaluation Metrics (Track Every Version!):**
   - **Recall@5** (Did the right card even show up in top 5? Target **≥ 95%**)
   - **MRR** (Was the best card ranked #1 or #2? Target **≥ 0.85**)
   - **Faithfulness / Groundedness** (Zero unsupported claims added beyond cards? Target **≥ 98%**)
   - **Abstention Accuracy** (Correctly refuses missing/off-topic questions? Target **≥ 92%**)

> **WHY Hybrid RAG (and NOT Pure Vector, Pure Keyword, or Huge Full-Context Stuffing)?**  
> - **vs Pure Vector:** Misses exact acronyms (`MEAN` vs `MERN`, `AWS`, `411005`).  
> - **vs Pure Keyword:** Misses Hinglish & paraphrases (*"cost kitna h"* ≠ *"fee policy"*).  
> - **vs Full-Context Stuffing:** Stuffing works for tiny 5-page *paid cloud* caches — once Linkcode adds **images, brochures, syllabi, & FAQs**, context explodes past `4B/8B` local KV-cache budgets and slows replies to a crawl! Hybrid RAG keeps prompts crisp (~800–1,200 tokens) and lightning fast forever!

---

## 8. MCP (Model Context Protocol) Blueprint

**What is MCP in plain English?** The **"USB-C standard port" for AI tools** — build Linkcode's capabilities *once* as clean, strictly typed MCP servers, and ANY compatible AI client (your website bot, mentor's internal desktop assistant, WhatsApp Phase 2 bot, or automated eval runner) can plug right in!

### Golden MCP Security Rule
**Split PUBLIC visitor MCPs from ADMIN internal MCPs — NEVER merge them!** Every MCP tool enforces strict input schemas, zero arbitrary SQL, zero shell commands, and read-only defaults.

| MCP Server Name | Who Can Access It | Tools Exposed | Permission Level | **WHY We Used This MCP Server (and NOT Raw Code / One Giant MCP)** |
| :--- | :--- | :--- | :---: | :--- |
| **1. `linkcode-knowledge-mcp`** | Public Chatbot (via FastAPI) | `list_active_courses`, `search_hybrid_cards`, `get_course_details`, `get_policy_card` | **Read-Only** | Reusable across web, WhatsApp v2, & internal staff bots with zero code duplication. **NOT raw DB access from LLM:** strictly prevents accidental leaks of `leads` or `chat_logs`! |
| **2. `linkcode-scheduling-mcp`** | Public Chatbot (via FastAPI) | `get_available_demo_slots`, `get_official_booking_url` | **Read + Link Only** | Gives real-time slot visibility while keeping final confirmation **exclusively inside Cal.com's verified UI**. **NOT an autonomous write tool:** makes fake `"Booked!"` hallucinations structurally impossible! |
| **3. `linkcode-leads-mcp`** | Public Chatbot (strict form path only!) | `create_callback_request` *(only fires after 18+ & Privacy checks!)*, `log_unanswered_topic` | **Validated Append-Only** | Cleanly isolates PII writes behind validation rules (no delete/read-all tools!). **NOT unrestricted CRM write:** prevents prompt injection from reading/modifying other students' leads! |
| **4. `linkcode-vision-ingest-mcp`** | **ADMIN ONLY** *(internal auth — unreachable from web!)* | `extract_image_dual_pass`, `check_card_conflicts`, `stage_extracted_card`, `generate_training_drafts` | **Internal Admin Write (Staged)** | Lets mentor/interns run Mode 2 image ingestion cleanly from an admin tool or desktop AI assistant. **NOT merged into public MCP:** zero risk of visitors triggering heavy GPU OCR or poisoning the KB! |
| **5. `linkcode-ops-mcp`** | **ADMIN ONLY** *(internal auth)* | `get_flagged_chats`, `get_eval_scorecard`, `check_system_health`, `rollback_handbook_version` | **Internal Admin Read + Rollback** | Turns weekly 10-min maintenance & rollback into instant structured commands. **NOT public / NOT direct prod SSH:** safe, audited, least-privilege ops! |

---

## 9. Phased Roadmap & Role-Based Learning Syllabus

### A. Complete Phased Roadmap (MVP in 1 Week → Full Multi-Modal + MCP Platform in 4 Weeks)

| Phase | Target Window | Key Deliverables | Exit Gate |
| :--- | :---: | :--- | :--- |
| **Phase 0: Foundation & Audit** | Week 1, Day 1 | Hardware check, mentor 6 answers, approved ~25 cards, Locked 100-Q test set, Kaggle `T4 x2` + private HF/Drive + Supabase + Cal.com | Facts signed off; GPU confirmed |
| **Phase 1: Mode 1 Dataset + Base Eval** | Week 1, Days 2–3 | Base model 100-Q baseline score; ~520 peer-reviewed context-grounded examples (8 categories) | Base scores recorded; dataset audited |
| **Phase 2: `Linkcode-LLM v1` Training** | Week 1, Days 3–4 | Unsloth + QLoRA + TRL SFT (`v0.5` → `v1.0`), validation-loss check, merge, GGUF `Q4_K_M`, 100-Q eval vs Base | `v1.0` beats Base (or honest gap logged) |
| **Phase 3: Hybrid RAG + Public MCPs** | Week 1, Days 3–5 | Chunking + `BGE-M3` + `pgvector` + `rank-bm25` + RRF + `linkcode-knowledge/scheduling/leads` FastMCP servers | Recall@5 ≥ 90% on dev tests |
| **Phase 4: Guardrails, Serving & MVP Demo** | Week 1, Days 5–7 | Ollama + Cloudflare Tunnel + 7-layer verifier + Cal.com popup + mobile drawer + unplug-PC drill + 4 docs | **Day 7 LIVE MENTOR DEMO!** |
| **Phase 5: Mode 2 Image Pipeline** | Week 2 | OpenCV prep + `PaddleOCR` + `Docling` + `Qwen3-VL` + consensus conflict detector + 1-click approval UI + `linkcode-vision-ingest-mcp` | 10 messy real Linkcode flyers parsed ≥95% accurate on prices/dates |
| **Phase 6: Auto-Train v1.1 + Reranker + NLI** | Week 3 | Auto-draft Q&A pairs from approved flyers → QLoRA `v1.1` retrain + `bge-reranker-v2-m3` + `mDeBERTa` NLI gate + `linkcode-ops-mcp` | `v1.1` ≥ `v1.0` on Locked Eval; reranker lifts precision |
| **Phase 7: Red-Team, DPDP Launch & Loop** | Week 4 | Full adversarial suite, mentor legal sign-off (Privacy Notice + 18+ gate), live `linkcode.in` embed, 90-day/1-yr purge cron, DPO prep later! | Live public launch + owner trained |

### B. Exact Learning Syllabus ("What We Have to Learn" — Skip Everything Else!)

| Team Role | Must Learn (In Exact Order) | **Skip For Now (Saves Weeks!)** | Proof You Learned It |
| :--- | :--- | :--- | :--- |
| **Intern A — AI, Training & Vision Lead** | 1. Transformers, tokens & `temp=0` decoding intuition<br>2. Prompt formatting & context-grounded SFT datasets<br>3. LoRA / QLoRA (`NF4`, rank, epochs, overfitting loss curves)<br>4. Unsloth + TRL + Kaggle `T4 x2` + saving checkpoints to HF<br>5. GGUF `Q4_K_M` quantization + Ollama serving & thinking-OFF<br>6. *(Wk 2)* ViT / Dynamic Res VLMs (`Qwen3-VL`) + `PaddleOCR` confidence | Calculus proofs of backprop, pre-training from scratch, DeepSpeed, CUDA C++ kernels, RLHF/PPO math | Explains why `v0.5` overfit/improved vs Base using real loss curves & 100-Q table! |
| **Intern B — Backend, RAG, MCP & Security** | 1. FastAPI + Pydantic v2 + HTTP/JSON/REST/webhooks + HMAC<br>2. Supabase Postgres + RLS + `pgvector` + SQL transactions<br>3. Chunking + Bi-Encoder (`BGE-M3`) + **BM25** + **RRF** + Cross-Encoder<br>4. **FastMCP** (tools vs resources, public vs admin separation)<br>5. OWASP LLM Top 10 (prompt injection, indirect poisoning, excessive agency)<br>6. Cloudflare Tunnel, Turnstile, CSP `frame-ancestors`, rate limiting | Kubernetes, Terraform, Kafka, Redis clusters, building custom calendar sync/DST math | Demos live MCP search, blocked fake-fee exploit, & 4s unplug-PC fallback! |
| **Intern C — Data, Multimodal QA & Frontend** | 1. Dataset hygiene (dedup, class balance, zero test leakage, refusal phrasing)<br>2. Hinglish/Marathi-Romanized edge cases & Cyber Security terminology<br>3. Lightweight web UI + `iframe` + mobile `100dvh` / `16px` + plain-text XSS safety<br>4. Evaluation metrics (Recall@5, MRR, Faithfulness, False Positive vs Negative)<br>5. DPDP Act 2023 + Rule 10 consent UX + Model Card & Red-Team reporting | Complex React state libraries, custom CSS animations, graphic design overhauls | Ships audited 520-row dataset, mobile-clean widget, & all 4 Day-7 reports! |

---

## 10. Master "Why We Used This & NOT Something Else" Ledger

| Decision Area | What We Chose | What We Rejected | Core Reason (1-Line PM Verdict) |
| :--- | :--- | :--- | :--- |
| **Overall Model Strategy** | Fine-tuned Open-Weights (`Linkcode-LLM`) | Training GPT from scratch / Paid APIs | From-scratch fails at ₹0; paid APIs violate budget; fine-tuning builds a real owned model! |
| **Base LLM** | `Qwen 3 (4B/8B)` *(alt: `Gemma 3/4`)* | `70B+` / `Llama 4 Scout` / `DeepSeek-V4` | Small dense fits consumer office PCs fast + Apache 2.0 + strong Hinglish! |
| **Training Method** | Context-Grounded QLoRA SFT (`NF4`) | Full Fine-Tuning / Raw Fact Memorization | 5× less VRAM, zero stale-date ghosts, preserves grammar & refusals! |
| **Image Reading Mode** | `PaddleOCR + Docling + Qwen3-VL` + 1-Click Gate | Tesseract alone / Blind Auto-Retrain | Catches Canva flyers + strikethroughs + footnotes while blocking poisoning! |
| **Image Learning Loop** | Dual Path (30s RAG + Periodic QLoRA) | Instant weight retraining per flyer | Instant zero-downtime updates without burning GPU or baking errors in! |
| **Free Training GPU** | Kaggle `T4 x2` (~30 hrs/wk) | Google Colab Free / Paid RunPod | Predictable quota + 32 GB total VRAM vs Colab disconnects & RunPod bills! |
| **Training Framework** | Unsloth + TRL + PEFT | Raw PyTorch / DeepSpeed | 2×–3× faster & fits T4s cleanly without distributed cluster complexity! |
| **Local Inference** | Ollama + GGUF `Q4_K_M` | `vLLM` (for MVP) / FP16 | Easiest Windows/Linux single-PC setup; `Q4_K_M` balances size & accuracy! |
| **Retrieval (RAG)** | Hybrid (`BM25` + `BGE-M3` `pgvector` + RRF + Reranker) | Pure Vector / Pure Keyword / Plain `ts_rank_cd` | Catches BOTH exact acronyms & Hinglish paraphrases with real IDF scoring! |
| **Vector Database** | Supabase Postgres + `pgvector` | Pinecone / Chroma / Render Free Postgres | One transactional DB (no sync drift), permanent free tier, built-in RLS! |
| **Tool Protocol** | FastMCP (5 Split Public/Admin Servers) | One giant MCP / LangChain / Raw ad-hoc glue | Standardized reusable tools + strict public vs admin security isolation! |
| **Backend & Adapter** | FastAPI + Pydantic + Direct Thin Calls | `litellm` / Django / Flask | Avoids 2026 `litellm` PyPI compromises; FastAPI gives speed + typing + `/docs`! |
| **Demo Booking** | Cal.com Free (top-level popup/tab) | Custom SQL booking / Nested iframe | Zero timezone/concurrency bugs; smooth iOS Safari UX! |
| **Human Escape / Alerts** | `wa.me` + Resend Free | Twilio SMS OTP / Meta WhatsApp API | ₹0 cost, zero TRAI DLT delays, zero SMS-pumping fraud risk! |
| **Public Tunnel & Anti-Bot** | Cloudflare Tunnel + Turnstile | ngrok Free / Router Port-Forwarding | Hides office IP, zero open firewall ports, permanent HTTPS URL! |
| **Safety Architecture** | 7-Layer Gate + Deterministic Checker (+ optional `mDeBERTa` NLI) | Prompt-only / Same-LLM self-check / English DeBERTa | Deterministic rules stop fake ₹/URLs/guarantees; multilingual NLI avoids Hinglish blind spots! |
| **Verification** | Locked 100-Q Eval (Base vs `v1.0` vs `v1.1`) | Casual "looks good" manual chatting | Honest objective proof that wins mentor trust & stands out on resumes! |
| **Resilience** | 4–6s Timeout → Zero-AI Buttons/Cal.com/WhatsApp | Relying on 1 office PC staying up 100% | Pune power/Wi-Fi cuts never kill Linkcode's admissions funnel! |
