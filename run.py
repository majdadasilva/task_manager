"""Point d'entrée : python run.py [--host HOST] [--port PORT] [--data FILE]"""

from __future__ import annotations

import argparse
from pathlib import Path

from backend.server import create_server

ROOT = Path(__file__).resolve().parent


def main() -> None:
    parser = argparse.ArgumentParser(description="Task Manager - serveur local")
    parser.add_argument("--host", default="127.0.0.1", help="Adresse d'écoute")
    parser.add_argument("--port", type=int, default=8000, help="Port d'écoute")
    parser.add_argument(
        "--data",
        default=str(ROOT / "data" / "tasks.json"),
        help="Chemin du fichier JSON de persistance",
    )
    args = parser.parse_args()

    server = create_server(
        host=args.host,
        port=args.port,
        data_file=Path(args.data),
        static_dir=ROOT / "frontend",
    )
    host, port = server.server_address[:2]
    print(f"Task Manager : http://{host}:{port}")
    print("Ctrl+C pour arrêter le serveur.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du serveur.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
