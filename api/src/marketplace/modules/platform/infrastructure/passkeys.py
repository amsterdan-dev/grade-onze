import json
from typing import Any

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    UserVerificationRequirement,
)

from ..application.team_keys import Context, Key, Owner, Trial

REQUIRED = UserVerificationRequirement.REQUIRED


class Passkeys:
    def __init__(self, label: str = "Titular") -> None:
        self.label = label

    def options(self, host: str, owner: Owner, trial: Trial) -> dict[str, object]:
        if owner.key is None:
            registration = generate_registration_options(
                rp_id=host,
                rp_name="Grade Onze · " + host,
                user_id=owner.actor.bytes,
                user_name=self.label + " · " + host,
                challenge=trial.challenge,
                timeout=120000,
                authenticator_selection=AuthenticatorSelectionCriteria(
                    user_verification=REQUIRED,
                ),
            )
            result: dict[str, object] = json.loads(options_to_json(registration))
            return result
        request = generate_authentication_options(
            rp_id=host,
            challenge=trial.challenge,
            timeout=120000,
            user_verification=REQUIRED,
            allow_credentials=[PublicKeyCredentialDescriptor(id=owner.key.credential)],
        )
        authentication: dict[str, object] = json.loads(options_to_json(request))
        return authentication

    def verify(
        self, context: Context, owner: Owner, trial: Trial, credential: dict[str, Any]
    ) -> Key | None:
        # Only the library handles WebAuthn signatures, RP binding and UV verification.
        try:
            response = credential["response"]
            data = json.loads(base64url_to_bytes(response["clientDataJSON"]))
            if data.get("crossOrigin", False) is not False or "topOrigin" in data:
                return None
            if owner.key is None:
                created = verify_registration_response(
                    credential=credential,
                    expected_challenge=trial.challenge,
                    expected_rp_id=context.host,
                    expected_origin=context.origin,
                    require_user_verification=True,
                )
                if (
                    not 1 <= len(created.credential_id) <= 1023
                    or not 1 <= len(created.credential_public_key) <= 4096
                ):
                    return None
                return Key(created.credential_id, created.credential_public_key, created.sign_count)

            if base64url_to_bytes(credential["rawId"]) != owner.key.credential:
                return None
            handle = response.get("userHandle")
            if handle is not None and base64url_to_bytes(handle) != owner.actor.bytes:
                return None
            verified = verify_authentication_response(
                credential=credential,
                expected_challenge=trial.challenge,
                expected_rp_id=context.host,
                expected_origin=context.origin,
                credential_public_key=owner.key.public_key,
                credential_current_sign_count=owner.key.counter,
                require_user_verification=True,
            )
            return Key(verified.credential_id, owner.key.public_key, verified.new_sign_count)
        except Exception:
            # The verifier accepts untrusted CBOR and JSON. Never echo malformed credentials.
            return None
