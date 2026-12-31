"""Start the game: python -m coupbot.play  (add --share to let friends on your Wi-Fi join)"""

import argparse
import os
import threading
import webbrowser


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--share", action="store_true", help="accept players from your local network")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args()
    os.environ["COUPBOT_SHARE"] = "1" if args.share else "0"

    import uvicorn

    from .server.app import lan_address

    print(f"\n  Play here:           http://localhost:{args.port}")
    if args.share and (address := lan_address()):
        print(f"  Friends on your Wi-Fi: http://{address}:{args.port}")
    print("  Stop with Ctrl+C\n")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, [f"http://localhost:{args.port}"]).start()
    uvicorn.run("coupbot.server.app:app", host="0.0.0.0" if args.share else "127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
