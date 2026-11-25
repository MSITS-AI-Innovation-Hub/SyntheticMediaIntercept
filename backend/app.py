"""Run the DeepTrace web service: python -m backend.app

Local test (http, no TLS):
  set DEEPTRACE_COOKIE_SECURE=0, DEEPTRACE_SESSION_SECRET, DEEPTRACE_USERS
  (create a user hash with: python -m backend.app --hash)
Listens on 127.0.0.1:8000 unless DEEPTRACE_HOST / DEEPTRACE_PORT are set.
"""
from __future__ import annotations

import getpass
import os
import sys


def main() -> None:
    if "--hash" in sys.argv:
        from .web import hash_password
        print(hash_password(getpass.getpass("Password: ")))
        return
    import uvicorn
    uvicorn.run("backend.web:app", host=os.environ.get("DEEPTRACE_HOST", "127.0.0.1"),
                port=int(os.environ.get("DEEPTRACE_PORT", "8000")), log_level="info")


if __name__ == "__main__":
    main()
