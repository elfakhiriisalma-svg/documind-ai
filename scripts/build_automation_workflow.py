"""Generate a secret-free n8n 2.45.7 workflow; inference stays in FastAPI."""

import argparse
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

WORKFLOW_ID = "DocuMindAutomaticM7"
CREDENTIAL_ID = "documind-local-automation"
OUTPUT = Path("automation/workflows/documind-processing.json")


def build(base_url="http://127.0.0.1:8000", interval=5):
    nodes, connections = [], {}

    def node(name, kind, version, parameters, **extra):
        nodes.append(
            {
                "id": str(uuid5(NAMESPACE_URL, "documind/m7/" + name)),
                "name": name,
                "type": "n8n-nodes-base." + kind,
                "typeVersion": version,
                "position": [len(nodes) * 220, 0],
                "parameters": parameters,
                **extra,
            }
        )

    def link(source, target, output=0):
        slots = connections.setdefault(source, {"main": []})["main"]
        while len(slots) <= output:
            slots.append([])
        slots[output].append({"node": target, "type": "main", "index": 0})

    def condition(name, expression):
        node(
            name,
            "if",
            2.2,
            {
                "conditions": {
                    "options": {
                        "caseSensitive": True,
                        "leftValue": "",
                        "typeValidation": "strict",
                        "version": 2,
                    },
                    "conditions": [
                        {
                            "leftValue": expression,
                            "rightValue": True,
                            "operator": {
                                "type": "boolean",
                                "operation": "true",
                                "singleValue": True,
                            },
                        }
                    ],
                    "combinator": "and",
                },
                "options": {},
            },
        )

    def http(name, url, body=None, *, failure=False):
        parameters = {
            "url": url,
            "authentication": "genericCredentialType",
            "genericAuthType": "httpHeaderAuth",
            "options": {"timeout": 660000},
        }
        if body is not None:
            parameters.update(method="POST", sendBody=True, specifyBody="json", jsonBody=body)
        node(
            name,
            "httpRequest",
            4.2,
            parameters,
            credentials={
                "httpHeaderAuth": {"id": CREDENTIAL_ID, "name": "DocuMind automation header"}
            },
            onError="continueRegularOutput" if failure else "continueErrorOutput",
        )

    node(
        "Poll schedule",
        "scheduleTrigger",
        1.2,
        {"rule": {"interval": [{"field": "seconds", "secondsInterval": interval}]}},
    )
    http("Pending jobs", base_url + "/api/automation/jobs/pending?limit=5")
    condition("Jobs available", "={{ Array.isArray($json.jobs) && $json.jobs.length > 0 }}")
    node("Split jobs", "splitOut", 1, {"fieldToSplitOut": "jobs", "options": {}})
    node("One job at a time", "splitInBatches", 3, {"batchSize": 1, "options": {}})
    http(
        "Claim job",
        "=" + base_url + "/api/automation/jobs/{{ $json.id }}/claim",
        '{"worker_id":"n8n-local"}',
    )
    condition("Claimed", "={{ $json.claimed === true }}")
    body = "={{ { lease_token: $('Claim job').item.json.lease_token } }}"
    for stage, label in [
        ("extract", "Extract text"),
        ("classify", "Classify document"),
        ("fields", "Extract fields"),
        ("complete", "Ready for human review"),
    ]:
        http(
            label,
            "=" + base_url + "/api/automation/jobs/"
            "{{ $('Claim job').item.json.job.id }}/steps/" + stage,
            body,
        )
    condition("Extraction saved", "={{ $json.ok === true }}")
    condition("Classification saved", "={{ $json.ok === true }}")
    condition("Supported category", "={{ $json.allow_fields === true }}")
    condition("Fields saved", "={{ $json.ok === true }}")
    http(
        "Report interrupted request",
        "=" + base_url + "/api/automation/jobs/{{ $('Claim job').item.json.job.id }}/failure",
        "={{ { lease_token: $('Claim job').item.json.lease_token, "
        "error_code: 'worker_request_failed' } }}",
        failure=True,
    )
    link("Poll schedule", "Pending jobs")
    link("Pending jobs", "Jobs available")
    link("Jobs available", "Split jobs")
    link("Split jobs", "One job at a time")
    link("One job at a time", "Claim job", 1)
    link("Claim job", "Claimed")
    link("Claim job", "One job at a time", 1)
    link("Claimed", "Extract text")
    link("Claimed", "One job at a time", 1)
    for source, check, target in [
        ("Extract text", "Extraction saved", "Classify document"),
        ("Classify document", "Classification saved", "Supported category"),
        ("Extract fields", "Fields saved", "Ready for human review"),
    ]:
        link(source, check)
        link(source, "Report interrupted request", 1)
        link(check, target)
        link(check, "One job at a time", 1)
    link("Supported category", "Extract fields")
    link("Supported category", "Ready for human review", 1)
    link("Ready for human review", "One job at a time")
    link("Ready for human review", "Report interrupted request", 1)
    link("Report interrupted request", "One job at a time")
    return {
        "id": WORKFLOW_ID,
        "name": "DocuMind AI — Automatic Document Processing",
        "active": False,
        "nodes": nodes,
        "connections": connections,
        "settings": {
            "executionOrder": "v1",
            "timezone": "Africa/Casablanca",
            "saveDataSuccessExecution": "all",
            "saveDataErrorExecution": "all",
            "executionTimeout": 3600,
        },
        "pinData": {},
    }


if __name__ == "__main__":
    from backend.app.core.config import get_settings

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--interval",
        type=int,
        choices=range(5, 301),
        default=get_settings().automation_poll_seconds,
    )
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            build(args.api_base_url.rstrip("/"), args.interval), indent=2, ensure_ascii=False
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Secret-free workflow written to {args.output} (inactive until published).")
