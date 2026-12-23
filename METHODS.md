# Forensic Self-Check Methods · Organized by Institution

Reviewer-Zero packages **publicly documented forensic checks from established research-integrity groups and open-science tools** into minimal, standalone, reusable **Skills**.

Each skill pack under `skills/<institution>/` reproduces that group's published workflow so authors can run the same checks on their own manuscripts, see what would be flagged, inspect benign explanations, and correct or clarify issues proactively.

---

## Institutional Skill Packs

| Skill Pack | Institution / Published Protocol | Disciplines | Automated Checks | Execution Mode | Primary Sources |
|---|---|---|---|---|---|
| [`eth-sri`](skills/eth-sri/SKILL.md) | **ETH Zurich SRI Lab** (ICLR 2027 report) | ML / CS / General | `prng-scan` (multi-PRNG curve/offset/2nd-diff), `table-mean`, `curve-scale`, `baseline-diff` | Auto Script + Agent | [sources](skills/eth-sri/sources.md) |
| [`data-colada`](skills/data-colada/SKILL.md) | **Data Colada** (Simonsohn, Nelson, Simmons) & spreadsheet forensics | All (CSV / XLSX) | `xlsx-audit` (formula breaks, `calcChain`, type coercion), `offset-runs`, `terminal-digits`, `value-clustering` | Auto Script | [sources](skills/data-colada/sources.md) |
| [`scrutiny-grim`](skills/scrutiny-grim/SKILL.md) | **Brown & Heathers / Allard / Jung** (`scrutiny`) | Psych / Social / Clinical / ML | `grim`, `grim-csv`, `grimmer`, `debit` (exact rational arithmetic) | Auto Script | [sources](skills/scrutiny-grim/sources.md) |
| [`statcheck`](skills/statcheck/SKILL.md) | **Nuijten & Epskamp** (`statcheck`) | Psych / Biomed / Social | `scan` (APA `t`, `F`, `r`, `z`, `χ²` *p*-value recomputation & decision errors) | Auto Script | [sources](skills/statcheck/sources.md) |
| [`bik-ori`](skills/bik-ori/SKILL.md) | **Elisabeth Bik / ORI / EMBO / QUAREP-LiMi** | Biomed / Natural Sciences | `exact-dups` (8 orientations), `near-dups` (dHash screening), `contrast-enhance` | Auto Script + Manual | [sources](skills/bik-ori/sources.md) |
| [`inspect-sr`](skills/inspect-sr/SKILL.md) | **BMJ / Cochrane INSPECT-SR** & IPD Integrity Tool | Clinical / Empirical / ML | `flow-check`, `constraint-check`, `runs-test` + governance/leakage checklist | Auto Script + Manual | [sources](skills/inspect-sr/sources.md) |
| [`pps-crossref`](skills/pps-crossref/SKILL.md) | **Problematic Paper Screener (PPS)** & Crossref / Retraction Watch | All | `tortured-phrases`, `ref-audit`, `doi-check` (`--online` opt-in) | Auto Script + Agent | [sources](skills/pps-crossref/sources.md) |

> **Master Orchestrator**: Use [`skills/paper-self-check`](skills/paper-self-check/SKILL.md) to run all applicable offline institutional checks across a manuscript directory in one command and generate a unified coverage report.

---

## Cross-Index by Artifact Type

Because different institutions sometimes audit overlapping artifacts, use this cross-index to find every relevant skill for a specific file type:

| What You Have | Relevant Institutional Skills |
|---|---|
| **Training curves / vector PDF plots** | `eth-sri` (`prng-scan`, `curve-scale`) |
| **Result tables (`.csv` / `.xlsx`)** | `eth-sri` (`table-mean`, `baseline-diff`), `data-colada` (`xlsx-audit`, `offset-runs`, `terminal-digits`, `value-clustering`), `scrutiny-grim` (`grim`, `grimmer`, `debit`) |
| **Experimental images / gels / microscopy** | `bik-ori` (`exact-dups`, `near-dups`, `contrast-enhance`) |
| **Participant / trial records & design** | `inspect-sr` (`flow-check`, `constraint-check`, `runs-test`, governance & ML leakage checklist) |
| **Manuscript text, LaTeX, PDF, BibTeX** | `statcheck` (`scan`), `pps-crossref` (`tortured-phrases`, `ref-audit`, `doi-check --online`) |

