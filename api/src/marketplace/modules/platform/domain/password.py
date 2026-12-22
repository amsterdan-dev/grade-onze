from unicodedata import normalize


class WeakPassword(ValueError):
    pass


# Small offline baseline for the synthetic environment. Compare whole values only.
COMMON = frozenset(
    {
        "123456789012345",
        "1234567890123456",
        "12345678901234567890",
        "passwordpassword",
        "qwertyuiopasdfgh",
        "senhasenhasenha",
        "minhasenhasecreta",
        "minhasenha123456",
        "correcthorsebatterystaple",
    }
)


def new_password(value: str, host: str, code: str) -> str:
    normalized = normalize("NFC", value)
    comparable = normalized.strip().casefold()
    if (
        not 15 <= len(normalized) <= 128
        or "\x00" in normalized
        or len(set(comparable)) < 2
        or comparable in COMMON
        or comparable in {host, host.partition(".")[0], code.casefold()}
    ):
        raise WeakPassword
    return normalized
