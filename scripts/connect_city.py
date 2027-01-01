"""Point the online system at a city: the judges' Evaluator, or our Test Runner through a tunnel.

Usage:  .venv/bin/python scripts/connect_city.py https://THE-CITY-ADDRESS

It asks for the key, checks that the city accepts it, saves both on Vercel and deploys.
"""

import sys
from getpass import getpass

import httpx
from deploy import REPOSITORY, deploy, send_settings
from dotenv import dotenv_values


def problem_with(url: str, key: str) -> str | None:
    try:
        answer = httpx.get(f"{url}/v1/documents", headers={"Authorization": f"Bearer {key}"}, timeout=20)
    except httpx.HTTPError as error:
        return f"The city can't be reached: {error}"
    if answer.status_code == 401:
        return "The city doesn't accept this key."
    return None if answer.is_success else f"The city answered {answer.status_code}."


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].startswith("http"):
        sys.exit("Usage: .venv/bin/python scripts/connect_city.py https://THE-CITY-ADDRESS")
    url = sys.argv[1].rstrip("/")
    if "localhost" in url or "127.0.0.1" in url:
        sys.exit("The online system can't reach this computer. Open a tunnel first: see docs/DEPLOY.md")
    key = getpass("City key (invisible. Press Enter to use the one in .env): ").strip()
    key = key or dotenv_values(REPOSITORY / ".env").get("CITY_KEY") or ""
    if problem := problem_with(url, key):
        sys.exit(f"{problem} Nothing was changed.")
    print("The city accepts the key. Saving it on Vercel")
    send_settings({"CITY_URL": url, "CITY_KEY": key})
    deploy()
    print(f"Done. The online system now works with {url}")


if __name__ == "__main__":
    main()
