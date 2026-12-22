import os

import pytest
from ape import networks
from eip712.messages import EIP712Domain, EIP712Message
from eth_pydantic_types import abi

pytestmark = pytest.mark.skipif(
    not os.environ.get("TREZOR_PATH"),
    reason="Set `TREZOR_PATH` (e.g. `udp:127.0.0.1:21324`) to run against the Trezor emulator.",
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
    (pytest.param(0, id="static-fee"), pytest.param(2, id="dynamic-fee")),
)
def test_sign_transaction(trezor_account, tx_type):
    txn = networks.ethereum.create_transaction(
        chain_id=1,
        nonce=0,
        gas_limit=21_000,
        gas_price=1_000_000_000,
        max_fee=2_000_000_000,
        max_priority_fee=1_000_000_000,
        receiver="0xE3747e6341E0d3430e6Ea9e2346cdDCc2F8a4b5b",
        value=1,
        data=b"\x12\x34",
        type=tx_type,
    )
    signed_txn = trezor_account.sign_transaction(txn)
    assert trezor_account.check_signature(signed_txn)


def test_sign_message(trezor_account):
    signature = trezor_account.sign_message("Hello from the Trezor emulator")
    assert trezor_account.check_signature("Hello from the Trezor emulator", signature)


def test_sign_message_eip712(trezor_account):
    message = Mail(contents="Hello from the Trezor emulator")  # type: ignore[call-arg]
    signature = trezor_account.sign_message(message)
    assert trezor_account.check_signature(message, signature)
