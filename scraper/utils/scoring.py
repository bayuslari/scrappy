"""Scoring logic — ported from dama_adelaide_job_scraper.py `_score_text`.

Computes:
  - sponsorship_likelihood : likely | weak | unknown | no
  - tech_score             : 0..10 (capped) count of tech keyword matches
  - tech_hits              : matched keywords (comma separated)
"""

import re

# ── Sponsorship signal keywords ───────────────────────────────────────────────
# Positive — employer EXPLICITLY offers visa sponsorship / migration support.
# (Relocation assistance is NOT here — it's about moving, not visa rights.)
SPONSOR_POS = [
    r"visa sponsor",
    r"visa sponsorship",
    r"sponsorship (is )?(available|offered|provided|possible)",
    r"(will|willing to|can|able to|happy to|we) sponsor",
    r"sponsor (your |the )?visa",
    r"\bDAMA\b",
    r"skilled migration",
    r"\b482\b",
    r"TSS visa",
    r"employer.?sponsored",
]

# Weak — soft / ambiguous signals (mentioned, but not a clear offer).
SPONSOR_WEAK = [
    r"work rights",
    r"right to work",
    r"\brelocation\b",
    r"relocation (assistance|support|package)",
    r"open to relocation",
    r"\bsponsorship\b",   # the word appears but no explicit offer
]

# Negative — employer EXCLUDES overseas applicants / can't sponsor.
SPONSOR_NEG = [
    r"must be (an? )?(australian|uk|u\.k\.|british|us|u\.s\.|american|nz|new zealand) citizen",
    r"(australian|uk|u\.k\.|british|us|u\.s\.|american|nz|new zealand) citizen(ship)?\b.{0,15}(required|only|essential|mandatory|: ?yes)",
    r"citizenship required",
    r"citizens? only",
    r"must (be a citizen|hold .{0,25}citizenship)",
    r"permanent residents? only",
    r"no (visa )?sponsorship",
    r"sponsorship (is )?not (available|offered|provided)",
    r"(not able|unable|cannot|can'?t) to sponsor",
    r"(do(es)? not|won'?t) (offer|provide|consider) .{0,20}sponsor",
    r"without (the need for )?(visa )?sponsorship",
    r"must (already )?have (full |the )?(right to work|working rights)",
    r"must hold (a )?permanent",
    r"clearance required",
    r"security clearance",
    r"\bnv1\b|\bnv2\b|baseline clearance",
]

# ── Tech stack — matched to Bayu's CV (higher score = better fit) ──────────────
TECH_KEYWORDS = [
    "react", "next.js", "nextjs", "typescript", "tailwind", "tailwindcss",
    "javascript", "supabase", "graphql", "rest api",
    "vercel", "aws", "shadcn", "framer", "zustand", "prismic",
    "shopify", "headless", "cms",
    "cypress", "jest",
    "react native", "postgresql", "node.js", "nodejs",
]

TECH_SCORE_CAP = 10

# ── Recruiter / Talent-Acquisition funnel ─────────────────────────────────────
# Heuristic proxy for "a tech recruiter / talent-acquisition person is handling
# this" — these roles tend to be more responsive than auto-posted listings.
# We can't read the LinkedIn poster's title (JobSpy doesn't expose it), so we
# infer from description language + known recruiting/staffing agency names.
RECRUITER_SIGNALS = [
    r"talent acquisition",
    r"talent partner",
    r"talent advisor",
    r"\brecruiter\b",
    r"recruitment (consultant|partner|specialist|advisor|team)",
    r"\bheadhunter\b",
    r"executive search",
    r"sourcing (specialist|partner|manager)",
    r"(reach out|get in touch|connect) (to|with) (me|us|our team)",
    r"feel free to (reach|connect|contact|message) me",
    r"\bdm me\b",
    r"message me (directly|on linkedin)",
    r"contact me (directly|at|on)",
]

# Known tech / general staffing agencies (matched against the company name).
RECRUITER_AGENCIES = [
    "hays", "robert half", "michael page", "pagegroup", "page personnel",
    "randstad", "adecco", "hudson", "robert walters", "harvey nash",
    "nigel frank", "tiro partners", "talent international", "aquent",
    "understanding recruitment", "trust in soda", "oho group", "opus recruitment",
    "x4 group", "lorien", "sthree", "computer futures", "huxley",
    "frank recruitment", "la fosse", "salt", "austin fraser", "motion recruitment",
    "jobot", "cybercoders", "insight global", "teksystems", "reed",
    "recruitment", "recruiters", "staffing", "talent solutions",
]


def detect_recruiter(text: str, company: str = "") -> bool:
    """True if the listing looks recruiter / talent-acquisition handled."""
    t = (text or "").lower()
    c = (company or "").lower()
    if any(a in c for a in RECRUITER_AGENCIES):
        return True
    return any(re.search(p, t, re.I) for p in RECRUITER_SIGNALS)


# Map internal labels to the DB enum.
_LABELS = {
    "likely": "likely",
    "weak": "weak",
    "unknown": "unknown",
    "no": "no",
}


def score_text(text: str, extra_skills: list[str] | None = None) -> dict:
    """Score a job's text for sponsorship likelihood and tech fit.

    Sponsor labels:
      likely  — explicit strong signals (482, TSS, sponsorship, DAMA, ...)
      weak    — only soft signals (work rights / relocation mentioned)
      unknown — no mention either way
      no      — explicit exclusion (citizen only, security clearance, ...)

    `extra_skills` (from the user's profile in app_settings) are matched on top
    of the built-in TECH_KEYWORDS so jobs mentioning the user's own skills rank
    higher. Matches are de-duplicated case-insensitively and the score stays
    capped at TECH_SCORE_CAP.
    """
    t = (text or "").lower()

    pos_hits = [kw for kw in SPONSOR_POS if re.search(kw, t, re.I)]
    weak_hits = [kw for kw in SPONSOR_WEAK if re.search(kw, t, re.I)]
    neg_hits = [kw for kw in SPONSOR_NEG if re.search(kw, t, re.I)]

    hits: list[str] = []
    seen: set[str] = set()
    for kw in TECH_KEYWORDS + [s for s in (extra_skills or []) if s]:
        low = kw.lower()
        if low in seen:
            continue
        if low in t:
            hits.append(kw)
            seen.add(low)

    if neg_hits:
        label = _LABELS["no"]
    elif pos_hits:
        label = _LABELS["likely"]
    elif weak_hits:
        label = _LABELS["weak"]
    else:
        label = _LABELS["unknown"]

    return {
        "sponsorship_likelihood": label,
        "tech_hits": ", ".join(hits),
        "tech_score": min(len(hits), TECH_SCORE_CAP),
    }
