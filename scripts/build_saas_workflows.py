"""Build inactive n8n integration templates; never alter the archived workflow."""

import json

from backend.app.core.config import PROJECT_ROOT


def node(name, kind, params, x, version=1):
    return {
        "id": name.lower().replace(" ", "-"),
        "name": name,
        "type": "n8n-nodes-base." + kind,
        "typeVersion": version,
        "position": [x, 300],
        "parameters": params,
    }


def build():
    target = PROJECT_ROOT / "automation/workflows"
    target.mkdir(exist_ok=True)
    upload = node(
        "Upload and queue",
        "httpRequest",
        {
            "method": "POST",
            "url": "={{ $env.DOCUMIND_BASE_URL + '/api/integrations/documents' }}",
            "authentication": "genericCredentialType",
            "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {
                "parameters": [{"name": "Idempotency-Key", "value": "={{ $json.event_key }}"}]
            },
            "sendBody": True,
            "contentType": "multipart-form-data",
            "bodyParameters": {
                "parameters": [
                    {
                        "parameterType": "formBinaryData",
                        "name": "file",
                        "inputDataFieldName": "data",
                    }
                ]
            },
            "options": {"timeout": 60000},
        },
        600,
        4.2,
    )
    upload.update(retryOnFail=True, maxTries=3, waitBetweenTries=3000)
    output = node(
        "Read machine result",
        "httpRequest",
        {
            "url": (
                "={{ $env.DOCUMIND_BASE_URL + '/api/integrations/documents/' + $json.document_id }}"
            ),
            "authentication": "genericCredentialType",
            "genericAuthType": "httpHeaderAuth",
            "options": {"timeout": 30000},
        },
        1040,
        4.2,
    )
    wait = node("Wait for worker", "wait", {"amount": 15, "unit": "seconds"}, 820, 1.1)
    validate = node(
        "Validate event",
        "code",
        {
            "jsCode": """
return $input.all().map(item => {
  const key = item.json.headers?.['idempotency-key'];
  if (!key || !/^[A-Za-z0-9_.:-]{8,128}$/.test(key))
    throw new Error('A stable Idempotency-Key is required');
  if (!item.binary?.data) throw new Error('Binary field data is required');
  return {json:{event_key:key},binary:{data:item.binary.data}};
});
"""
        },
        350,
        2,
    )
    webhook = node(
        "Authenticated webhook",
        "webhook",
        {
            "httpMethod": "POST",
            "path": "documind-ingress",
            "authentication": "headerAuth",
            "responseMode": "onReceived",
            "options": {"binaryPropertyName": "data"},
        },
        100,
        2,
    )
    email = node(
        "Email attachments",
        "emailReadImap",
        {
            "format": "resolved",
            "options": {"downloadAttachments": True},
            "postProcessAction": "nothing",
        },
        100,
        2,
    )
    attachments = node(
        "Prepare attachments",
        "code",
        {
            "jsCode": """
const out=[];
for (const item of $input.all()) {
  const message=item.json.messageId || item.json.metadata?.['message-id'];
  if(!message) throw new Error('Stable message ID required for idempotency');
  const encoded=Buffer.from(String(message)).toString('base64url');
  if(encoded.length>90) throw new Error('Use a shorter stable source ID');
  let i=0;
  for(const attachment of Object.values(item.binary||{}))
    out.push({json:{event_key:'email-'+encoded+'-'+i++},binary:{data:attachment}});
}
return out;
"""
        },
        350,
        2,
    )
    schedule = node(
        "Scheduled source",
        "scheduleTrigger",
        {"rule": {"interval": [{"field": "minutes", "minutesInterval": 5}]}},
        -100,
        1.2,
    )
    source = node(
        "Download configured source",
        "httpRequest",
        {
            "url": "={{ $env.DOCUMIND_SOURCE_URL }}",
            "authentication": "genericCredentialType",
            "genericAuthType": "httpHeaderAuth",
            "options": {
                "response": {
                    "response": {
                        "responseFormat": "file",
                        "outputPropertyName": "data",
                        "fullResponse": True,
                    }
                },
                "timeout": 30000,
            },
        },
        120,
        4.2,
    )
    event = node(
        "Stable source identity",
        "code",
        {
            "jsCode": """
return $input.all().map(item=>{
  const event=item.json.headers?.['x-event-id'] || item.json.headers?.etag;
  if(!event)throw new Error('Source must return X-Event-ID or ETag');
  const id=Buffer.from(String(event)).toString('base64url');
  if(id.length>90)throw new Error('Use a shorter stable source ID');
  if(!item.binary?.data)throw new Error('No source file received');
  return {json:{event_key:'source-'+id},binary:{data:item.binary.data}};
});
"""
        },
        350,
        2,
    )
    for name, first, prepare in [
        ("webhook", webhook, validate),
        ("email", email, attachments),
        ("scheduled", source, event),
    ]:
        nodes = [first, prepare, upload, wait, output]
        if name == "scheduled":
            nodes = [schedule] + nodes
        connections = {}
        for left, right in zip(nodes, nodes[1:]):
            connections[left["name"]] = {
                "main": [[{"node": right["name"], "type": "main", "index": 0}]]
            }
        payload = {
            "name": "DocuMind - " + name + " ingress (configuration required)",
            "active": False,
            "nodes": nodes,
            "connections": connections,
            "settings": {"executionOrder": "v1"},
            "meta": {"templateCredsSetupCompleted": False},
        }
        (target / ("saas-" + name + "-ingress.json")).write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
    print(
        (
            "Three inactive templates created. No n8n import, activation or ex"
            "ternal execution performed."
        )
    )


if __name__ == "__main__":
    build()
