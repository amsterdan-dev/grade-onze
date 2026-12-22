import pytest

from marketplace.modules.platform.domain.suspension import (
    Charge,
    ChargeDecision,
    Reason,
    Support,
    Suspension,
)


@pytest.mark.parametrize("reason", list(Reason))
def test_suspension_holds_sales_but_preserves_existing_obligations(reason: Reason) -> None:
    policy = Suspension(reason)
    assert policy.payment(Charge.NOT_ISSUED) is ChargeDecision.HOLD
    assert policy.payment(Charge.EXPIRATION_PENDING) is ChargeDecision.RECONCILE
    assert policy.payment(Charge.EXPIRED_UNPAID) is ChargeDecision.RELEASE_IF_DUE
    assert policy.payment(Charge.CAPTURED) is ChargeDecision.RECORD_AND_REVIEW


def test_incident_requires_identity_check_and_link_invalidation() -> None:
    commercial = Suspension(Reason.COMMERCIAL)
    incident = Suspension(Reason.SECURITY)
    assert commercial.support is Support.AUTHENTICATED_OWNER
    assert incident.support is Support.VERIFIED_CASE
    assert commercial.payment(Charge.ISSUED) is ChargeDecision.HIDE_AND_RECONCILE
    assert incident.payment(Charge.ISSUED) is ChargeDecision.REQUEST_EXPIRATION
