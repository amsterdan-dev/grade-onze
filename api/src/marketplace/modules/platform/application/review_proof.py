"""Bind one moderator verification to the exact action and review queue."""

import json
import secrets
from hashlib import sha256
from uuid import uuid4

from .team_keys import Authenticator, Context, Owner, Trial


def binding(context: Context, operator: Owner, scope: str, intent: dict[str, object]) -> bytes:
    payload = [
        scope,
        context.host,
        context.origin,
        context.token,
        str(operator.actor),
        operator.generation,
        intent,
    ]
    return sha256(
        json.dumps(payload, default=str, sort_keys=True, separators=(",", ":")).encode()
    ).digest()


def challenge(context: Context, operator: Owner, scope: str, intent: dict[str, object]) -> Trial:
    return Trial(
        uuid4(), secrets.token_bytes(32) + binding(context, operator, scope, intent), False
    )


def verify(
    device: Authenticator,
    context: Context,
    operator: Owner,
    trial: Trial,
    credential: dict[str, object],
    scope: str,
    intent: dict[str, object],
) -> int | None:
    if (
        trial.register
        or not operator.key
        or not secrets.compare_digest(
            trial.challenge[32:], binding(context, operator, scope, intent)
        )
    ):
        return None
    answer = device.verify(context, operator, trial, credential)
    if answer and answer.credential == operator.key.credential:
        return answer.counter
    return None
