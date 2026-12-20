import json
import os
import time
import webbrowser

from pathlib import Path
from threading import Thread
from urllib.request import urlopen

import uvicorn


ROOT = Path(__file__).resolve().parents[1]

DB = ROOT / "storage" / "api_demo.sqlite3"

HOST, PORT = "127.0.0.1", 8001

URL = f"http://{HOST}:{PORT}"


# Open dashboard after server startup
def open_dashboard(server):

    for _ in range(150):

        if server.started:
            break

        time.sleep(0.2)

    else:

        print("Startup is slow. When ready, open", URL)
        return

    try:

        with urlopen(
            URL + "/api/v1/summary",
            timeout=8
        ) as response:

            counts = json.load(response)

        print(
            "Stored documents:",
            counts["documents"]
        )

    except (OSError, ValueError, KeyError, TypeError) as exc:

        print("Database check failed:", exc)
        print("Check", DB)

        return

    print("Open", URL)

    webbrowser.open(URL)


# Start the application
def main():

    if not DB.is_file():

        raise SystemExit(
            f"Missing database: {DB}"
        )

    os.environ["DOCRECON_DB_PATH"] = str(DB)

    print(
        "Using database:",
        DB,
        flush=True
    )

    config = uvicorn.Config(

        "app.api.main:app",

        host=HOST,

        port=PORT
    )

    server = uvicorn.Server(config)

    Thread(

        target=open_dashboard,

        args=(server,),

        daemon=True

    ).start()

    try:

        server.run()

    except KeyboardInterrupt:

        pass


if __name__ == "__main__":

    main()