"""Command-line interface for running the ADK podcast swarm or serving the web portal."""

from __future__ import annotations

import argparse
import asyncio
import http.server
import os
import socketserver
from functools import partial

from google.genai import types

from podcast_swarm.agent import build_persistent_runner
from podcast_swarm.config import get_settings
from podcast_swarm.observability.logging_config import configure_logging, get_logger
from podcast_swarm.observability.tracing import configure_tracing
from podcast_swarm.seed_demo import run_governed_demo_production

logger = get_logger("podcast_swarm.cli")


async def _run_live_adk_session(user_prompt: str, user_id: str, session_id: str) -> None:
    """Execute the full Google ADK Runner with persistent session storage."""
    settings = get_settings()
    runner = build_persistent_runner(settings)
    session_service = runner.session_service

    existing = await session_service.get_session(
        app_name=runner.app_name, user_id=user_id, session_id=session_id
    )
    if existing is None:
        await session_service.create_session(
            app_name=runner.app_name, user_id=user_id, session_id=session_id
        )

    content = types.Content(role="user", parts=[types.Part(text=user_prompt)])
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=content,
    ):
        if event.content and event.content.parts:
            text_chunks = [p.text for p in event.content.parts if getattr(p, "text", None)]
            if text_chunks:
                logger.info(
                    "adk_event",
                    author=event.author,
                    preview=" ".join(text_chunks)[:240],
                )


def _serve_site(port: int) -> None:
    settings = get_settings()
    site_dir = settings.resolve_path(settings.site_dir)
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(site_dir))
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        logger.info("portal_server_started", url=f"http://127.0.0.1:{port}", directory=str(site_dir))
        print(f"Podcast Web Portal running at http://127.0.0.1:{port} (Ctrl+C to stop)")
        httpd.serve_forever()


def main() -> None:
    """Entrypoint for `podcast-swarm` CLI."""
    parser = argparse.ArgumentParser(
        prog="podcast-swarm",
        description="Google ADK Multi-Agent Studio for 'AI Transformation in LATAM' Podcast.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run_cmd = sub.add_parser("run", help="Run the podcast production swarm.")
    run_cmd.add_argument(
        "--mode",
        choices=["live", "demo"],
        default="demo",
        help="'live' invokes Gemini via ADK Runner; 'demo' runs the governed synthetic pipeline offline.",
    )
    run_cmd.add_argument(
        "--auto-approve",
        action="store_true",
        help="Auto-approve the Human-in-the-Loop publish gate (for CI/demo runs).",
    )
    run_cmd.add_argument(
        "--prompt",
        default=(
            "Generate the full 1-year biweekly (26-episode) calendar for 'AI Transformation in LATAM' "
            "and produce ONLY Episodes 1 and 2 (15-minute scripts, cover art, audio, and web portal)."
        ),
        help="Initial prompt passed to the ADK root_agent in live mode.",
    )
    run_cmd.add_argument("--user-id", default="producer_01")
    run_cmd.add_argument("--session-id", default="latam_podcast_season_1")

    serve_cmd = sub.add_parser("serve", help="Serve the generated static podcast web portal locally.")
    serve_cmd.add_argument("--port", type=int, default=8080)

    args = parser.parse_args()
    if getattr(args, "auto_approve", False):
        os.environ["AUTO_APPROVE_PUBLISH"] = "true"

    settings = get_settings()
    configure_logging(settings)
    configure_tracing(settings)

    if args.command == "serve":
        _serve_site(args.port)
        return

    if args.mode == "live":
        asyncio.run(_run_live_adk_session(args.prompt, args.user_id, args.session_id))
    else:
        asyncio.run(run_governed_demo_production(auto_approve=args.auto_approve))


if __name__ == "__main__":
    main()
