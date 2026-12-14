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

The evaluation has not yet been run. Record actual results, including
decreases and individual failures, in a separate commit. No policy updates
based on these results should be reported as held-out improvements.
