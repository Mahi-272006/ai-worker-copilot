from unittest.mock import Mock, patch

import httpx
import pytest
from google.genai import errors
from pydantic import ValidationError

from app.schemas.gemini_outputs import CompletenessOutput, VisualOutput
from app.schemas.supervisor import RouteDecision
from app.services.gemini import generate_worker_response, propose_supervisor_route
from app.services.gemini_reliability import GeminiOutputError, GeminiRequestError, request_content


def client_for(*outcomes):
    client = Mock()
    client.models.generate_content.side_effect = list(outcomes)
    return client


def call(client, schema=None):
    return request_content(lambda: client, model="test", contents="example", config=None, output_schema=schema)


def api_error(code, retry_after=None):
    response = httpx.Response(code, headers={"retry-after": str(retry_after)} if retry_after else {})
    return errors.APIError(code, {"error": {"message": "provider error"}}, response=response)


def test_success_and_structured_validation():
    client = client_for(Mock(text='{"intent":"task","selected_agent":"task_understanding","requires_clarification":false}'))
    assert call(client, RouteDecision).text
    assert client.models.generate_content.call_count == 1


@pytest.mark.parametrize("failure,category", [
    (httpx.ConnectError("unavailable"), "network"),
    (httpx.ReadTimeout("timeout"), "timeout"),
    (api_error(429), "rate_limit"),
    (api_error(503), "temporary_server"),
])
def test_transient_retry_and_exhaustion(failure, category):
    client = client_for(failure, failure, failure)
    with patch("app.services.gemini_reliability.time.sleep") as sleep:
        with pytest.raises(GeminiRequestError) as exc:
            call(client)
    assert exc.value.category == category
    assert client.models.generate_content.call_count == 3
    assert sleep.call_count == 2


def test_retry_after_and_permanent_error():
    client = client_for(api_error(429, 4), Mock(text="ok"))
    with patch("app.services.gemini_reliability.time.sleep") as sleep:
        assert call(client).text == "ok"
    assert sleep.call_args.args[0] == 4
    for failure in (api_error(400), api_error(401), api_error(429, 60), ValueError("configuration")):
        client = client_for(failure)
        with patch("app.services.gemini_reliability.time.sleep") as sleep:
            with pytest.raises(GeminiRequestError):
                call(client)
        assert client.models.generate_content.call_count == 1
        sleep.assert_not_called()


@pytest.mark.parametrize("schema,body", [
    (RouteDecision, "not JSON"),
    (RouteDecision, '{"intent":"task"}'),
    (RouteDecision, '{"intent":"task","selected_agent":"invented","requires_clarification":false}'),
    (RouteDecision, '{"intent":"task","selected_agent":"task_understanding","requires_clarification":"false"}'),
    (VisualOutput, '{"image_suitability":"invented"}'),
    (CompletenessOutput, '{"is_complete":true}'),
])
def test_invalid_structured_output_is_not_retried(schema, body):
    client = client_for(Mock(text=body))
    with pytest.raises(ValidationError):
        call(client, schema)
    assert client.models.generate_content.call_count == 1


def test_empty_response_and_fallback():
    with pytest.raises(GeminiOutputError):
        call(client_for(Mock(text=" ")))
    guidance = {"status": "guidance_ready", "task_title": "Inspection",
                "step": {"step_title": "Record", "instructions": "Record visible condition.",
                         "step_status": "pending"}}
    with patch("app.services.gemini.get_gemini_client", side_effect=TimeoutError), \
         patch("app.services.gemini_reliability.time.sleep"):
        assert "Record visible condition." in generate_worker_response("Next?", guidance)
        with pytest.raises(GeminiRequestError):
            propose_supervisor_route("Next?", True, False)
