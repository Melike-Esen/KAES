import asyncio

import httpx
import pytest

from backend.app.fetcher import FetchError, HttpFetcher, MockFetcher, parse_payload
from backend.app.schemas import EndpointConfig, Settings


def test_parse_payload_dict_format_with_turkish_strings():
    payload = {
        "meta": {"time": 1},
        "data": {
            "CEYREK_YENI": {"code": "CEYREK_YENI", "alis": "9.950,00", "satis": "10.150,50"},
            "AYAR22": {"alis": 5640.5, "satis": "5790"},
            "BOZUK": {"alis": "-", "satis": ""},
            "LISTE_DEGIL": "x",
        },
    }
    quotes = parse_payload(payload)
    assert set(quotes) == {"CEYREK_YENI", "AYAR22"}
    assert quotes["CEYREK_YENI"].satis == 10150.5
    assert quotes["CEYREK_YENI"].alis == 9950
    assert quotes["AYAR22"].alis == 5640.5


def test_parse_payload_list_format():
    payload = {"data": [{"code": "ata_yeni", "alis": "40500", "satis": "41300"}]}
    assert parse_payload(payload)["ATA_YENI"].satis == 41300


@pytest.mark.parametrize("payload", [None, [], {}, {"data": None}, {"data": {}}, {"data": {"A": {"x": 1}}}])
def test_parse_payload_rejects_bad_data(payload):
    with pytest.raises(FetchError):
        parse_payload(payload)


def _settings(*urls: str) -> Settings:
    return Settings(endpoints=tuple(EndpointConfig(url=u) for u in urls))


def _run(coro):
    return asyncio.run(coro)


def test_http_fetcher_falls_back_to_next_endpoint():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if "bir" in str(request.url):
            return httpx.Response(404, text="Not Found")
        assert request.headers["X-Test"] == "1"
        assert b"dil_kodu=tr" in request.content
        return httpx.Response(200, json={"data": {"KULCEALTIN": {"alis": "6150", "satis": "6235"}}})

    settings = Settings(
        endpoints=(
            EndpointConfig(url="https://bir.example/x"),
            EndpointConfig(url="https://iki.example/x", form={"dil_kodu": "tr"}, headers={"X-Test": "1"}),
        )
    )

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await HttpFetcher(client).fetch(settings)

    quotes = _run(go())
    assert quotes["KULCEALTIN"].satis == 6235
    assert len(calls) == 2


def test_http_fetcher_raises_when_all_fail():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>bakım</html>")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            await HttpFetcher(client).fetch(_settings("https://a.example", "https://b.example"))

    with pytest.raises(FetchError) as info:
        _run(go())
    assert "a.example" in str(info.value) and "b.example" in str(info.value)


def test_http_fetcher_without_endpoints():
    async def go():
        async with httpx.AsyncClient() as client:
            await HttpFetcher(client).fetch(Settings())

    with pytest.raises(FetchError):
        _run(go())


def test_mock_fetcher_moves_slightly():
    fetcher = MockFetcher(seed=42)
    first = _run(fetcher.fetch(Settings()))
    later = first
    for _ in range(20):
        later = _run(fetcher.fetch(Settings()))
    assert "CEYREK_YENI" in first
    changed = [c for c in first if first[c].satis != later[c].satis]
    assert changed, "mock fiyatlar hiç değişmedi"
    for code in first:
        ratio = later[code].satis / first[code].satis
        assert 0.97 < ratio < 1.03
