"""INTEGRATION_KEYS entries: `name:sha256hex[:resource[+resource]]`."""

from __future__ import annotations

import hashlib

import pytest

from app.core.config import get_settings

KEY, OTHER = "hc_made_up_key", "hc_made_up_other"
HASH, OTHER_HASH = (hashlib.sha256(k.encode()).hexdigest() for k in (KEY, OTHER))


def _statuses(client, key: str = KEY) -> tuple[int, int]:
    """(evening-brief, monthly-summary)"""
    headers = {"Authorization": f"Bearer {key}"}
    return tuple(
        client.get(f"/integrations/{route}", headers=headers).status_code
        for route in ("evening-brief", "monthly-summary")
    )


@pytest.mark.parametrize(
    ("entry", "expected"),
    [
        (f"n:{HASH}", (200, 403)),  # issued before resources existed
        (f" n : {HASH.upper()} ", (200, 403)),
        (f"n:{HASH}:monthly-summary", (403, 200)),
        (f"n:{HASH}:evening-brief", (200, 403)),
        (f"n:{HASH}:evening-brief+monthly-summary", (200, 200)),
        (f"n:{HASH}: evening-brief + monthly-summary ", (200, 200)),
        (f"a:{HASH},b:{HASH}:monthly-summary", (200, 200)),  # one key listed twice: both grants
        # Unknown resources grant nothing, and never fall back to the older two-part access
        (f"n:{HASH}:nope", (403, 403)),
        (f"n:{HASH}:*", (403, 403)),
        (f"n:{HASH}:", (403, 403)),
        (f"n:{HASH}:Evening-Brief", (403, 403)),
        (f"n:{HASH}:nope+monthly-summary", (403, 200)),
        # Malformed entries are no entry at all
        (f"n:{HASH}:evening-brief:monthly-summary", (401, 401)),
        (f":{HASH}:monthly-summary", (401, 401)),
        (f"n:{HASH[:-1]}:monthly-summary", (401, 401)),
        (f"n:{HASH[:-1]}é", (401, 401)),
        (HASH, (401, 401)),
        ("", (401, 401)),
    ],
)
def test_entry_grants(client, monkeypatch, entry: str, expected: tuple[int, int]) -> None:
    monkeypatch.setattr(get_settings(), "integration_keys", entry)
    assert _statuses(client) == expected
    # Whatever the entry is, on either side, its neighbours keep working and grant it nothing
    for keys in (f"{entry},planner:{OTHER_HASH}", f"planner:{OTHER_HASH},{entry}"):
        monkeypatch.setattr(get_settings(), "integration_keys", keys)
        assert _statuses(client, OTHER) == (200, 403)
        assert _statuses(client) == expected
    assert _statuses(client, "hc_wrong") == (401, 401)
