import os

import pytest
from ape import accounts
from ape.exceptions import SignatureError
from eip712.messages import EIP712Domain, EIP712Message
from eth_pydantic_types import abi

pytestmark = pytest.mark.skipif(
    not os.environ.get("APE_TREZOR_EMULATOR_URL"),
    reason="Set `APE_TREZOR_EMULATOR_URL` to run against the Trezor emulator.",
)


class Mail(EIP712Message):
    eip712_domain = EIP712Domain(
        chainId=1,
        name="Ether Mail",
        verifyingContract="0xCcCCccccCCCCcCCCCCCcCcCccCcCCCcCcccccccC",
        version="1",
    )

    contents: abi.string


@pytest.mark.parametrize(
    "tx_type",
    [pytest.param(0, id="static-fee"), pytest.param(2, id="dynamic-fee")],
)
def test_sign_transaction(trezor_account, tx_type):
    receipt = trezor_account.transfer(accounts.test_accounts[1], 1, data=b"\x12\x34", type=tx_type)
    assert receipt.sender == trezor_account.address


def test_sign_transaction_rejected(funded_account, reject_on_device):
    with pytest.raises(SignatureError, match="rejected on the Trezor device"):
        funded_account.transfer(accounts.test_accounts[1], 1)


@pytest.fixture
def added_alias():
    alias = "emulator-added"
    yield alias
    accounts.containers["trezor"].delete_account(alias)


def test_add(runner, cli, added_alias):
    result = runner.invoke(cli, ("add", added_alias), input="0\n")
    assert result.exit_code == 0, result.output
    assert accounts.load(added_alias).address == accounts.load("emulator-0").address


def test_sign_message(runner, cli, trezor_account):
    result = runner.invoke(
        cli, ("sign-message", trezor_account.alias, "Hello from the Trezor emulator")
    )
    assert result.exit_code == 0, result.output


def test_sign_message_eip712(trezor_account):
    message = Mail(contents="Hello from the Trezor emulator")  # type: ignore[call-arg]
    signature = trezor_account.sign_message(message)
    assert trezor_account.check_signature(message, signature)


def test_sign_message_rejected(funded_account, reject_on_device):
    with pytest.raises(SignatureError, match="rejected on the Trezor device"):
        funded_account.sign_message("Hello from the Trezor emulator")
