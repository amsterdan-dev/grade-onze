from typing import TYPE_CHECKING
from xml.etree.ElementTree import fromstring

if TYPE_CHECKING:
    from expect_failure import expected_failure
else:
    from scripts.expect_failure import expected_failure


def test_incidental_failure_or_wrong_rule_is_not_a_detected_mutation() -> None:
    report = fromstring(
        '<testsuite><testcase name="target[blue]"><failure message="RuntimeError"/>'
        '</testcase><testcase name="other"><failure message="assert 0 == 1"/>'
        "</testcase></testsuite>"
    )
    assert not expected_failure(report, "target", "assert ")
    assert expected_failure(report, "target", "RuntimeError")
    assert expected_failure(report, "other", "assert 0 ==")
    assert not expected_failure(report, "othe", "assert ")
