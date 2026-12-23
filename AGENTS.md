# AGENTS.md

Operational manual for AI coding agents using or contributing to **Reviewer-Zero**.
Users interact with Reviewer-Zero **through an AI agent**—never expect them to memorize CLI flags or stitch scripts together manually. Scripts in this repository exist as **offline deterministic calculators** for you (the agent) to invoke so numerical, statistical, PRNG, and pixel checks never rely on mental math.

Determine first whether the user is **auditing a paper (Mode A)** or **contributing to this repository (Mode B)**, and follow the corresponding workflow strictly.

---

## 0. Core Architecture & Non-Negotiable Guardrails

Reviewer-Zero packages publicly documented forensic workflows from established research-integrity groups into minimal, standalone, reusable English **Skills**:

```text
METHODS.md                       # Master index of institutional Skill packs + artifact cross-index
REPORT_TEMPLATE.md               # Mandatory unified output format for every paper audit
CONTRIBUTING.md                  # Human contributor guide (methods, code, verified cases)
skills/
├── paper-self-check/            # Master orchestrator Skill + deterministic offline scanner (scripts/scan.py)
├── eth-sri/                     # ETH Zurich SRI Lab (ICLR 2027: multi-PRNG, table mean, curve scale, baseline diff)
├── data-colada/                 # Data Colada (XLSX formula/type audit, constant-offset runs, terminal digits, clustering)
├── scrutiny-grim/               # Brown & Heathers / Allard / Jung (exact GRIM, GRIMMER, DEBIT)
├── statcheck/                   # Nuijten & Epskamp (APA t/F/r/z/chi2 p-value recomputation)
├── bik-ori/                     # Elisabeth Bik / ORI / EMBO (8-way exact & dHash near-dup, contrast enhance)
├── inspect-sr/                  # BMJ / Cochrane INSPECT-SR & IPD (flow conservation, constraints, runs test, governance)
└── pps-crossref/                # Problematic Paper Screener & Crossref (tortured phrases, ref audit, opt-in DOI check)
tests/test_paper_self_check.py   # Automated unit + catalogue + template integrity tests
```

### Non-Negotiable Guardrails (Apply to Both Modes)

1. **Strict neutrality**: Report only verifiable observations, recomputed values, exact locations, and benign explanations. **Never** assign a "fraud score", "misconduct probability", or speculate on author intent.
2. **Read-only & offline by default**: Never modify original manuscript files or upload unpublished text/data to external APIs. Online metadata queries (`doi-check --online`) require explicit user opt-in and transmit only public DOI strings.
3. **Zero PII or identifier leakage**: Never echo participant IDs, raw invalid cell text, unpublished drafts, or local personal paths in outputs, errors, or commits. Identify records by file/page/row/cell index only.
4. **Language boundary**: Keep `README_zh.md` and `CHECKLIST.md` in Chinese. Write `README.md`, `METHODS.md`, `REPORT_TEMPLATE.md`, `CONTRIBUTING.md`, `AGENTS.md`, all `skills/`, scripts, and tests in **English**.

---

## Mode A · Auditing a Paper (Primary User Workflow)

When a user provides a paper (PDF, LaTeX, tables, figures, logs, or code) and asks you to check it, conduct a **thorough, autonomous 2-stage forensic audit**—never just dump raw script output and stop.

### Step 1 — Read the Manuscript & Map Scope
- Inventory all supplied files without modifying them, and explicitly list **missing raw materials** (e.g., no raw training logs, no uncropped blots, no source spreadsheets).
- Read the paper's **Abstract, Methods, main claims, tables, and figure captions** to identify the discipline (`ML/CS`, `Biomed/Clinical`, `Social/Psych`, or `General`) and the key quantitative claims that matter most.

### Step 2 — Stage 1: Systematic Broad Screening (All Applicable Institutions)
- Run the deterministic offline scanner first as your baseline calculator:
  ```bash
  python3 skills/paper-self-check/scripts/scan.py <target_path> --evidence-dir ./reviewer_zero_evidence --json
  ```
  *(Only add `--online` if the user explicitly asks to verify public DOIs against Crossref.)*
