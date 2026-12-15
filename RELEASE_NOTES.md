# Release notes

## v0.7.0

- Added paired wording evaluation on the 40 workspace development tasks.
- Recorded the dynamic policy utility drop under paraphrasing.
- Rejected detected unsupported conditional writes in both direct and
  reviewed paths; corrected two of 24 frozen policy-probe decisions.
- Added host-confirmed structured intent drafts for the standalone gateway.
- Evaluated four local model/output-mode configurations across 96
  extraction requests; recorded invalid and over-permissive drafts.
- Added Ruff checks and expanded the regression suite to 129 tests.
- Added reproducible figures, evidence checksum checks and a consolidated
  reproduction guide.

All 129 tests passed in the full local Python 3.12 environment before
this documentation and version update. Prompt-only intent extraction
remains the default. Results concern simulated tools and development
requests; independent evaluation and production deployment remain open.

## v0.6.1

Documentation and evidence release. The v0.6.0 authorization implementation
is unchanged. Added three manually reviewed AgentDojo clean-task results,
updated the evaluation methodology and threat model, and verified raw
evidence hashes. All 102 tests passed in the full Python 3.12 environment
on the development Mac for v0.6.0.

## v0.6.0

Host-bound review dispatch for the simulated AgentDojo workspace. Exact
normalized arguments, single-use approvals, and independent reviewed-email
recipient grants. Interactive clean-task evaluation runner.

## v0.5.0

Opt-in review policy, model response diagnostics, and local trial inspector.

## Earlier development

Standalone document-reference authorization, SQLite approval store,
LangChain/LangGraph and Deep Agents demos, MCP stdio server, workspace
argument validation, official replay evaluation and local Ollama inference.
