"""Verify the expected rule and failure reason in the local pytest report."""

import sys
from xml.etree.ElementTree import Element, parse


def expected_failure(report: Element, test: str, reason: str) -> bool:
    return any(
        case.get("name", "").partition("[")[0] == test
        and failure.get("message", "").startswith(reason)
        for case in report.iter("testcase")
        for failure in case.findall("failure")
    )


if __name__ == "__main__":
    name, prefix = sys.argv[1:]
    if not expected_failure(parse("report.xml").getroot(), name, prefix):
        raise SystemExit(f"Falha esperada ausente em {name}. Confira o teste e a mutação.")
    print(f"Mutação detectada por {name} · {prefix}")
