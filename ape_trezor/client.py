import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

import click
from ape.exceptions import SignatureError
from ape.logging import logger
from trezorlib.client import Session, get_default_client
from trezorlib.device import apply_settings
from trezorlib.ethereum import (
    get_address,
    sign_message,
    sign_tx,
    sign_tx_eip1559,
    sign_typed_data,
    sign_typed_data_hash,
)
from trezorlib.exceptions import Cancelled, DeviceLockedError, PinException, TrezorFailure
from trezorlib.messages import SafetyCheckLevel
from trezorlib.transport import TransportException, get_transport

from ape_trezor.exceptions import (
    InvalidHDPathError,
    InvalidPinError,
    TrezorAccountError,
    TrezorClientConnectionError,
    TrezorClientError,
    TrezorDeviceLockedError,
    TrezorDeviceNotFoundError,
)
from ape_trezor.utils import DEFAULT_ETHEREUM_HD_PATH

if TYPE_CHECKING:
    from eth_typing.evm import ChecksumAddress
    from trezorlib.messages import EthereumMessageSignature

    from ape_trezor.hdpath import HDBasePath, HDPath

EMULATOR_URL_ENV_VAR = "APE_TREZOR_EMULATOR_URL"


def get_emulator_path(url: str) -> str:
    emulator_address = urlsplit(url if "://" in url else f"udp://{url}")
    if not emulator_address.hostname or not emulator_address.port:
        raise TrezorClientError(
            f"`{EMULATOR_URL_ENV_VAR}` must look like `udp://127.0.0.1:21324`, got '{url}'."
        )

    return f"udp:{emulator_address.hostname}:{emulator_address.port}"


def prompt_pairing_code() -> str:
    return click.prompt("Enter pairing code from device")


def open_session() -> Session:
    emulator_url = os.environ.get(EMULATOR_URL_ENV_VAR)
    device_path = get_emulator_path(emulator_url) if emulator_url else os.environ.get("TREZOR_PATH")
    try:
        transport = get_transport(device_path, prefix_search=True)
    except TransportException as err:
        if emulator_url:
            raise TrezorDeviceNotFoundError(
                f"Could not reach the Trezor emulator at '{emulator_url}'."
            ) from err

        raise TrezorDeviceNotFoundError() from err

    try:
        client = get_default_client(
            app_name="Ape Framework",
            path_or_transport=transport,
            code_entry_callback=prompt_pairing_code,
        )
        return client.get_session()

    except DeviceLockedError as err:
        raise TrezorDeviceLockedError() from err

    except TransportException as err:
        raise TrezorClientConnectionError() from err

    # Handles an unhandled usb exception in Trezor transport
    except Exception as exc:
        raise TrezorClientError(f"Error: {exc}")


def create_client(hd_path: "HDBasePath") -> "TrezorClient":
    return TrezorClient(hd_path)


class TrezorClient:
    """
    This class is a client for the Trezor device.
    """

    def __init__(self, hd_root_path: "HDBasePath", session: Session | None = None):
        self.session = session or open_session()

        self._hd_root_path = hd_root_path

    def get_account_path(self, account_id: int) -> str:
        account_path = self._hd_root_path.get_account_path(account_id)
        try:
            message_type = get_address(self.session, account_path.address_n)
            return str(message_type)

        except PinException as err:
            raise InvalidPinError() from err

        except TrezorFailure as err:
            if "forbidden key path" in str(err).lower():
                raise InvalidHDPathError(str(account_path))

            code = 0 if not err.code else err.code.value
            raise TrezorClientError(str(err), status=code) from err


def extract_signature_vrs_bytes(signature_bytes: bytes) -> tuple[int, bytes, bytes]:
    """
    Breaks `signature_bytes` into 3 chunks vrs, where `v` is 1 byte, `r` is 32
    bytes, and `s` is 32 bytes.
    """
    if signature_bytes is None:
        raise TrezorClientError("No data in signature bytes.")

    return signature_bytes[-1], signature_bytes[:32], signature_bytes[32:64]


