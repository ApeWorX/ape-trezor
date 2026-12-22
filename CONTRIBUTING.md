# Development

To get started with working on the codebase, use the following steps prepare your local environment:

```bash
# clone the github repo and navigate into the folder
git clone https://github.com/ApeWorX/ape-trezor.git
cd ape-trezor

# install the package and developer dependency groups with uv
# (https://docs.astral.sh/uv/)
uv sync --group dev
```

## Prek Hooks

We use [`prek`](https://github.com/j178/prek) to run repository hooks and keep contributor workflows
consistent. Use of `prek` is not a requirement, but is highly recommended.

Install hooks locally from the repo root:

```bash
uv run prek install
```

Committing will now automatically run the local hooks and ensure that your commit passes all lint
checks.

## Testing Against the Trezor Emulator

The tests in `tests/emulator` sign with a real Trezor firmware emulator from [trezor-user-env](https://github.com/trezor/trezor-user-env), so no physical device is needed.

Start the emulator container:

```bash
docker run -d --name trezor-emulator -e TREZOR_UDP_IP=0.0.0.0 \
  -p 9001:9001 -p 21324:21324/udp -p 21325:21325/udp \
  ghcr.io/trezor/trezor-user-env:latest
```

Boot a Trezor Model T and load the `all all ...` test seed through the controller on port 9001:

```bash
python - <<'EOF'
import json
from websockets.sync.client import connect

commands = (
    {"type": "emulator-start", "model": "T2T1", "version": "2-main", "wipe": True},
    {"type": "emulator-setup", "mnemonic": " ".join(["all"] * 12), "pin": "",
     "passphrase_protection": False, "label": "ape", "needs_backup": False},
)
with connect("ws://127.0.0.1:9001", open_timeout=30) as websocket:
    websocket.recv()
    for command_id, command in enumerate(commands):
        websocket.send(json.dumps({**command, "id": command_id}))
        while json.loads(websocket.recv(timeout=180)).get("id") != command_id:
            pass
EOF
```

Run the tests, which auto-confirm every on-device prompt through the emulator's debug link:

```bash
TREZOR_PATH=udp:127.0.0.1:21324 pytest tests/emulator
```

With `TREZOR_PATH` unset, the emulator tests are skipped.

## Pull Requests

Pull requests are welcomed! Please adhere to the following:

- Ensure your pull request passes our linting checks
- Include test cases for any new functionality
- Include any relevant documentation updates

It's a good idea to make pull requests early on. A pull request represents the start of a
discussion, and doesn't necessarily need to be the final, finished submission.

If you are opening a work-in-progress pull request to verify that it passes CI tests, please
consider
[marking it as a draft](https://help.github.com/en/github/collaborating-with-issues-and-pull-requests/about-pull-requests#draft-pull-requests).

Join the ApeWorX [Discord](https://discord.gg/apeworx) if you have any questions.
