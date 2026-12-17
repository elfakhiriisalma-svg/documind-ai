"""Static export validation complements, but never substitutes for real n8n."""

import json

from backend.app.core.config import PROJECT_ROOT
from scripts.build_automation_workflow import OUTPUT, build


def test_export_is_reproducible_secret_free_and_has_safe_branches():
    workflow = json.loads((PROJECT_ROOT / OUTPUT).read_text(encoding="utf-8"))
    assert workflow == build()
    names = {node["name"] for node in workflow["nodes"]}
    types = {node["type"] for node in workflow["nodes"]}
    assert {
        "n8n-nodes-base.scheduleTrigger",
        "n8n-nodes-base.httpRequest",
        "n8n-nodes-base.if",
        "n8n-nodes-base.splitOut",
        "n8n-nodes-base.splitInBatches",
    } <= types
    assert not workflow["active"]
    serialized = json.dumps(workflow)
    for forbidden in ("AUTOMATION_TOKEN", "X-Automation-Token", "/approve", "/export", "0.0.0.0"):
        assert forbidden not in serialized
    for name, connection in workflow["connections"].items():
        assert name in names
        for outputs in connection["main"]:
            for edge in outputs:
                assert edge["node"] in names
    assert workflow["connections"]["Supported category"]["main"][1][0]["node"] == (
        "Ready for human review"
    )
    for node in workflow["nodes"]:
        if node["type"].endswith("httpRequest"):
            assert node["credentials"]["httpHeaderAuth"]["id"] == "documind-local-automation"
