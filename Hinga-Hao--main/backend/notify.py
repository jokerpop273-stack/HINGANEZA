import logging
import os
import re
from typing import Protocol

import httpx

log = logging.getLogger("agri.notify")

PHONE_RE = re.compile(r"^\+2507[2389]\d{7}$")


class SmsError(Exception):
    pass


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"[\s\-().]", "", raw)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if digits.startswith("07"):
        digits = "+250" + digits[1:]
    elif digits.startswith("2507"):
        digits = "+" + digits
    return digits


def mask_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    return phone[:6] + "****" + phone[-3:]


class SmsSender(Protocol):
    name: str

    async def send(self, phone: str, text: str) -> None: ...


class ConsoleSmsSender:
    """Development sender: prints the SMS in the backend terminal."""

    name = "console"

    async def send(self, phone: str, text: str) -> None:
        log.info("SMS to %s (%d chars): %s", mask_phone(phone), len(text), text)


class AfricasTalkingSmsSender:
    """Africa's Talking gateway. Verify against their current docs before production."""

    name = "africastalking"

    def __init__(self, username: str, api_key: str, sender_id: str | None, base_url: str):
        self.username = username
        self.api_key = api_key
        self.sender_id = sender_id
        self.base_url = base_url

    async def send(self, phone: str, text: str) -> None:
        form = {"username": self.username, "to": phone, "message": text}
        if self.sender_id:
            form["from"] = self.sender_id
        headers = {"apiKey": self.api_key, "Accept": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(self.base_url, data=form, headers=headers)
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise SmsError(f"SMS gateway error: {exc}") from exc

        recipients = body.get("SMSMessageData", {}).get("Recipients", [])
        if not recipients or recipients[0].get("status") != "Success":
            raise SmsError("SMS was not accepted by the gateway")


def build_sms_sender() -> SmsSender:
    username = os.getenv("AT_USERNAME")
    api_key = os.getenv("AT_API_KEY")
    if username and api_key:
        return AfricasTalkingSmsSender(
            username=username,
            api_key=api_key,
            sender_id=os.getenv("AT_SENDER_ID"),
            base_url=os.getenv(
                "AT_BASE_URL", "https://api.africastalking.com/version1/messaging"
            ),
        )
    return ConsoleSmsSender()