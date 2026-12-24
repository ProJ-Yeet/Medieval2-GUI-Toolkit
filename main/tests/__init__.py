"""Suites run as ``python -m tests.test_x``, so this runs before every one.

Windows can reserve blocks of ports and still hand them out in sequence to a
bind of port 0 or an outgoing connection, which then fails with WinError 10013
once for every port in the block: 60 in a row for 50000-50059, and nearly 2,000
for the unlisted block seen at 62332-64307. Both are retried until past it.
A fixed port fails as it always did: test_startup checks that on purpose.
"""
import socket

_WSAEACCES = 10013
_TRIES = 5000


def _retry(fn, *args, **kwargs):
    for left in range(_TRIES - 1, -1, -1):
        try:
            return fn(*args, **kwargs)
        except OSError as e:
            if getattr(e, "winerror", None) != _WSAEACCES or not left:
                raise


_bind = socket.socket.bind
_connect = socket.create_connection


def _bind_any(self, address):
    if not (isinstance(address, tuple) and address[1] == 0):
        return _bind(self, address)
    return _retry(_bind, self, address)


def _create_connection(*args, **kwargs):
    return _retry(_connect, *args, **kwargs)


socket.socket.bind = _bind_any
socket.create_connection = _create_connection
