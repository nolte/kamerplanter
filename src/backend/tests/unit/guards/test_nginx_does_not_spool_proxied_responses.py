"""A proxied response is streamed to the client, never spooled to nginx's temp directory.

**The defect this is written against, measured 2026-12-27 on release 0.6.1.**
nginx buffers a proxied response: what the client has not taken yet and the
memory buffers cannot hold goes to a temp file, up to
``proxy_max_temp_file_size`` (1 GiB by default). In the frontend image that
directory is ``/tmp/proxy_temp``, and ``/tmp`` is a 16 MiB tmpfs in the chart
(read-only root file system). Downloading a 485 MiB tenant export archive
through the frontend ended after 18 to 23 MiB: nginx logged ``pwritev()
"/tmp/proxy_temp/…" has written only 4663 of 8192`` and closed the connection
after it had already answered 200, so the client held a truncated file and no
error status. The same happens to any response larger than the tmpfs when the
client is slower than the backend, a 25 MiB attachment included.

Reproduced outside the cluster in the pinned nginx image with a 16 MiB tmpfs
and a client limited to 5 MiB/s against a 100 MiB chunked upstream response:
5 MiB arrived without the directive, all 100 MiB with it.

**What is asserted.** Both configurations that reach users, the image's
``src/frontend/nginx.conf`` and the ``default.conf`` the chart mounts over it,
set ``proxy_max_temp_file_size 0`` exactly once, at server level, so every
proxied location inherits it and none re-enables the spool.

No TC-ID: deployment configuration, no user-facing case of its own.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from tests.unit.guards.test_proxy_body_limit import _IMAGE_CONF, _chart_default_conf, _server_level_directives

_DIRECTIVE = "proxy_max_temp_file_size"


def _image_conf() -> str:
    return _IMAGE_CONF.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "conf"),
    [("src/frontend/nginx.conf", _image_conf), ("configMaps.frontend-nginx default.conf", _chart_default_conf)],
)
def test_proxied_responses_are_not_spooled_to_disk(name: str, conf: Callable[[], str]) -> None:
    directives = _server_level_directives(conf(), _DIRECTIVE)
    assert directives == [(1, "0")], (
        f"{name}: expected exactly one `{_DIRECTIVE} 0;` inside server {{}} and none in a location, "
        f"found {directives}. Without it a large download is cut off once nginx's tmpfs is full."
    )
