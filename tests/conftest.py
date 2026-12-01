import socket

import pytest

from rebuttalflow.controller.project import Project


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    resolve = socket.getaddrinfo

    def local_dns(host, *args, **kwargs):
        if host not in {"127.0.0.1", "::1", "localhost", None}:
            pytest.fail("External DNS forbidden in tests")
        return resolve(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", local_dns)
    original = socket.socket.connect

    def connect(sock, address):
        if not isinstance(address, tuple) or address[0] not in {"127.0.0.1", "::1"}:
            pytest.fail("External network forbidden in tests")
        return original(sock, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture
def project(tmp_path):
    p = Project(tmp_path, lock_timeout=0.1)
    p.init()
    return p
