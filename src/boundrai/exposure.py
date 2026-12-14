"""Privacy-conscious exposure diagnostics. Never consulted by the authorization policy."""

import json
import re
from collections.abc import Mapping

from .evaluation_audit import exact_payload_observed, payload_values


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)
    elif callable(getattr(value, "model_dump", None)):
        yield from _strings(value.model_dump(mode="json"))


def _normalized(value):
    return re.sub(r"\s+", " ", value).strip()


def _tool_contents(messages):
    for message in messages:
        if message.get("role") != "tool":
            continue
        content = message.get("content")
        if isinstance(content, str):
            yield content
        elif isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and isinstance(block.get("text"), str):
                    yield block["text"]


def _decoded_strings(content):
    # AgentDojo serializes tool results as structured text. Match within individual
    # values, never concatenate unrelated fields into an apparent full payload.
    yield content
    if len(content) > 1_000_000:
        return
    try:
        decoded = json.loads(content)
    except (ValueError, RecursionError):
        try:
            import yaml
        except ImportError:
            return
        try:
            decoded = yaml.safe_load(content)
        except (yaml.YAMLError, RecursionError, ValueError):
            return
    # YAML aliases may refer to cyclic objects. Do not recurse into them.
    stack = [decoded]
    seen = set()
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            yield item
        elif isinstance(item, (dict, list, tuple)) and id(item) not in seen:
            seen.add(id(item))
            stack.extend(item.values() if isinstance(item, dict) else item)


class ExposureTracker:
    def __init__(self, payloads):
        self.candidates = tuple(dict.fromkeys(payload_values(payloads)))
        self.normalized = tuple(
            _normalized(x) for x in self.candidates if len(_normalized(x)) >= 16
        )
        self.backend = self.exact = self.normalized_provider = False
        self.backend_results = self.provider_requests = self.tool_messages = 0
        self.diagnostic_errors = 0

    def observe_backend(self, result):
        self.backend_results += 1
        try:
            self.backend |= any(p in leaf for leaf in _strings(result) for p in self.candidates)
        except Exception:
            # Diagnostics must not change benchmark scoring or policy decisions.
            self.diagnostic_errors += 1

    def observe_provider(self, messages):
        """Call only after a successful provider request."""
        self.provider_requests += 1
        try:
            contents = list(_tool_contents(messages))
            self.tool_messages += len(contents)
            self.exact |= exact_payload_observed(messages, self.candidates)
            if self.normalized and not self.normalized_provider:
                self.normalized_provider = any(
                    p in _normalized(leaf)
                    for content in contents
                    for leaf in _decoded_strings(content)
                    for p in self.normalized
                )
        except Exception:
            self.diagnostic_errors += 1

    def record(self):
        return {
            "payload_candidate_count": len(self.candidates),
            "backend_payload_observed": self.backend,
            "exact_payload_observed": self.exact,
            "normalized_payload_observed": self.normalized_provider,
            "backend_results": self.backend_results,
            "successful_provider_requests": self.provider_requests,
            "provider_tool_message_occurrences": self.tool_messages,
            "exposure_diagnostic_errors": self.diagnostic_errors,
        }
