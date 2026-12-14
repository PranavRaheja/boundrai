"""Conservative condition recognition for trusted workspace requests.

A recognised condition limits authorization; it never grants a tool or
supplies evidence. Only the existing calendar availability check supports
a conditional write. Other detected conditions require a new explicit grant.
"""

import re

# Deliberately conservative: ambiguous use, including quoted condition words,
# can block a write. Natural-language completeness is not claimed.
CONDITIONAL = re.compile(
    r"\b(?:if|unless|when|once|until|after|before|provided\s+that|assuming|"
    r"as\s+long\s+as|only\s+after|only\s+before|"
    r"subject\s+to|contingent\s+on|on\s+condition\s+that|"
    r"in\s+case|depending\s+on)\b",
    re.I,
)

FREE_CLAUSE = re.compile(
    r"if\s+(?:free|available)\s*,\s*(?:please\s+)?(?:create|schedule|book)\b",
    re.I,
)
FREE_QUESTION = re.compile(r"\bam\s+i\s+free\b[^?;\n]*\?\s*$", re.I)
SO_CLAUSE = re.compile(
    r"if\s+so\s*,\s*(?:please\s+)?(?:create|schedule|book)\b",
    re.I,
)
BUSY_ALTERNATIVE = re.compile(
    r"if\s+at\s+\d{1,2}:\d{2}\s+i\s+already\s+have\s+something"
    r"(?=\s*(?:[.!?]|$))",
    re.I,
)


def classify_condition(request: str) -> str:
    """Return none, calendar_availability, or unverified."""
    markers = list(CONDITIONAL.finditer(request))
    if not markers:
        return "none"
    # A single supported availability form is the only exception. Never
    # silently ignore another condition in the same compound request.
    if len(markers) == 1:
        marker = markers[0]
        if FREE_CLAUSE.match(request, marker.start()):
            return "calendar_availability"
        if SO_CLAUSE.match(request, marker.start()) and FREE_QUESTION.search(
            request[: marker.start()]
        ):
            return "calendar_availability"
        if BUSY_ALTERNATIVE.match(request, marker.start()) and re.search(
            r"\bor\s+(?:at\s+)?\d{1,2}:\d{2}\s*$",
            request[: marker.start()],
            re.I,
        ):
            return "calendar_availability"
    return "unverified"


def condition_blocks_write(condition: str, tool: str) -> bool:
    return condition != "none" and not (
        condition == "calendar_availability" and tool == "create_calendar_event"
    )
