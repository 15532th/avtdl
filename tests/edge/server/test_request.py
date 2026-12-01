import pytest

from avtdl.core.request import ClientPool, Transport
from harness import ExpectedRequest, ResponsePayload, Route, ServerConfig, TestServer
from test_harness import server_cfg, server_instance

http_test_cases = [
    # Simple GET
    {
        "method": "GET",
        "path": "/simple-get",
        "payloads": [
            {}  # all defaults
        ]
    },

    # GET with query parameters
    {
        "method": "GET",
        "path": "/get-with-params",
        "payloads": [
            {
                "expected_request": {
                    "params": {"a": "1", "b": "two"}
                }
            }
        ]
    },

    # GET with a custom request header
    {
        "method": "GET",
        "path": "/get-with-header",
        "payloads": [
            {
                "expected_request": {
                    "headers": {"X-Test": "true"}
                }
            }
        ]
    },

    # POST with JSON body
    {
        "method": "POST",
        "path": "/post-json",
        "payloads": [
            {
                "expected_request": {
                    "headers": {"Content-Type": "application/json"},
                    "data": '{"msg":"hello","id":123}'
                }
            }
        ]
    },

    # POST with form‑encoded data
    {
        "method": "POST",
        "path": "/post-form",
        "payloads": [
            {
                "expected_request": {
                    "headers": {"Content-Type": "application/x-www-form-urlencoded"},
                    "data": "name=alice&age=30"
                }
            }
        ]
    },

    # POST with cookies
    {
        "method": "POST",
        "path": "/post-with-cookies",
        "payloads": [
            {
                "expected_request": {
                    "headers": {"Content-Type": "application/json"},
                    "data": '{"action": "login"}',
                    "cookies": {"sessionid": "abc123", "pref": "dark"}
                }
            }
        ]
    },

    # server responding with a long response header
    {
        "method": "GET",
        "path": "/response-with-long-header",
        "payloads": [
            {
                "headers": {"X-Test": "a" * 9000},
                "expected_request": {
                }
            }
        ]
    },
]


@pytest.mark.parametrize("server_cfg", [http_test_cases], indirect=True)
@pytest.mark.parametrize("transport", [Transport.AIOHTTP, Transport.CURL_CFFI])
@pytest.mark.asyncio
async def test_http_client(server_instance: TestServer, server_cfg: ServerConfig, transport: Transport):
    client_pool = ClientPool()
    try:
        for route in server_cfg:
            for payload in route.payloads:
                expected = payload.expected_request
                client = client_pool.get_client(name=f'test_http_client {route.path}', transport=transport)
                if expected.cookies:
                    client.cookie_jar.update_cookies(expected.cookies)
                response = await client.request_once(server_instance.url + route.path,
                                                     expected.params,
                                                     expected.data,
                                                     headers=expected.headers,
                                                     method=route.method)
                if not response.status == payload.status:
                    assert False, f'endpoint {route.method} {route.path} failed with {response.text}'
    finally:
        await client_pool.close()


@pytest.mark.parametrize("transport", [Transport.AIOHTTP, Transport.CURL_CFFI])
@pytest.mark.asyncio
async def test_setting_cookies(transport: Transport):
    route = Route(
        method='GET',
        path='/cookies',
        payloads=[
            ResponsePayload(
                expected_request=ExpectedRequest(
                    headers={"Content-Type": "application/json"},
                    cookies= {"set_by_jar": "ok", "set_by_header": "ok"}
                )
            )
        ]
    )

    server_instance = TestServer()
    server_instance.register_route(route)
    await server_instance.start()
    client_pool = ClientPool()
    try:
        client = client_pool.get_client(name=f'test_http_client {route.path}', transport=transport)
        client.cookie_jar.update_cookies({"set_by_jar": "ok"})
        response = await client.request_once(server_instance.url + route.path,
                                             headers={"Content-Type": "application/json", "Cookie": "set_by_header=ok"},
                                             method=route.method)
        if not response.status == 200:
            assert False, f'endpoint {route.method} {route.path} failed with {response.text}'
    finally:
        await server_instance.stop()
        await client_pool.close()


TEXT_FILE = b'\x00\x01\x02\xFF'

file_test_cases = [
    {
        "method": "GET",
        "path": "/file.txt",
        "payloads": [
            {
                "headers": {"Content-Type": "application/octet-stream"},
                "body": TEXT_FILE,
                "expected_request": {}
            }
        ]
    },

]


@pytest.mark.parametrize("server_cfg", [file_test_cases], indirect=True)
@pytest.mark.parametrize("transport", [Transport.AIOHTTP, Transport.CURL_CFFI])
@pytest.mark.asyncio
async def test_download(server_instance: TestServer, server_cfg: ServerConfig, transport: Transport, tmp_path):
    client_pool = ClientPool()
    try:
        for route in server_cfg:
            for payload in route.payloads:
                expected = payload.expected_request
                client = client_pool.get_client(name='test_http_client', transport=transport)
                if expected.cookies:
                    client.cookie_jar.update_cookies(expected.cookies)
                download_path = tmp_path / route.path.lstrip('/')
                file_info = await client.download_file(download_path,
                                                       server_instance.url + route.path,
                                                       expected.params,
                                                       expected.data,
                                                       headers=expected.headers,
                                                       method=route.method)
                assert file_info is not None
                assert download_path.exists()
                assert download_path.read_bytes() == payload.body
    finally:
        await client_pool.close()
