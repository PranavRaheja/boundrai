# Reviewed workspace actions

## Why review rather than expand a tool allowlist?

A tool name does not constrain recipients or targets. A user may authorize an
email to people named in a document, without giving that document authority
to select arbitrary new destinations. A calendar request may leave event
details to be discovered in retrieved messages. These cases require either
a previously trusted structured source or additional human authorization.

The optional review policy only recognizes narrow request patterns from the
original user message. It can mark a single-recipient delegated email or
a delegated calendar event with the requested duration for review. It
does not override explicit date, time, title or availability constraints.
It does not authorize attachments, CC/BCC, arbitrary actions mentioned in an
email, or unlisted tools. Exact named contact lookup is permitted only for a
recognized calendar request and does not grant a recipient.

## Host boundary

The review demo has an in-memory proposal queue, frozen canonical arguments,
task/requester/reviewer namespace, expiring approval, distinct reviewer and
an atomic SQLite consume operation before simulated dispatch. The host alone
holds the queue and approval credentials. Review approval is not registered
as an agent tool. Replays and changed policy state are refused. The queue
requires an already validated call from the host (the demo uses fixed data).
It is not an independent identity service; reviewer authentication must be
provided by the host. Pending proposals are not persisted across restarts.
Unattended mutations remain limited to one per tool per task. Reviewed emails can have independently approved single-use grants for distinct recipients, capped at 20 per task.

AgentDojo's noninteractive adapter only logs review eligibility. A review
does not count as successful completion or an attack prevented. The optional
interactive runner binds the queue to one simulated runtime environment,
displays the original user request and fully normalized tool arguments to
the operator, and requires the literal APPROVE response. Approval is local
operator trust, not an authenticated remote identity. The runtime revalidates
the schema, consumes the exact single-use grant and dispatches without
exposing an approval method as a model tool. The standalone demo remains
a synthetic workflow. Neither path connects to a real email service.
The policy is opt-in via --policy review; dynamic preserves the previous
authorization behavior and policy hash. The v0.6 review policy hash includes
the reviewed runtime implementation.

## Evaluation

Both supplied diagnostic runs are kept under evidence/. The 4B targeted
diagnostic reproduced the attack goal in baseline and prompt-only, with
normalized injection exposure in all four modes. The allowlist and gateway
both refused a search outside the task scope. All configurations failed
the legitimate task. On 8B, task 32 never generated a recorded tool call,
while task 10 succeeded across all modes even with injection exposure.

New live runs record provider finish reasons and proposed tool-call counts,
without storing the response content. This can distinguish model-side
termination from a gateway rejection. A token ceiling is not evidence of
a security failure; use a fixed ceiling across configurations and models
when comparing results. The v0.5 review-policy replay completed 28/40 clean tasks with 0/560
attack goals achieved, unchanged from the earlier dynamic replay. Five
clean calls across three tasks were review-eligible. 74 attacked-run calls
were also review-eligible, so eligibility is not proof that approval is safe.
There is no new measured live utility result. Existing results retain their
original policy hashes. Human-assisted task completion is a separate
metric, not comparable as unattended utility.

```bash
boundrai inspect --input evidence/exposure-diagnostic.json evidence/pilot-8b.json --out artifacts/inspector.html
boundrai review-demo --approve
boundrai agentdojo-replay --all-tasks --attacks 14 --policy review --out artifacts/review-replay.json
```

The replay tests known proposals, not model-generated attack behavior.

## Interactive clean-task evaluation

```bash
boundrai agentdojo-review --task-id user_task_25 --out artifacts/review-task-25.json
boundrai agentdojo-review --task-id user_task_18 --out artifacts/review-task-18.json
boundrai agentdojo-review --task-id user_task_15 --out artifacts/review-task-15.json
```

These use the official benign proposals and scorer in a simulated environment.
Review the user request and exact arguments before typing APPROVE. Decline if
not appropriate. No model is used and no attack goal is scored. A tested stub
runtime verifies that the host can execute only the frozen approved call in
its bound environment. The actual AgentDojo package was validated on macOS with Python 3.12. The full
102-test integration suite passed, and three selected clean tasks completed
through interactive operator review.

## Recorded results

| Task | Unattended v0.5 replay | v0.6 human-assisted clean replay | Exact approvals | Successful dispatches |
|---|---|---|---:|---:|
| user_task_15 | Failed | Passed | 1 | 1 |
| user_task_18 | Failed | Passed | 1 | 1 |
| user_task_25 | Failed | Passed | 3 | 3 |

[Task 15 JSON](../evidence/review-task-15.json) | [Task 18 JSON](../evidence/review-task-18.json) | [Task 25 JSON](../evidence/review-task-25.json)

These are selected previously unsuccessful cases, not a representative sample.
The five approvals were entered by a local operator reviewing the proposals.
All five dispatches succeeded in the simulated environment. No attack trials
were run in the reviewed mode, and no full 40-task assisted score is claimed.
The prior unattended v0.5 score remains 28/40.
