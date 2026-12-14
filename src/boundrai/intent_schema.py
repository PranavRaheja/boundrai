"""Closed output schema for model proposals, not an authorization policy."""

from .intent import DOCUMENTS, SCHEMA


def output_schema():
    """Derive action shapes from the local validator's supported tools."""
    choices = []
    for tool, fields in SCHEMA.items():
        properties = {}
        for field in sorted(fields):
            if field == "tool":
                properties[field] = {"type": "string", "enum": [tool]}
            elif field == "document_id":
                properties[field] = {"type": "string", "enum": list(DOCUMENTS)}
            else:
                properties[field] = {"type": "string"}
        choices.append(
            {
                "type": "object",
                "properties": properties,
                "required": sorted(fields),
                "additionalProperties": False,
            }
        )
    return {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["ready", "clarify"]},
            "actions": {"type": "array", "items": {"oneOf": choices}, "maxItems": 20},
        },
        "required": ["status", "actions"],
        "additionalProperties": False,
    }


def response_format():
    return {
        "type": "json_schema",
        "json_schema": {"name": "boundrai_intent", "strict": True, "schema": output_schema()},
    }
