import logging
import os

import httpx

log = logging.getLogger("agri.ejochat")

DEFAULT_URL = "https://api.ejolabs.com/api/v1/subiza"


class EjoChatError(Exception):
    pass


def extract_text(data) -> str | None:
    """Find the answer text in a JSON reply whose exact shape is not yet confirmed."""
    if isinstance(data, str):
        return data.strip() or None
    if isinstance(data, list):
        for item in data:
            found = extract_text(item)
            if found:
                return found
        return None
    if isinstance(data, dict):
        for key in ("reply", "response", "answer", "content", "message", "text", "output", "result", "data"):
            if key in data:
                found = extract_text(data[key])
                if found:
                    return found
        choices = data.get("choices")
        if isinstance(choices, list) and choices:
            return extract_text(choices[0])
    return None


class EjoChatClient:
    def __init__(self, api_key: str, url: str, timeout_s: float = 25.0):
        self.api_key = api_key
        self.url = url
        self.timeout_s = timeout_s

    async def ask(self, prompt: str) -> str:
        headers = {"X-API-Key": self.api_key, "Content-Type": "application/json"}
        body = {"messages": [{"role": "user", "content": prompt}]}
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                response = await client.post(self.url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise EjoChatError(f"EjoChat unreachable: {exc}") from exc

        if response.status_code in (401, 403):
            raise EjoChatError("EjoChat rejected the API key")
        if response.status_code == 429:
            raise EjoChatError("EjoChat rate limit reached")
        if response.status_code >= 400:
            raise EjoChatError(f"EjoChat returned HTTP {response.status_code}")

        try:
            data = response.json()
        except ValueError:
            text = response.text.strip()
            if text:
                return text
            raise EjoChatError("EjoChat returned an empty reply")

        text = extract_text(data)
        if not text:
            log.warning("Unrecognised EjoChat response shape: %s", str(data)[:500])
            raise EjoChatError("Could not read the EjoChat response")
        return text


def build_client() -> EjoChatClient | None:
    api_key = os.getenv("EJO_API_KEY")
    if not api_key:
        log.info("EJO_API_KEY is not set; chat uses the built-in rules engine")
        return None
    log.info("EjoChat is enabled")
    return EjoChatClient(api_key, os.getenv("EJO_API_URL", DEFAULT_URL))


def build_prompt(
    question: str,
    *,
    crop: str | None,
    soil: dict | None,
    area_ha: float | None,
    season: str,
    risks: list[str] | None,
) -> str:
    """risks: None = unknown (no parcel or forecast unavailable), [] = none expected."""
    lines = [
        "You are EjoChat, an agronomy assistant for smallholder farmers in Rwanda.",
        "Reply in the same language as the farmer's question (Kinyarwanda if they write in Kinyarwanda).",
        "Be short, practical and safe. Do not give pesticide doses; when unsure, tell the farmer to ask the sector agronomist.",
        "",
        "Farm context:",
        f"- Season now: {season}",
    ]
    if crop:
        lines.append(f"- Crop: {crop}")
    if area_ha is not None:
        lines.append(f"- Parcel area: {area_ha:g} ha")
    if soil:
        lines.append("- Soil test (mg/kg): " + ", ".join(f"{k.upper()}={v:g}" for k, v in soil.items()))
    if risks:
        lines.append("- Weather risks in the next 3 days: " + "; ".join(risks))
    elif risks is not None:
        lines.append("- No weather risks are forecast for the next 3 days.")
    lines += ["", "Farmer's question:", question]
    return "\n".join(lines)