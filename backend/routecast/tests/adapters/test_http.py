import httpx
import pytest
import respx

from routecast.adapters.http import get_with_retries, json_body
from routecast.ports import ProviderUnavailableError

URL = "https://provider.test/endpoint"


@respx.mock
def test_retries_transient_failures_then_succeeds(http_client, no_sleep):
    route = respx.get(URL).mock(
        side_effect=[httpx.Response(503), httpx.Response(429), httpx.Response(200, json={"ok": 1})]
    )
    response = get_with_retries(http_client, URL, {"a": 1}, provider="P")
    assert response.json() == {"ok": 1}
    assert route.call_count == 3
    assert len(no_sleep) == 2
    assert no_sleep[1] > no_sleep[0]  # exponential backoff


@respx.mock
def test_gives_up_after_retries(http_client, no_sleep):
    respx.get(URL).mock(return_value=httpx.Response(502))
    with pytest.raises(ProviderUnavailableError, match=r"P is unavailable \(HTTP 502\)"):
        get_with_retries(http_client, URL, {}, provider="P", retries=1)
    assert len(no_sleep) == 1


@respx.mock
@pytest.mark.parametrize(
    ("error", "message"),
    [(httpx.ReadTimeout("slow"), "P timed out"), (httpx.ConnectError("down"), "Could not reach P")],
)
def test_network_errors_become_unavailable(http_client, no_sleep, error, message):
    respx.get(URL).mock(side_effect=error)
    with pytest.raises(ProviderUnavailableError, match=message):
        get_with_retries(http_client, URL, {}, provider="P")


@respx.mock
def test_client_errors_are_returned_without_retry(http_client, no_sleep):
    route = respx.get(URL).mock(return_value=httpx.Response(400, json={"bad": True}))
    response = get_with_retries(http_client, URL, {}, provider="P")
    assert response.status_code == 400
    assert route.call_count == 1
    assert no_sleep == []


def test_error_messages_never_contain_the_url(http_client, no_sleep):
    with respx.mock:
        respx.get(URL).mock(side_effect=httpx.ConnectError("down"))
        with pytest.raises(ProviderUnavailableError) as info:
            get_with_retries(http_client, URL, {"key": "secret"}, provider="P")
    assert "secret" not in str(info.value)
    assert "provider.test" not in str(info.value)


def test_json_body_rejects_garbage():
    with pytest.raises(ProviderUnavailableError, match="unreadable"):
        json_body(httpx.Response(200, text="<html>"), "P")
