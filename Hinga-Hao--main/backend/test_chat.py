import asyncio
import logging

from ejochat import build_client, build_prompt

logging.basicConfig(level=logging.INFO)


async def main():
    client = build_client()
    if client is None:
        print("GEMINI_API_KEY is not set")
        return
    prompt = build_prompt(
        "Which fertilizer do I need?",
        crop="maize", soil=None, area_ha=0.5, season="Season A", risks=[],
    )
    print(await client.ask(prompt))


asyncio.run(main())