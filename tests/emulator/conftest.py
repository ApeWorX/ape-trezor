import os
import threading
import time

import pytest
from ape import accounts
from trezorlib.debuglink import DebugLink
from trezorlib.transport import get_transport

from ape_trezor.client import TrezorClient
from ape_trezor.hdpath import HDBasePath
from ape_trezor.utils import DEFAULT_ETHEREUM_HD_PATH

EMULATOR_ALIAS = "__emulator_test_alias__"
HOME_SCREEN = "Homescreen"
SCREEN_POLL_SECONDS = 0.3


@pytest.fixture(scope="session")
def debug_link():
    debug_link = DebugLink(get_transport(os.environ["TREZOR_PATH"]).find_debug())
    yield debug_link
    debug_link.close()


@pytest.fixture
def approve_on_device(debug_link):
    stop_event = threading.Event()

    def approve_prompts():
        while not stop_event.is_set():
            if debug_link.read_layout(wait=False).main_component() == HOME_SCREEN:
                time.sleep(SCREEN_POLL_SECONDS)
            else:
                debug_link.press_yes()

    approver = threading.Thread(target=approve_prompts, daemon=True)
    approver.start()
    yield
    stop_event.set()
    approver.join()


@pytest.fixture
def trezor_account(approve_on_device):
    container = accounts.containers["trezor"]
    hd_base_path = HDBasePath(DEFAULT_ETHEREUM_HD_PATH)
    address = TrezorClient(hd_base_path).get_account_path(0)
    container.save_account(EMULATOR_ALIAS, address, f"{hd_base_path.get_account_path(0)}")
    yield accounts.load(EMULATOR_ALIAS)
    container.delete_account(EMULATOR_ALIAS)
