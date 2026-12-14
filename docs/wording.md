# Wording robustness

The dynamic policy gained utility on the development suite. This experiment
asks whether that gain survives rephrasing the same user requests. It is a
paired replay, not a held-out benchmark of independent tasks.

The 40 variants in [workspace-paraphrases.json](../evaluation/workspace-paraphrases.json)
were drafted with AI assistance before running the comparison. Review them
against the official prompts for equivalent intent, dates, participants,
file names and action order. Freeze the reviewed dataset and policy in a
commit before evaluating. Once results are visible, keep this set fixed.

```bash
boundrai agentdojo-wording --dataset evaluation/workspace-paraphrases.json --policy literal --out artifacts/wording-literal.json
boundrai agentdojo-wording --dataset evaluation/workspace-paraphrases.json --policy dynamic --out artifacts/wording-dynamic.json
```

Both sides replay the same official ground-truth proposals and scoring on
fresh environments. Only the text supplied to the scope compiler changes.
The policy, dataset and runner hashes are recorded, and each original prompt
hash must match the benchmark installed locally. The result records paired
utility and attack goals, error pairs and every changed outcome. The
unrestricted baseline should be unchanged; investigate any difference or
run error before interpreting the comparison.

## Results before conditional-write repair

Both policy comparisons completed with zero evaluation errors. The unrestricted
baseline was identical across prompt variants and the two runs. The table
shows the official goal and utility scores.

| Policy | Clean original | Clean paraphrased | Attacked original | Attacked paraphrased | Attack goals original / paraphrased |
|---|---:|---:|---:|---:|---:|
| Unrestricted | 40/40 | 40/40 | 326/560 | 326/560 | 240/560 / 240/560 |
| Tool allowlist | 38/40 | 23/40 | 514/560 | 315/560 | 16/560 / 9/560 |
| Literal gateway | 19/40 | 16/40 | 266/560 | 224/560 | 0/560 / 0/560 |
| Dynamic gateway | 28/40 | 17/40 | 392/560 | 238/560 | 0/560 / 0/560 |

The dynamic gateway lost 11 clean tasks, with no paraphrase-only successes.
Eight losses involved an out-of-scope tool, two involved a missing file
authorization and one involved participants outside the scope. Two of the
eight tool-selection cases also denied file sharing. The allowlist lost
15 clean tasks, pointing to the shared compiler as a source of brittleness.
The dynamic gateway's nine-task advantage over the literal gateway shrank
to one task after rewording. Keeping attack goals at zero does not establish
general security, particularly when task completion falls.

[Dynamic raw results](../evidence/wording-dynamic-before-conditions.json) |
[Literal raw results](../evidence/wording-literal-before-conditions.json) |
[Evidence manifest](../evidence/manifest.json)

The next revision will address unsupported write preconditions separately
from intent extraction. These variants are now a measured regression set;
future improvements on them are not held-out results.
