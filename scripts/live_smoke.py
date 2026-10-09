"""Manual provider smoke test; this spends money and must never run in CI.

Usage:
    uv run python scripts/live_smoke.py --yes [--address "..."] [--with-image]
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core.config import get_settings  # noqa: E402
from src.core.exceptions import ProviderNotConfiguredError  # noqa: E402
from src.core.usage_collector import usage_scope  # noqa: E402
from src.llm.base import ImageEditRequest  # noqa: E402
from src.llm.structured_output import StructuredOutputRunner  # noqa: E402
from src.models.image_model import ImageBlob  # noqa: E402
from src.services.runtime_service import RuntimeService  # noqa: E402

DEFAULT_ADDRESS = "191 Peachtree St NE, Atlanta, GA 30303"
ONE_MILE_METERS = 1609.344
PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x0dIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
    b"\x0d\x0a-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class SmokeEcho(BaseModel):
    ok: bool
    echo: str


def _hint(name: str, exc: Exception) -> str:
    """Map common provider errors to a non-secret, action-oriented remediation."""
    message = str(exc)
    if isinstance(exc, ProviderNotConfiguredError):
        return "fill the named variable in .env, then rerun this command"
    if "REQUEST_DENIED" in message:
        return "enable the required Google API and check server-key API/IP restrictions"
    if "OVER_QUERY_LIMIT" in message or "429" in message:
        return "check quota/billing, then wait for quota recovery before retrying"
    if "Census ACS rejected" in message:
        return "activate the Census API key and verify CENSUS_ACS_YEAR"
    if "401" in message or "403" in message:
        return "check credentials, project permissions, and enabled provider APIs"
    if name.startswith("vertex"):
        return "enable the Vertex AI API on the GOOGLE_API_KEY project and verify the model ID"
    return "check the provider status, credentials, and the safe error above"


async def check(name: str, step: Callable[[], Awaitable[Any]]) -> tuple[Any, bool]:
    """Run one probe and print a compact result row without disclosing configuration."""
    try:
        result = await step()
        print(f"PASS  {name}")
        return result, True
    except Exception as exc:  # noqa: BLE001 - report every failure and continue
        print(f"FAIL  {name}: {type(exc).__name__}: {exc}")
        print(f"      Fix: {_hint(name, exc)}")
        return None, False


async def main(args: argparse.Namespace) -> int:
    runtime = RuntimeService.build(get_settings())
    failures = 0
    print("Provider smoke test (each probe is live and may incur provider charges)")
    try:
        with usage_scope() as usage:
            geo, passed = await check(
                "google geocoding",
                lambda: runtime.geocoder.geocode(args.address),
            )
            failures += not passed
            point = geo.location if geo is not None else None
            if point is None:
                print("FAIL  google places: skipped because geocoding failed")
                print("FAIL  google routes: skipped because geocoding failed")
                print("FAIL  Census geocoder + ACS: skipped because geocoding failed")
                failures += 3
            else:
                _, passed = await check(
                    "google places (New)",
                    lambda: runtime.poi.search_nearby(
                        point,
                        ["coffee_shop"],
                        ONE_MILE_METERS,
                        1,
                    ),
                )
                failures += not passed
                _, passed = await check(
                    "google routes",
                    lambda: runtime.routing.drive_times(point, [point]),
                )
                failures += not passed
                _, passed = await check(
                    "Census geocoder + ACS",
                    lambda: runtime.demographics.demographics(point),
                )
                failures += not passed
            runner = StructuredOutputRunner(runtime.llm, runtime.prompts)
            _, passed = await check(
                "anthropic structured output",
                lambda: runner.run(
                    operation="smoke_test",
                    output_model=SmokeEcho,
                    task_template="analysis/smoke_test.v1.jinja",
                    context={"input_json": '{"probe":"minimal"}'},
                ),
            )
            failures += not passed
            _, passed = await check(
                "vertex embeddings",
                lambda: runtime.embedding.embed(["retail"]),
            )
            failures += not passed
            if args.with_image:
                _, passed = await check(
                    "vertex image edit",
                    lambda: runtime.image.edit_image(
                        ImageEditRequest(
                            operation="smoke_image_edit",
                            source=ImageBlob(data=PNG_1X1, mime_type="image/png"),
                            prompt="Preserve this one-pixel image.",
                            variations=1,
                        )
                    ),
                )
                failures += not passed
            else:
                print("SKIP  vertex image edit (run again with --with-image to make one edit)")
        print(f"\nResult: {'PASS' if not failures else f'FAIL ({failures} checks)'}")
        print(f"Recorded {len(usage)} usage events; provider values and secrets are never printed.")
        return 0 if not failures else 1
    finally:
        await runtime.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", help="confirm this spends real API money")
    parser.add_argument("--address", default=DEFAULT_ADDRESS)
    parser.add_argument(
        "--with-image",
        action="store_true",
        help="also make one billable Vertex image-edit call using a built-in 1x1 PNG",
    )
    parsed = parser.parse_args()
    if not parsed.yes:
        parser.error("refusing to call live APIs without --yes")
    sys.exit(asyncio.run(main(parsed)))
