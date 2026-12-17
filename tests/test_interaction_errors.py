import logging
from types import SimpleNamespace

import pytest

from main import respond_to_app_error


class FakeResponse:
    def __init__(self, done):
        self.done = done
        self.sent = []

    def is_done(self):
        return self.done

    async def send_message(self, message, **kwargs):
        self.sent.append((message, kwargs))


class FakeFollowup:
    def __init__(self):
        self.sent = []

    async def send(self, message, **kwargs):
        self.sent.append((message, kwargs))


@pytest.mark.asyncio
@pytest.mark.parametrize('already_responded', [False, True])
async def test_global_error_handler_always_sends_ephemeral_message(already_responded, caplog):
    response = FakeResponse(already_responded)
    followup = FakeFollowup()
    interaction = SimpleNamespace(response=response, followup=followup)
    try:
        raise RuntimeError('simulated command failure')
    except RuntimeError as error:
        with caplog.at_level(logging.ERROR, logger='holyboosts'):
            await respond_to_app_error(interaction, error)

    sent = followup.sent if already_responded else response.sent
    assert len(sent) == 1
    assert sent[0][1]['ephemeral'] is True
    assert 'team has been notified' in sent[0][0]
    assert 'Application command failed' in caplog.text
    assert 'Traceback' in caplog.text
