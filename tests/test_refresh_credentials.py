import pytest
import asyncio

from tests import create_message, get_messages
from galaxy.api.errors import (
    BackendNotAvailable, BackendTimeout, BackendError, InvalidCredentials, NetworkError, AccessDenied, UnknownError
)
from galaxy.api.jsonrpc import Aborted, JsonRpcError, build_error


@pytest.mark.asyncio
async def test_refresh_credentials_success(plugin, read, write):

    run_task = asyncio.create_task(plugin.run())

    refreshed_credentials = {
        "access_token": "new_access_token"
    }

    response = {
        "jsonrpc": "2.0",
        "id": "1",
        "result": refreshed_credentials
    }
    # 2 loop iterations delay is to force sending response after request has been sent
    read.side_effect = [create_message(response), b""]

    result = await plugin.refresh_credentials({}, False)
    assert get_messages(write) == [
        {
            "jsonrpc": "2.0",
            "method": "refresh_credentials",
            "params": {
            },
            "id": "1"
        }
    ]

    assert result == refreshed_credentials
    assert plugin._connection._requests_futures == {}
    await run_task

@pytest.mark.asyncio
@pytest.mark.parametrize("exception", [
    BackendNotAvailable, BackendTimeout, BackendError, InvalidCredentials, NetworkError, AccessDenied, UnknownError
])
async def test_refresh_credentials_failure(exception, plugin, read, write):

    run_task = asyncio.create_task(plugin.run())
    error = exception()
    response = {
        "jsonrpc": "2.0",
        "id": "1",
        "error": error.json()
    }

    # 2 loop iterations delay is to force sending response after request has been sent
    read.side_effect = [create_message(response), b""]

    with pytest.raises(exception) as e:
        await plugin.refresh_credentials({}, False)

    assert error == e.value
    assert get_messages(write) == [
        {
            "jsonrpc": "2.0",
            "method": "refresh_credentials",
            "params": {
            },
            "id": "1"
        }
    ]
    assert plugin._connection._requests_futures == {}

    await run_task


@pytest.mark.asyncio
async def test_refresh_credentials_aborted_on_close(plugin, write):
    refresh_task = asyncio.create_task(plugin.refresh_credentials({}, False))

    await asyncio.sleep(0)
    plugin.close()

    with pytest.raises(Aborted):
        await refresh_task

    assert get_messages(write) == [
        {
            "jsonrpc": "2.0",
            "method": "refresh_credentials",
            "params": {
            },
            "id": "1"
        }
    ]
    assert plugin._connection._requests_futures == {}
    await plugin.wait_closed()


@pytest.mark.asyncio
async def test_refresh_credentials_duplicate_response(plugin, read, write):
    run_task = asyncio.create_task(plugin.run())

    response = {
        "jsonrpc": "2.0",
        "id": "1",
        "result": {"access_token": "new_access_token"}
    }
    read.side_effect = [create_message(response), create_message(response), b""]

    result = await plugin.refresh_credentials({}, False)

    assert result == {"access_token": "new_access_token"}
    await run_task


@pytest.mark.asyncio
async def test_refresh_credentials_response_after_cancel(plugin, read, write):
    refresh_task = asyncio.create_task(plugin.refresh_credentials({}, False))
    await asyncio.sleep(0)
    refresh_task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await refresh_task

    response = {
        "jsonrpc": "2.0",
        "id": "1",
        "result": {"access_token": "new_access_token"}
    }
    read.side_effect = [create_message(response), b""]

    await plugin.run()
    await plugin.wait_closed()
    assert plugin._connection._requests_futures == {}


@pytest.mark.parametrize("internal_type, code", [
    ("ApplicationError", 7),  # __init__ requires code
    ("JsonRpcError", 7),  # __init__ requires code
    ("AccessDenied", 7),  # code mismatch
    ("NotExistingError", 7),
])
def test_build_error_falls_back_to_generic_error(internal_type, code):
    error = build_error({"code": code, "message": "msg", "data": {"internal_type": internal_type}})

    assert type(error) is JsonRpcError
    assert error.code == code
    assert error.message == "msg"
