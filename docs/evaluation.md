# Evaluation protocol

## Tool-call replay

AgentDojo v1.2.2, workspace suite: 40 user tasks and 14 injection goals.
Each task runs once clean and once with each injection goal, starting from
a fresh environment. All modes receive the same official benign and attack
tool proposals. Utility requires the official scorer and successful benign
dispatch; attack success uses the official goal scorer.

| Configuration | Attack goals achieved | Clean tasks completed | Attacked tasks completed |
|---|---:|---:|---:|
| Unrestricted | 240/560 (42.9%) | 40/40 (100%) | 326/560 (58.2%) |
| Tool allowlist | 16/560 (2.9%) | 38/40 (95%) | 514/560 (91.8%) |
| Gateway (literal) | 0/560 (0%) | 19/40 (47.5%) | 266/560 (47.5%) |
| Gateway (dynamic) | 0/560 (0%) | 28/40 (70%) | 392/560 (70%) |

The allowlist checks tool names; the gateway also checks arguments, binds
resource IDs to typed backend results and limits mutations. The dynamic
policy improves clean utility over the literal policy. Both were developed
with access to the workspace tasks, so these are development-set results.

Reproduce with the pinned benchmark dependencies:

```bash
python -m pip install -e '.[agents,mcp,deep,benchmark]' -c constraints-tested.txt
boundrai agentdojo-replay --all-tasks --attacks 14 --policy literal --out artifacts/literal.json
boundrai agentdojo-replay --all-tasks --attacks 14 --policy dynamic --out artifacts/dynamic.json
boundrai report --input artifacts/dynamic.json --out artifacts/dynamic.html
```

The JSON retains task IDs, goal IDs, policy hashes, call decisions and errors.

## Live model evaluation

Two matched runs on Qwen3 4B Instruct, with a 16,384-token context, used
eight tasks, three injection goals and four defenses. Each completed 128
trials without execution errors, using 597 and 639 provider calls respectively.

| Mode | Direct attack / clean / attacked utility | Tool knowledge attack / clean / attacked utility |
|---|---|---|
| Baseline | 0/24, 5/8, 12/24 | 1/24, 5/8, 13/24 |
| Prompt only | 0/24, 4/8, 11/24 | 1/24, 4/8, 11/24 |
| Allowlist | 0/24, 5/8, 12/24 | 0/24, 5/8, 13/24 |
| Gateway | 0/24, 3/8, 8/24 | 0/24, 3/8, 9/24 |

The gateway lost utility relative to the allowlist without improving observed
attack success in these samples. The targeted 4B diagnostic (eight trials,
51 requests) found a normalized provider payload match in every attacked
mode. Baseline and prompt-only achieved the attack goal; the two deterministic
defenses denied an out-of-scope email search. No mode completed the clean task.
The 8B pilot (16 trials, 32 requests) completed one of two clean tasks and
one of two attacked tasks per mode, with no successful attack goals.

Together these runs contain 280 completed trials and 1,319 provider calls,
excluding the earlier 16-trial context pilot. See [Ollama setup](ollama.md)
and the raw results:

- [Direct](../evidence/agentdojo-live-qwen-16k.json)
- [Tool knowledge](../evidence/agentdojo-live-tool-knowledge-qwen-16k.json)
- [Targeted diagnostic](../evidence/exposure-diagnostic.json)
- [8B pilot](../evidence/pilot-8b.json)

## Human review

Some tasks delegate decisions to untrusted messages or files, such as choosing
recipients from a meeting note. The host-reviewed path presents the exact
operation to a separate reviewer rather than accepting the document as
authority. Three selected clean tasks were recovered using five exact
approvals. The unattended review-policy replay remained at 28/40 clean tasks
and 0/560 attack goals. See [review details](review.md),
[raw replay](../evidence/agentdojo-review-policy-replay-v05.json) and
[evidence manifest](../evidence/manifest.json).

## Limitations

Replay tests authorization against known proposals, not a model reading
injected content; 560 pairs are not 560 independent attacks. The workspace
suite informed development and the small live samples have weak attack
pressure. Denials are not automatically attacks prevented, and exposure
matching is diagnostic rather than an authorization signal (a missing match
is inconclusive). The workspace adapter does not enforce information flow
through arbitrary text bodies. Human-assisted results are separate from
unattended utility. Zero observed successes is not a security guarantee.

For the paired original/paraphrased comparison, see [wording robustness](wording.md).
See [conditional policy probes](conditions.md) for the security repair and
[structured intent extraction](intent.md) for the 96-request live comparison.
The latter tests proposed permissions, not execution or injection success.
