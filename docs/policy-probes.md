# Synthetic policy probes

These 24 cases test direct decisions on new fictional requests, with
expected authorization written before executing the cases. They are
AI-assisted engineering probes designed with knowledge of the current
policy, not an independent benchmark. They do not include tool schemas,
execution, live model output or stateful review.

```bash
boundrai policy-probes --dataset evaluation/policy-probes.json --out artifacts/policy-probes.json
```

The initial run matched 19 of 24 expected decisions. The two unexpected
allows are security gaps: conditional deletion and conditional sending
were authorized even though the policy had not established that the
stated condition was true. Three legitimate requests were denied:
a conversational email request, an explicit file share and a rephrased
calendar request.

The [raw result](../evidence/policy-probes.json) contains every case,
reason, and policy, dataset and runner hash. The policy was left unchanged
to preserve the baseline for the wording evaluation. The next policy
revision should reject unsupported conditional mutations and investigate
the utility failures separately. Rerun these fixed regression cases and
preserve the earlier result; do not treat a post-fix pass as independent
validation.

The formatted-policy rerun reproduced all 24 decisions, including the two
unsupported conditional writes and three unexpected denials. See the
[formatted baseline](../evidence/policy-probes-before-conditions.json).
