"""The API can start and serve its contract without PostgreSQL or n8n."""


def test_health_returns_ok_json(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == {"status": "ok"}


def test_swagger_documentation_is_available(client):
    response = client.get("/docs")

    assert response.status_code == 200
    assert "swagger-ui" in response.text


def test_openapi_documents_health_and_uses_environment_settings(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "DocuMind AI Test"
    assert "get" in schema["paths"]["/health"]
