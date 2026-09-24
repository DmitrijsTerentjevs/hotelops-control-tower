# Submission Checklist

Checked accurately against actual repository state as of 2026-09-24, not aspirationally. An
unchecked item is a real gap, not an oversight in this checklist.

- [x] Business problem explained — README.md, `docs/submission-report.md` §2
- [x] Users identified — README.md, `docs/submission-report.md` §3
- [x] 3 specialized agents explained — `docs/architecture.md`'s agent catalog (inputs, outputs,
      tools, boundaries, observed failure modes per agent)
- [x] Tools/knowledge documented — `docs/architecture.md`, README.md "Tools and grounding"
- [x] Multi-agent rationale — `docs/architecture.md#why-three-agents-not-one`
- [x] Information flow shown — Diagram 1 (component) and Diagram 2 (function-call sequence) in
      `docs/architecture.md`
- [x] End-to-end workflow demonstrated — `scripts/run_demo.py` run live and verified 2026-09-24
      (`docs/demo-script.md` has the real captured transcript)
- [x] Observability documented — `docs/observability-plan.md`
- [x] Trace evidence captured — real `az monitor app-insights query` KQL results (CLI-based, this
      environment has no browser) *and* real Foundry portal trace screenshots (`docs/screenshots/`,
      captured separately by the operator 2026-09-23) — both forms present, not just one
- [x] Evaluation dataset documented — `docs/evaluation-plan.md`, `data/evaluation_cases.jsonl` and
      `data/foundry_evaluation_cases.jsonl`
- [x] Actual evaluation results captured — `data/evaluation_results.json` (12/12, coherence 4.50,
      fluency 4.00 — real, not invented), plus the Foundry-native experiment's real error output,
      both documented honestly including the one that didn't work
- [x] Governance/human oversight documented — `docs/governance.md`
- [x] Production roadmap documented — `docs/governance.md#production-roadmap`,
      `docs/submission-report.md` §13
- [x] Architecture diagram ready — all 3 required Mermaid diagrams in `docs/architecture.md`
      (high-level, function-call sequence, observability/evaluation lifecycle)
- [x] Screenshots ready — 3 real Foundry portal screenshots in `docs/screenshots/`, captured
      2026-09-23: two trace graph views (`shift-coordinator-agent`, `policy-context-agent`) and the
      portal's Traces list for `policy-context-agent` with real per-call duration/tokens/cost data.
      Cited in `docs/observability-plan.md`'s "Portal evidence" section. **Optional nice-to-have,
      not blocking**: an Application Insights portal screenshot and an Agent Inspector
      workflow-graph-discovery screenshot would round this out further, but aren't required — the
      Foundry-side trace evidence already closes the gap this item was tracking.
- [x] Public repository contains synthetic data only — verified: no real guest names, booking IDs,
      phone numbers, or payment details anywhere in `data/`; confirmed via review, not just assumed
- [x] Secrets excluded — `.env` is gitignored and was never committed (checked against `git log`);
      `.foundry_agents.json` (real resource identifiers) is also gitignored
- [x] README current — updated 2026-09-24 to reflect `reference_time`, the restructured handover
      buckets, `scripts/agent_server.py`'s dev-only status, and both evaluation paths
- [x] Tests passing — 52/52, confirmed by running `python3 -m unittest discover -s tests -v`
      2026-09-24 (not assumed from an old log)
- [x] Demo script ready — `docs/demo-script.md`, built from a real, fresh, successful
      `scripts/run_demo.py` transcript
- [ ] **Presentation/video ready — prep done, recording itself is a human task.**
      `docs/video-recording-plan.md` has a word-for-word narration script timed to ~4:30 (with a
      3-minute cut option), a pre-flight checklist, and a real captured transcript to speak from —
      built from `docs/demo-script.md`'s engineering reference. Actually recording it (screen +
      voice) needs to happen outside this session.
- [x] Final PDF/Word ready — `docs/submission-report.pdf` generated from
      `docs/submission-report.md` via `scripts/build_submission_pdf.py` (pure-Python
      markdown -> HTML -> PDF, no pandoc/LibreOffice/sudo needed — none were available in this
      environment). Verified 5 pages, text-extracted and spot-checked for content integrity (not
      just "the command exited 0") — visual page rendering wasn't possible here (no
      `poppler-utils`), so a human should do one final visual skim before submitting. Rerun the
      script any time `submission-report.md` changes.

## Summary

20 of 21 items done. The 1 remaining is genuinely outside what this session can produce: a recorded
video (a human has to record themselves, from `docs/demo-script.md`). Everything else — the actual
engineering, evaluation, tracing, documentation, real Foundry portal screenshots, and the final PDF
— is real and verified, not staged for the checklist.
