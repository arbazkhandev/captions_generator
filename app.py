import os
import socket
import sys
import threading
import time
import uvicorn
import webview

from backend.server import app, set_webview_window


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])



def _wait_for_server(port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return
        except OSError:
            time.sleep(0.1)


def main() -> None:
    port = _find_free_port()

    def run_server():
        uvicorn.run(
            app,
            host="127.0.0.1",
            port=port,
            log_level="warning",
        )

    server_thread = threading.Thread(target=run_server, daemon=True)
    server_thread.start()
    _wait_for_server(port)

    url = f"http://127.0.0.1:{port}/"
    window = webview.create_window(
        title="Hinglish Caption Studio — Roman Urdu Video Captions",
        url=url,
        width=1360,
        height=860,
        min_size=(1060, 700),
        background_color="#0b0e14",
    )
    set_webview_window(window)
    webview.start(debug=False)


if __name__ == "__main__":
    main()
