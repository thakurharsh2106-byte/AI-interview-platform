"""CLI and Web Server entrypoint for the AI Mock Interview Python application."""

import argparse
import os
import sys

from ai_mock_interview.cli import TerminalApp, print_feedback_report, warn


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-mock-interview",
        description="AI-Powered Mock Interview Platform (Python Web & Terminal Edition)",
    )
    sub = parser.add_subparsers(dest="command")
    web_parser = sub.add_parser("web", help="Start the FastAPI web application")
    web_parser.add_argument(
        "--host",
        default=os.environ.get("HOST", "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"),
        help="Bind host (defaults to 0.0.0.0 when PORT is set, else 127.0.0.1)",
    )
    web_parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PORT", "8000")),
        help="Bind port (defaults to $PORT or 8000)",
    )

    sub.add_parser("interactive", help="Launch the interactive terminal dashboard")
    sub.add_parser("demo", help="Run an end-to-end automated terminal demo")
    sub.add_parser("list", help="List saved mock interviews")

    fb_parser = sub.add_parser("feedback", help="Print feedback report for an interview ID")
    fb_parser.add_argument("mock_id", help="Interview mock_id UUID")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "web":
        import uvicorn

        uvicorn.run("ai_mock_interview.web:app", host=args.host, port=args.port, reload=False)
        return 0

    app = TerminalApp()

    if args.command == "demo":
        return app.run_demo()

    if args.command == "list":
        interviews = app.service.list_interviews()
        if not interviews:
            warn("No interviews found.")
            return 0
        for item in interviews:
            print(
                f"{item['mock_id']} | {item['job_position']} "
                f"({item['job_experience']} yrs) | {item['created_at']}"
            )
        return 0

    if args.command == "feedback":
        report = app.service.get_feedback_report(args.mock_id)
        print_feedback_report(report)
        return 0

    return app.run_interactive()


if __name__ == "__main__":
    sys.exit(main())
