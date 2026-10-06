"""Manual live smoke test: hit each real provider once. Never run in CI (costs money).

Usage:
    uv run python scripts/live_smoke.py --yes [--address "..."] [--image photo.jpg] [--embed]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.config import get_settings  # noqa: E402
from src.core.usage_collector import usage_scope  # noqa: E402
from src.integrations.clients.presigned_url_client import sniff_image_type  # noqa: E402
from src.llm.base import ImageEditRequest  # noqa: E402
from src.llm.structured_output import StructuredOutputRunner  # noqa: E402
from src.models.image_model import ImageBlob  # noqa: E402
from src.services.runtime_service import RuntimeService  # noqa: E402

DEFAULT_ADDRESS = "191 Peachtree St NE, Atlanta, GA 30303"
ONE_MILE_METERS = 1609.344


class SmokeEcho(BaseModel):
    ok: bool
    echo: str


async def check(name: str, step: Callable[[], Awaitable[Any]]) -> Any:
    try:
        result = await step()
        print(f"[ok]   {name}")
        return result
    except Exception as exc:  # noqa: BLE001 - report every failure and continue
        print(f"[FAIL] {name}: {type(exc).__name__}: {exc}")
        return None


async def main(args: argparse.Namespace) -> int:
    runtime = RuntimeService.build(get_settings())
    print(json.dumps(runtime.provider_status(), indent=2))
    with usage_scope() as usage:
        geo = await check("google geocoding", lambda: runtime.geocoder.geocode(args.address))
        if geo is not None:
            point = geo.location
            places = await check(
                "google places nearby",
                lambda: runtime.poi.search_nearby(point, ["coffee_shop"], ONE_MILE_METERS, 5),
            )
            if places:
                await check(
                    "google routes matrix",
                    lambda: runtime.routing.drive_times(point, [places[0].location]),
                )
            await check("census tract + ACS", lambda: runtime.demographics.demographics(point))
        runner = StructuredOutputRunner(runtime.llm, runtime.prompts)
        await check(
            "anthropic structured output",
            lambda: runner.run(
                operation="smoke_test",
                output_model=SmokeEcho,
                task_template="analysis/smoke_test.v1.jinja",
                context={"input_json": json.dumps({"address": args.address})},
            ),
        )
        if args.image:
            data = Path(args.image).read_bytes()
            mime = sniff_image_type(data) or "image/jpeg"
            source = ImageBlob(data=data, mime_type=mime)
            result = await check(
                "vertex image edit",
                lambda: runtime.image.edit_image(
                    ImageEditRequest(
                        operation="smoke_test",
                        source=source,
                        prompt=runtime.prompts.render("analysis/smoke_image_edit.v1.jinja"),
                        variations=1,
                    )
                ),
            )
            if result is not None:
                out = Path(args.image).with_suffix(".smoke.png")
                out.write_bytes(result.images[0].data)
                print(f"       wrote {out}")
        if args.embed:
            await check("vertex embedding", lambda: runtime.embedding.embed(["retail space"]))
    await runtime.aclose()
    print("\nusage:")
    for record in usage:
        print("  " + record.model_dump_json())
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="confirm this spends real API money")
    parser.add_argument("--address", default=DEFAULT_ADDRESS)
    parser.add_argument("--image", help="local photo to send to the Vertex image model")
    parser.add_argument("--embed", action="store_true", help="also call the embedding model")
    parsed = parser.parse_args()
    if not parsed.yes:
        parser.error("refusing to call live APIs without --yes")
    sys.exit(asyncio.run(main(parsed)))
