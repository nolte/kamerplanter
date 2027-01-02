"""F-42 — both nginx configurations answer a shared profile address from the backend, and then with the app.

Without the block in one of them the pages still work there, only every link preview stays empty and every profile that
does not exist answers 200. Nobody would notice.
"""

from __future__ import annotations

import pathlib
import re

import pytest
import yaml

from tests.support.repo_scripts import load_repo_script

ROOT = pathlib.Path(__file__).resolve().parents[5]
#: nginx writes its comments like a shell does.
_without_comments = load_repo_script("source_text").executable_source


def _configuration(where: str) -> str:
    if where == "image":
        text = (ROOT / "src/frontend/nginx.conf").read_text()
    else:
        values = yaml.safe_load((ROOT / "helm/kamerplanter/values.yaml").read_text())
        text = str(values["configMaps"]["frontend-nginx"]["data"]["default.conf"])
    return str(_without_comments(text, language="shell"))


@pytest.mark.parametrize("where", ["image", "chart"])
def test_the_profile_page_comes_from_the_backend_and_the_app_follows(where: str) -> None:
    found = re.search(
        r"location \^~ /p/ \{(?P<body>.*?)\n\s*include [^\n]*security-headers", _configuration(where), re.S
    )
    assert found, "no block for /p/"
    body = " ".join(found["body"].split())
    # In this order: the second condition holds for every value.
    assert (
        'set $kp_profile_page "$arg_app$uri"; '
        'if ($kp_profile_page ~ "^listed/p/[^~]*$") { rewrite ^ /public-listed.html last; } '
        "if ($arg_app) { rewrite ^ /public.html last; }"
    ) in body
    assert re.search(r"proxy_pass http://(kamerplanter-)?backend:8000;", body)
    for header in ("X-Forwarded-For $proxy_add_x_forwarded_for", "X-Real-IP $remote_addr"):
        assert f"proxy_set_header {header};" in body, "the limits count by sender"


@pytest.mark.parametrize("where", ["image", "chart"])
@pytest.mark.parametrize(
    ("address", "policy"),
    [
        ("/p/mona~secret", "no-referrer"),
        ("/p/mona~secret?app=1", "no-referrer"),
        ("/api/v1/public/plants/mona~secret", "no-referrer"),
        ("/plants/p/1", None),
        ("/pflanzen", None),
    ],
)
def test_the_address_of_a_profile_is_named_to_no_other_server(where: str, address: str, policy: str | None) -> None:
    block = re.search(r"map \$request_uri \$kp_referrer_policy \{(.*?)\}", _configuration(where), re.S)
    assert block
    rules = re.findall(r'"~([^"]+)"\s+"([^"]+)";', block[1])
    assert next((value for pattern, value in rules if re.search(pattern, address)), None) == policy
