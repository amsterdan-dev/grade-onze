from uuid import uuid4

import pytest

from ..domain.case import Case, SupportConflict, SupportDenied


def test_b4_agent_needs_identity_evidence_and_a_current_case() -> None:
    ref = uuid4()
    problem = Case("agent", ref, "open", True, False, False)
    with pytest.raises(SupportDenied):
        problem.permit("access", ref)
    problem.permit("access", ref, verified=True)
    for action in ("adjust", "retry", "resolve", "refund"):
        with pytest.raises(SupportDenied):
            problem.permit(action, ref)
    desk = Case("agent", ref, "open", False, True, False)
    desk.permit("adjust", ref)
    with pytest.raises(SupportDenied):
        desk.permit("adjust", uuid4())
    for pending, disputed, expiring in ((3000, 0, False), (0, 1, False), (0, 0, True)):
        with pytest.raises(SupportConflict):
            desk.ensure_resolvable(
                ref, pending, disputed, charge="expiring" if expiring else "closed"
            )
    for charge in ("held", "delivered", "uncertain", "queued"):
        with pytest.raises(SupportConflict):
            desk.ensure_resolvable(ref, 0, 0, charge=charge)
    desk.ensure_resolvable(ref, 0, 0, charge="closed")


def test_b4_customer_can_never_authorize_refunds_or_review_an_incomplete_delivery() -> None:
    buyer = Case("buyer", None, None, False, True, False)
    buyer.permit("open", None)
    for action in ("access", "refund", "adjust", "resolve"):
        with pytest.raises(SupportDenied):
            buyer.permit(action, None)
    with pytest.raises(SupportConflict):
        buyer.permit("rate", None)
    Case("buyer", None, None, False, True, True).permit("rate", None)
    with pytest.raises(SupportDenied):
        Case("buyer", None, None, True, False, False).permit("open", None)


def test_no_financial_write_after_resolution() -> None:
    ref = uuid4()
    closed = Case("agent", ref, "resolved", False, True, True)
    with pytest.raises(SupportConflict):
        closed.permit("retry", ref)
    with pytest.raises(SupportDenied):
        closed.permit("rate", ref)