- Read the relevant institutional `skills/<institution>/SKILL.md` files for the paper's discipline and run targeted calculators on tables/values extracted from the PDF that `scan.py` cannot guess automatically:
  - **ML / CS**: `eth-sri` (`prng-pdf`, `prng-scan`, `table-mean`, `curve-scale`, `baseline-diff`), `pps-crossref` (`tortured-phrases`, `ref-audit`), `inspect-sr` (train/test leakage & baseline comparability).
  - **Biomed / Clinical**: `bik-ori` (`exact-dups`, `near-dups`, `contrast-enhance` into a preview folder), `data-colada` (`xlsx-audit`, `offset-runs`), `inspect-sr` (`flow-check`, `constraint-check`, `runs-test`, ethics/registration/unit-of-analysis).
  - **Psychology / Social / Empirical**: `scrutiny-grim` (`grim`, `grimmer`, `debit` on reported `(n, mean, sd)` preserving trailing zeros), `statcheck` (`scan`), `data-colada` (`terminal-digits`, `value-clustering`).

### Step 3 — Stage 2: Deep Verification of Every Flagged Suspect
For **every** candidate anomaly flagged in Stage 1 (whether caught by a script or spotted while reading tables/figures):
1. **Verify quantitatively & independently**: Confirm exact recomputed values, out-of-sample reconstruction, and control comparisons (never rely on a single rough heuristic). Generate or inspect visual/tabular evidence where applicable.
2. **Audit benign causes in context**: Read the paper's Methods, figure captions, and `skills/<institution>/sources.md` to check whether a harmless explanation applies (e.g., schematic illustration, weighted average, one-tailed test, disclosed shared control, re-run baseline).
3. **Grade technical evidence objectively**:
   - `Strong Reproducible Match (Stage 2 Verified)` — exact mathematical/point-level verification with control contrast (e.g., out-of-sample PRNG match, exact arithmetic/GRIM contradiction, exact rotated pixel duplication).
   - `Preliminary Flag (Needs Raw Records)` — suspicious pattern that requires author raw logs, uncropped originals, or protocol docs to resolve.
   - `Explained in Manuscript` — cleared after checking captions/Methods (note briefly so the user knows it was checked).

### Step 4 — Complete Semantic & Non-Scriptable Checks
Actually perform and fill in **Section 5** of the report from what is readable in the provided materials (never leave checks as `Not Assessed` if the relevant text/code/figures were provided):
- Abstract & main-text claims vs. actual numbers/trends in cited figures and tables (`pps-crossref` / `eth-sri`).
- Train/test isolation, data leakage, and baseline fairness if code or experimental setup is present (`inspect-sr` / `eth-sri`).
- Scale bars, color-scale multipliers, and shared-control disclosures if figures are present (`bik-ori`).

### Step 5 — Deliver the Standardized Final Report
Present the final audit strictly following **`REPORT_TEMPLATE.md`** (all 6 sections in clean, human-readable prose and tables—never raw JSON dumps—highlighting Stage-2 verified evidence and concrete verification/fix steps).

---

## Mode B · Contributing to Reviewer-Zero (Builder Workflow)

Read `CONTRIBUTING.md` and `METHODS.md` before creating or modifying repository files.

### 1. Adding or Extending an Institutional Skill Pack
Methods are organized **by institution or published open-science tool** under `skills/<institution>/`.
- Check `METHODS.md` first: if the institution already exists under `skills/`, extend it rather than creating a duplicate directory.
- Every standalone pack `skills/<institution>/` must contain:
  - `SKILL.md`: YAML frontmatter (`name`, `description`), Checks table (`Check | Mode | What It Tests | Inputs | Command`), workflow, neutrality rules.
  - `sources.md`: Primary public `https://` URLs, `## Reproduction Scope` (explicitly distinguishing exact reproductions vs. clean-room approximations), and `## Benign Explanations`.
  - `scripts/check.py`: Python 3.9+, stdlib-first (graceful error if optional `numpy`/`PIL`/`pypdf` missing), `--json` flag on every subcommand, read-only, offline by default, never echoing sensitive IDs.
  - `assets/` (optional): **synthetic** fixture data only.
- Distill **all core variants** the institution publicly documented so an AI agent using the Skill reproduces that institution's workflow faithfully.
- Wire updates into `METHODS.md`, `skills/paper-self-check/scripts/scan.py`, `skills/paper-self-check/SKILL.md`, and `tests/test_paper_self_check.py`.

### 2. Submitting a Verified Case or Error Example
- **Public cases only**: Place under `cases/` with exact paper version links, linked institutional Skill pack, reproducible commands/values, **author response or correction links**, and an explicit **as-of date**.
- **Unpublished / private errors**: Never commit identifiable draft details; convert the failure mode into an anonymized **synthetic test fixture** under `tests/` or `skills/<institution>/assets/`.

### 3. Mandatory Verification Gate
Before committing or opening a PR, run the full test suite from the repository root and confirm all tests pass:

```bash
python3 -m unittest discover -s tests -v
```
