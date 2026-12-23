"""Command-line entry points for local development."""

from __future__ import annotations

import argparse
import logging

from cv_match.config import get_settings
from cv_match.container import build_container
from cv_match.services.seeding import seed_database


def main() -> None:
    parser = argparse.ArgumentParser(prog="cv-match")
    subparsers = parser.add_subparsers(dest="command", required=True)

    seed_parser = subparsers.add_parser("seed", help="Seed a deterministic Michaelozon dataset subset.")
    seed_parser.add_argument("--force", action="store_true", help="Add missing rows anyway.")

    serve_parser = subparsers.add_parser("serve", help="Run the API with uvicorn.")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--reload", action="store_true")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    if args.command == "seed":
        settings = get_settings()
        container = build_container(settings)
        container.db.create_all()
        with container.db.session() as db:
            resumes, offers = seed_database(
                db, container.preprocessor, container.skills, force=args.force
            )
        print(f"Seeded {resumes} resumes and {offers} offers.")
        container.db.dispose()
    elif args.command == "serve":
        import uvicorn

        uvicorn.run(
            "cv_match.main:app",
            host=args.host,
            port=args.port,
            reload=args.reload,
        )


if __name__ == "__main__":
    main()