class TrezorAccountClient:
    """
    This class represents an account on the Trezor device when you know the full
    account HD path.
    """

    def __init__(
        self,
        address: "ChecksumAddress",
        account_hd_path: "HDPath",
        session: Session | None = None,
    ):
        self.session = session or open_session()

        self._address = address
        self._account_hd_path = account_hd_path

    def __str__(self):
        return self._address

    @property
    def address(self) -> str:
        return self._address

    def sign_personal_message(self, message: bytes) -> tuple[int, bytes, bytes]:
        """
        Sign an Ethereum message only following the EIP 191 specification and
        using your Trezor device. You will need to follow the prompts on the device
        to validate the message data.
        """
        with self._await_device_confirmation():
            ethereum_message_signature: EthereumMessageSignature = sign_message(
                self.session,
                self._account_hd_path.address_n,
                message,  # type: ignore[arg-type]
            )

        return extract_signature_vrs_bytes(signature_bytes=ethereum_message_signature.signature)

    def sign_typed_data(self, data: dict) -> tuple[int, bytes, bytes]:
        """
        Sends a dict of data to the device and is much more obvious and secure
        than signing a hash alone.

        Args:
            data(dict): The data to sign, following EIP-712.

        Returns:
            tuple[int, bytes, bytes]: A signature tuple.
        """
        with self._await_device_confirmation():
            signed_data: EthereumMessageSignature = sign_typed_data(
                self.session,
                self._account_hd_path.address_n,
                data,  # type: ignore[arg-type]
            )

        return extract_signature_vrs_bytes(signature_bytes=signed_data.signature)

    def sign_typed_data_hash(
        self, domain_hash: bytes, message_hash: bytes
    ) -> tuple[int, bytes, bytes]:
        """
        Sign an Ethereum message following the EIP 712 specification.
        This approach still uses the hash on the device and may not look
        as nice as calling :meth:`~ape_trezor.client.TrezorAccountClient.sign_typed_data`.

        Args:
            domain_hash (bytes): The hashed domain of the data.
            message_hash (bytes): The hashed message portion of the data.

        Returns:
            tuple[int, bytes, bytes]: A signature tuple.
        """
        with self._await_device_confirmation():
            signed_data: EthereumMessageSignature = sign_typed_data_hash(
                self.session,
                self._account_hd_path.address_n,
                domain_hash,  # type: ignore[arg-type]
                message_hash=message_hash,  # type: ignore[arg-type]
            )

        return extract_signature_vrs_bytes(signature_bytes=signed_data.signature)

    def sign_static_fee_transaction(self, **kwargs) -> tuple[int, bytes, bytes]:
        return self._sign_transaction(sign_tx, **kwargs)

    def sign_dynamic_fee_transaction(self, **kwargs) -> tuple[int, bytes, bytes]:
        return self._sign_transaction(sign_tx_eip1559, **kwargs)

    def _sign_transaction(self, lib_call: Callable, **kwargs) -> tuple[int, bytes, bytes]:
        with self._await_device_confirmation():
            did_change = self._allow_default_ethereum_account_signing()
            try:
                return lib_call(self.session, self._account_hd_path.address_n, **kwargs)

            finally:
                if did_change:
                    apply_settings(
                        self.session,
                        safety_checks=SafetyCheckLevel.Strict,  # type: ignore[arg-type]
                    )

    @contextmanager
    def _await_device_confirmation(self) -> Iterator[None]:
        click.echo("Please confirm on your Trezor device.", err=True)
        try:
            yield

        except Cancelled as err:
            raise SignatureError("Signing was rejected on the Trezor device.") from err

        except TrezorFailure as err:
            if "forbidden key path" in str(err).lower():
                key_path = self._account_hd_path.path
                raise TrezorAccountError(f"HD account path '{key_path}' is not permitted.") from err

            raise TrezorAccountError(str(err)) from err

    def _allow_default_ethereum_account_signing(self) -> bool:
        key_path = self._account_hd_path.path
        prefix = DEFAULT_ETHEREUM_HD_PATH[:-2]
        is_default_ethereum_path = key_path.startswith(prefix)
        if not is_default_ethereum_path:
            return False

        logger.warning(
            "Using account with default Ethereum HD Path - "
            "switching safety level check to 'PromptTemporarily'. "
            "Please ensure you are only using addresses on the Ethereum ecosystem."
        )
        apply_settings(
            self.session,
            safety_checks=SafetyCheckLevel.PromptTemporarily,  # type: ignore[arg-type]
        )
        return True


__all__ = [
    "create_client",
    "TrezorClient",
    "TrezorAccountClient",
]
