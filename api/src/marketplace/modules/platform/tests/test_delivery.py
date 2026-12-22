from typing import Never
from uuid import uuid4

import pytest

from marketplace.modules.platform.application.sellers import DeliveryUnavailable, Sellers
from marketplace.modules.platform.application.stores import UnknownStore
from marketplace.modules.platform.infrastructure.mail import LocalInbox


def test_mailbox_is_disabled_outside_the_simulation() -> None:
    def forbidden() -> Never:
        raise AssertionError("A emissão não deve começar")

    central = "central.exemplo.test"
    sellers = Sellers(central, forbidden)
    with pytest.raises(UnknownStore):
        sellers.request_code("mare.exemplo.test", uuid4())
    with pytest.raises(DeliveryUnavailable):
        sellers.request_code(central, uuid4())
    with pytest.raises(DeliveryUnavailable):
        LocalInbox().send("equipe@example.org", uuid4(), "0" * 32)
