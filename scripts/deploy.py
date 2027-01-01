"""Send our settings to Vercel and deploy. Secrets go straight from this computer to Vercel.

Usage:  .venv/bin/python scripts/deploy.py

It tests the database password, asks which Vercel account to use, copies the settings
in .env there, pushes the code to GitHub and deploys the same code.
"""

import asyncio
import shutil
import subprocess
import sys
from getpass import getpass
from pathlib import Path
from urllib.parse import quote

from check_database import problem_with
from dotenv import dotenv_values

REPOSITORY = Path(__file__).resolve().parents[1]
DATABASE_USER = "postgres.vaykelobizbeagzsbpva"  # postgres.<Supabase project>
# Supabase puts a project behind one of these addresses, and only the dashboard says which
DATABASE_HOSTS = [f"aws-{number}-ap-southeast-1.pooler.supabase.com:6543" for number in (1, 0)]
VERCEL = ["npx", "--yes", "vercel@latest"]
PROJECT = "golden-hour"
SETTINGS = ["CITY_URL", "CITY_KEY", "CEREBRAS_API_KEY", "ADMIN_EMAIL", "ADMIN_PASSWORD"]


def run(*command: str, **options) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=REPOSITORY, text=True, **options)


def find_database() -> str:
    password = getpass("Database password (it stays invisible): ").strip()
    if not password:
        sys.exit("No password was given.")
    problems = []
    for host in DATABASE_HOSTS:
        address = f"postgresql://{DATABASE_USER}:{quote(password, safe='')}@{host}/postgres"
        problem = asyncio.run(problem_with(address))
        if problem is None:
            return address
        problems.append(f"  {host}: {problem}")
    sys.exit("The database didn't accept it:\n" + "\n".join(problems))


def choose_account() -> None:
    account = run(*VERCEL, "whoami", capture_output=True)
    if account.returncode == 0:
        if input(f"  Use the Vercel account {account.stdout.strip()}? [y/n] ").strip().lower() == "y":
            return
        run(*VERCEL, "logout", check=True)
    if run(*VERCEL, "login").returncode:
        sys.exit("The Vercel login didn't finish.")


def send_settings(settings: dict[str, str]) -> None:
    for name, value in settings.items():
        # The value goes through stdin, so it never appears in the list of running commands
        sent = run(*VERCEL, "env", "add", name, "--environment", "production", "--force", "--yes",
                   input=value, capture_output=True)
        if sent.returncode:
            sys.exit(f"Vercel refused {name}:\n{sent.stderr.replace(value, '***')}")
        print(f"  {name} saved")


def deploy() -> None:
    run("git", "add", ".", check=True)
    if run("git", "diff", "--cached", "--quiet").returncode:
        run("git", "commit", "-q", "-m", "Deploy the backend with one command", check=True)
    run("git", "push", check=True)
    if run(*VERCEL, "deploy", "--environment", "production", "--yes").returncode:
        sys.exit("The deployment failed. The reason is above.")


def main() -> None:
    for tool, advice in (("npx", "brew install node"), ("git", "xcode-select --install")):
        if not shutil.which(tool):
            sys.exit(f"{tool} is missing. Install it first: {advice}")
    saved = dotenv_values(REPOSITORY / ".env")
    missing = [name for name in SETTINGS if not saved.get(name)]
    if missing:
        sys.exit(f"Fill these in .env first: {', '.join(missing)}")

    print("1/4 Testing the database")
    address = find_database()
    print("2/4 Choosing the Vercel account and project")
    choose_account()
    if run(*VERCEL, "link", "--project", PROJECT).returncode:
        sys.exit("The project wasn't linked.")
    print("3/4 Sending the settings to Vercel")
    send_settings({name: saved[name] for name in SETTINGS} | {"DATABASE_URL": address})
    print("4/4 Pushing the code and deploying it")
    deploy()
    print("Done. It is online.")


if __name__ == "__main__":
    main()
