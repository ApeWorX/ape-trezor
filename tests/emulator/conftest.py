import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import pytest
from ape import accounts, networks
from trezorlib.debuglink import DebugLink, LayoutContent
from trezorlib.transport import get_transport

from ape_trezor.client import EMULATOR_URL_ENV_VAR, get_emulator_path

HOME_SCREEN = "Homescreen"
ADDRESS_SCREEN_TITLE = "Signing address"
SCREEN_POLL_SECONDS = 0.3


@pytest.fixture(scope="session")
def debug_link():
    emulator_path = get_emulator_path(os.environ[EMULATOR_URL_ENV_VAR])
    debug_link = DebugLink(get_transport(emulator_path).find_debug())
    yield debug_link
    debug_link.close()


@contextmanager
def answer_device_prompts(
    debug_link: DebugLink, should_approve: Callable[[LayoutContent], bool]
) -> Iterator[None]:
    stop_event = threading.Event()

    def answer_prompts():
        while not stop_event.is_set():
            layout = debug_link.read_layout(wait=False)
            if layout.main_component() == HOME_SCREEN:
                time.sleep(SCREEN_POLL_SECONDS)
            elif should_approve(layout):
                debug_link.press_yes()
            else:
                debug_link.press_no()

    answerer = threading.Thread(target=answer_prompts, daemon=True)
    answerer.start()
    yield
    stop_event.set()
    answerer.join()


@pytest.fixture
def approve_on_device(debug_link):
    with answer_device_prompts(debug_link, lambda _layout: True):
        yield


@pytest.fixture
def reject_on_device(debug_link):
    # The address screen has no cancel, its no button opens an "Address mismatch?" help dialog.
    with answer_device_prompts(debug_link, lambda layout: layout.title() == ADDRESS_SCREEN_TITLE):
        yield


@pytest.fixture
def connection():
    with networks.ethereum.local.use_provider("test") as provider:
        yield provider


@pytest.fixture
def funded_account(connection):
    account = accounts.load("emulator-0")
    accounts.test_accounts[0].transfer(account, "1 ether")
    return account


@pytest.fixture
def trezor_account(funded_account, approve_on_device):
    return funded_account
