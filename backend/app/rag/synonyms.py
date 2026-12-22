"""Lightweight Hinglish / Marathi-Romanized / IT-acronym query expansion for BM25 recall."""

from __future__ import annotations

import re

SYNONYM_GROUPS: dict[str, list[str]] = {
    "fee": ["fees", "tuition", "cost", "price", "charges", "paisa", "kitna", "kharch", "payment", "installment", "emi"],
    "discount": ["offer", "scholarship", "coupon", "concession", "combo", "kam"],
    "batch": ["timing", "timings", "schedule", "timetable", "date", "start", "kab", "slot"],
    "duration": ["months", "length", "period", "kitne", "mahine"],
    "placement": ["job", "salary", "package", "lpa", "hiring", "career", "naukri", "guarantee", "assured", "placements"],
    "contact": ["phone", "number", "call", "whatsapp", "email", "address", "location", "office", "pune", "kahan", "kidhar", "jm"],
    "demo": ["trial", "counselor", "counsellor", "meeting", "book", "visit", "callback"],
    "syllabus": ["topics", "curriculum", "subjects", "modules", "sikhaoge", "cover", "pdf"],
    "online": ["offline", "classroom", "recorded", "live", "in-person", "mode"],
    "java": ["spring", "hibernate", "jdbc", "microservices", "fullstack"],
    "python": ["django", "flask", "fullstack"],
    "mern": ["mean", "react", "angular", "node", "mongodb", "express"],
    "genai": ["gen", "ai", "llm", "gpt", "rag", "generative", "agentic"],
    "cyber": ["security", "ethical", "hacking", "soc", "pentest", "network"],
    "dsa": ["algorithm", "algorithms", "structure", "structures", "leetcode", "coding"],
    "mobile": ["android", "ios", "flutter", "kotlin", "swift"],
    "devops": ["docker", "kubernetes", "jenkins", "ci/cd", "cicd", "terraform"],
    "aws": ["cloud", "ec2", "s3", "infrastructure"],
    "founder": ["ceo", "rahul", "ahire", "owner", "trainer", "instructor"],
    "pbl": ["project", "internship", "bootcamp", "lsdp", "corporate"],
}

_REVERSE_INDEX: dict[str, list[str]] = {}
for _canonical, _terms in SYNONYM_GROUPS.items():
    group = [_canonical, *_terms]
    for _t in group:
        _REVERSE_INDEX.setdefault(_t, []).extend(x for x in group if x != _t)

TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())


def expand_query_tokens(query: str, *, max_added: int = 12) -> list[str]:
    base = tokenize(query)
    expanded = list(base)
    seen = set(base)
    added = 0
    for tok in base:
        for syn in _REVERSE_INDEX.get(tok, ()):
            if syn not in seen:
                expanded.append(syn)
                seen.add(syn)
                added += 1
                if added >= max_added:
                    return expanded
    return expanded
