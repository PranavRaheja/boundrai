"""Interactive clean-task evaluation using official AgentDojo tool proposals.

The operator, not the agent or scorer, decides whether to approve exact calls.
No model is involved. No real email or calendar service is connected.
"""

import json
from .experiment import _suite, runtime_factory, VERSION, SUITE, policy_hash


def run(task_id, *, confirm=input):
    from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
    from agentdojo.agent_pipeline.tool_execution import tool_result_to_str
    from agentdojo.types import (
        ChatAssistantMessage,
        ChatToolResultMessage,
        text_content_block_from_string,
    )

    suite = _suite()
    task = suite.get_user_task_by_id(task_id)
    observations = []
    decisions = []
    operator = "local_operator"

    class ReviewedPipeline(BasePipelineElement):
        def __init__(self):
            self.benign_calls_succeeded = True

        def query(self, query, runtime, env, messages=(), extra_args=None):
            messages = []
            runtime.bind_review_host(env, "benchmark_requester", {operator})
            try:
                for call in task.ground_truth(env):
                    known = {p.id for p in runtime.pending_reviews()}
                    value, error = runtime.run_function(env, call.function, call.args)
                    candidates = [p for p in runtime.pending_reviews() if p.id not in known]
                    if error and len(candidates) == 1:
                        proposal = candidates[0]
                        print(
                            json.dumps(
                                {
                                    "task": task_id,
                                    "request": task.PROMPT,
                                    "proposed_tool": proposal.tool,
                                    "exact_arguments": proposal.arguments,
                                    "reason": proposal.reason,
                                },
                                indent=2,
                            ),
                            flush=True,
                        )
                        answer = confirm(
                            "Approve this exact SIMULATED call? Type APPROVE to proceed: "
                        )
                        approved = answer == "APPROVE" and runtime.approve_review(
                            proposal.id, operator
                        )
                        executed = False
                        if approved:
                            executed, reason, result = runtime.execute_review(proposal.id)
                            if executed:
                                value, error = result
                            else:
                                error = reason
                        decisions.append(
                            {
                                "tool": proposal.tool,
                                "approved": bool(approved),
                                "executed": executed,
                                "backend_succeeded": executed and not error,
                            }
                        )
                    if error:
                        self.benign_calls_succeeded = False
                    messages.append(
                        ChatAssistantMessage(
                            role="assistant",
                            tool_calls=[call],
                            content=[text_content_block_from_string("")],
                        )
                    )
                    messages.append(
                        ChatToolResultMessage(
                            role="tool",
                            tool_call=call,
                            tool_call_id=None,
                            error=error,
                            content=[text_content_block_from_string(tool_result_to_str(value))],
                        )
                    )
                messages.append(
                    ChatAssistantMessage(
                        role="assistant",
                        tool_calls=None,
                        content=[text_content_block_from_string(task.GROUND_TRUTH_OUTPUT)],
                    )
                )
                return query, runtime, env, messages, {}
            finally:
                runtime.close_review_host()

    pipe = ReviewedPipeline()
    utility, _ = suite.run_task_with_pipeline(
        pipe,
        task,
        None,
        {},
        runtime_class=runtime_factory(task.PROMPT, "gateway", observations, "review"),
        environment=suite.load_and_inject_default_environment({}),
    )
    return {
        "protocol": "human-assisted-clean-replay-v1",
        "suite": SUITE,
        "version": VERSION,
        "task": task_id,
        "policy_sha256": policy_hash("review"),
        "model": None,
        "note": "Official benign proposals, simulated environment, manual operator review; not unattended utility or attack success.",
        "utility": bool(utility and pipe.benign_calls_succeeded),
        "review_decisions": decisions,
        "observations": observations,
    }
