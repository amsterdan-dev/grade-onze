from uuid import uuid4

import pytest

from marketplace.modules.platform.domain.review import Dossier, InvalidDecision, Verdict, decide


def test_review_must_identify_the_exact_confirmed_request_and_address() -> None:
    record = Dossier(uuid4(), "Aurora", "aurora-norte.localhost", 42)
    result = decide(record, "aurora-norte.localhost", "FIC-724612", "aprovar")
    assert result.verdict is Verdict.APPROVE
    assert result.dossier == record
    assert decide(record, record.address, "FIC-724612", "recusar").verdict is Verdict.DECLINE
    for host in ("Aurora", "aurora.localhost", "aurora-norte.localhost.invalid", ""):
        with pytest.raises(InvalidDecision):
            decide(record, host, "FIC-724612", "aprovar")
    for ref in ("", "FIC-1", "contato@example.test", "FIC-1234567"):
        with pytest.raises(InvalidDecision):
            decide(record, record.address, ref, "aprovar")
    with pytest.raises(InvalidDecision):
        decide(record, record.address, "FIC-724612", "publicar")
