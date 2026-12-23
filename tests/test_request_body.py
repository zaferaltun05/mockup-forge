import socket

import pytest


def test_cancel_waits_for_the_whole_request(client):
    """Browsers send the body after the headers. An answer before it ends in a reset connection on Windows."""
    job = client.json("POST", "/api/batch", {"template_ids": ["mug"], "colors": ["original"], "preset_id": "web_preview"})[1]
    host, port = client.server.server_address
    head = (
        f"POST /api/batch/{job['id']}/cancel HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
        "Content-Type: application/json\r\nContent-Length: 2\r\n\r\n"
    )
    with socket.create_connection((host, port), timeout=1) as sock:
        sock.sendall(head.encode())
        with pytest.raises(TimeoutError):
            sock.recv(4096)
        sock.settimeout(30)
        sock.sendall(b"{}")
        assert b" 200 " in sock.recv(4096)