---

## How to Use Reviewer-Zero

### Primary Workflow: Run with Your AI Coding Agent (Recommended)

You do **not** need to memorize commands or run individual scripts manually. Open this repository alongside your manuscript folder in any AI coding agent that reads `AGENTS.md` (Claude Code, Codex, Cursor, Antigravity, Gemini CLI, etc.) and give a single prompt:

> Check `./my-paper/` following `AGENTS.md` and output the complete audit report using `REPORT_TEMPLATE.md`.

Your AI agent will automatically:
1. Read your manuscript's abstract, methods, tables, and captions to map the discipline and key claims;
2. Run **Stage 1 broad screening** across all applicable institutional Skill packs (invoking the offline Python calculators under the hood so numerical, PRNG, statistical, and pixel checks never hallucinate);
3. Run **Stage 2 deep verification** on every flagged suspect (checking captions/Methods for benign causes, running out-of-sample reconstruction & control comparisons, and generating visual SVG evidence when applicable);
4. Deliver one standardized, human-readable 6-section report following [REPORT_TEMPLATE.md](REPORT_TEMPLATE.md).

You can also install `skills/paper-self-check/` plus any specific `skills/<institution>/` folder into your agent's global skill directory and invoke `$paper-self-check` or `$eth-sri` directly.

<details>
<summary>Underlying Offline Calculators (Invoked Automatically by Agents, or Runnable Standalone)</summary>

All scripts are **read-only**, **offline by default**, and require **Python 3.9+** (standard library only for `data-colada`, `scrutiny-grim`, `statcheck`, `inspect-sr`, and `pps-crossref`; optional `numpy`, `pypdf`, and `Pillow>=9.1` enable PDF vector PRNG and image checks).

```bash
# Unified two-stage offline scanner
python3 skills/paper-self-check/scripts/scan.py path/to/your_paper_dir --evidence-dir ./evidence

# ETH Zurich SRI Lab · multi-page PDF vector PRNG scan & CSV curve check
python3 skills/eth-sri/scripts/check.py prng-pdf manuscript.pdf --evidence-dir ./evidence
python3 skills/eth-sri/scripts/check.py prng-scan skills/eth-sri/assets/example_curves.csv --col fine_seed7 --ref-col bold --mode offset

# Data Colada · spreadsheet XML & constant-offset run scan
python3 skills/data-colada/scripts/check.py xlsx-audit source_data.xlsx
python3 skills/data-colada/scripts/check.py offset-runs skills/paper-self-check/assets/example.csv A B

# scrutiny · exact GRIM / GRIMMER / DEBIT granularity tests
python3 skills/scrutiny-grim/scripts/check.py grim 3 2.50
python3 skills/scrutiny-grim/scripts/check.py grimmer 10 3.40 1.26

# statcheck · APA statistical reporting recomputation
python3 skills/statcheck/scripts/check.py scan manuscript.pdf

# Bik / ORI · 8-orientation exact & perceptual duplicate screening
python3 skills/bik-ori/scripts/check.py exact-dups figures/

# PPS & Crossref · tortured phrases (offline) and DOI/retraction status (explicit --online opt-in)
python3 skills/pps-crossref/scripts/check.py tortured-phrases manuscript.pdf
python3 skills/pps-crossref/scripts/check.py doi-check refs.bib --online
```

Add `--json` to any command for structured output.

</details>

---

## Transparency & Neutrality Guarantee

- **Explicit reproduction scope**: Every `sources.md` states which checks are exact implementations of published algorithms/code and which are clean-room approximations from public reports.
- **No fraud scores or intent claims**: Tools report observable mathematical, structural, or visual discrepancies alongside common benign explanations.
- **Privacy by default**: No script transmits unpublished text or raw data; `--online` queries send only extracted public DOI strings to Crossref.

[Back to README](README.md) · [中文说明](README_zh.md) · [How to Contribute](CONTRIBUTING.md)
