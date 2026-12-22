import pytest

from marketplace.modules.platform.domain.seller import InvalidLabel, Proposal, store_label


@pytest.mark.parametrize(
    "label",
    [
        "",
        "a",
        "ab",
        "-time",
        "time-",
        "www",
        "Admin",
        "central",
        "a.b",
        "a/b",
        "a:80",
        "xn--teste",
        "A_B",
        "máré",
        "a" * 41,
        "a\u200bb",
    ],
)
def test_only_a_single_unreserved_label_can_be_requested(label: str) -> None:
    with pytest.raises(InvalidLabel):
        store_label(label)


def test_brand_names_may_coincide_but_do_not_determine_the_address() -> None:
    a = Proposal.prepare("  Unia\u0303o  ", "TIME-01", "localhost", "one@example.test")
    b = Proposal.prepare("União", "time-02", "localhost", "two@example.test")
    assert a.name == b.name == "União"
    assert a.address == "time-01.localhost"
    assert b.address == "time-02.localhost"
    assert store_label("a" * 40) == "a" * 40
