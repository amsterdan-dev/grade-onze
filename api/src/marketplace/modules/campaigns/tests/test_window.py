from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from marketplace.modules.campaigns.domain.window import (
    CampaignConflict,
    Phase,
    choose,
    close,
    confirmed_name,
)

NOW = datetime(2026, 12, 22, 18, tzinfo=UTC)


def test_deadline_excludes_the_last_instant_and_drops_unavailable_numbers() -> None:
    assert choose("open", NOW, NOW + timedelta(seconds=1), False)
    for state, clock, bought in (
        ("draft", NOW, False),
        ("open", NOW, True),
        ("open", NOW + timedelta(seconds=1), False),
    ):
        with pytest.raises(CampaignConflict):
            choose(cast(Phase, state), clock, NOW + timedelta(seconds=1), bought)
    assert confirmed_name("  ana    souza ") == "ANA SOUZA"
    with pytest.raises(CampaignConflict):
        confirmed_name(" -- ")


def test_only_reconciled_complete_group_can_close_early() -> None:
    for minimum, blocked in ((False, True), (False, False), (True, True)):
        with pytest.raises(CampaignConflict):
            close("open", NOW, NOW + timedelta(days=1), minimum, blocked)
    assert close("open", NOW, NOW + timedelta(days=1), True, False) == "review"
    assert close("open", NOW, NOW, False, True) == "refunding"
    assert close("open", NOW, NOW, True, True) == "review"
    assert close("open", NOW, NOW, False, False) == "refunding"
    assert close("review", NOW, NOW, True, False) == "review"
