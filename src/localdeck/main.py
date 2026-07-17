import subprocess
import sys
import time
from dataclasses import dataclass
from socket import socket
from threading import Thread
from urllib.request import urlopen

import uvicorn

LOOPBACK_HOST = "127.0.0.1"
PREFERRED_PORT = 8765
APP_FACTORY = "localdeck.app:create_app"


class IsolatedRuntimeRequired(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ServerConfig:
    host: str
    port: int

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"


def require_venv() -> None:
    if sys.prefix == sys.base_prefix:
        raise IsolatedRuntimeRequired("Inicie o LocalDeck pela .venv ou por ./start.command")


def _claimable_port(port: int) -> int:
    with socket() as listener:
        listener.bind((LOOPBACK_HOST, port))
        return int(listener.getsockname()[1])


def available_port() -> int:
    try:
        return _claimable_port(PREFERRED_PORT)
    except OSError:
        return _claimable_port(0)


def server_config() -> ServerConfig:
    return ServerConfig(LOOPBACK_HOST, available_port())


def _ready(url: str, probe=urlopen) -> bool:
    try:
        response = probe(url, timeout=0.2)
    except OSError:
        return False
    response.close()
    return True


def wait_for_server(url: str, probe=urlopen, pause=time.sleep, attempts: int = 200) -> bool:
    for _attempt in range(attempts):
        if _ready(url, probe):
            return True
        pause(0.05)
    return False


def open_chrome(url: str) -> None:
    command = ["open", "-a", "Google Chrome", url]
    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_page(url: str, probe=urlopen, opener=open_chrome, pause=time.sleep) -> None:
    if wait_for_server(url, probe, pause):
        opener(url)


def start_browser(url: str) -> None:
    thread = Thread(target=open_page, args=(url,), daemon=True)
    thread.start()


def main() -> None:
    require_venv()
    config = server_config()
    start_browser(config.url)
    uvicorn.run(APP_FACTORY, factory=True, host=config.host, port=config.port)


if __name__ == "__main__":
    main()
