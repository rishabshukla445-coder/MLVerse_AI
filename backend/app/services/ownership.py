"""Who owns a dataset or experiment.

Signed-in users own their items through their account ("user:<id>"). Guests own items through a
random browser ID sent in the X-Client-Id header ("guest:<id>"). When a request carries both, the
guest's items are moved to the account, so work done before signing in is kept.
"""

import re

import jwt
from fastapi import HTTPException, Request

from app.services import datasets, training
from app.services.auth import _secret

CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9-]{16,64}$")


def get_owner(request: Request) -> str:
    cid = request.headers.get("x-client-id", "")
    guest = f"guest:{cid}" if CLIENT_ID_RE.match(cid) else None

    user = None
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        try:
            user = "user:" + str(int(jwt.decode(header[7:], _secret(), algorithms=["HS256"])["sub"]))
        except (jwt.PyJWTError, KeyError, ValueError):
            raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.") from None

    if user:
        if guest:
            datasets.transfer(guest, user)
            training.transfer(guest, user)
        return user
    if guest:
        return guest
    raise HTTPException(status_code=400, detail="Please reload the page and try again.")