#!/usr/bin/env python
"""Utilitar Django. Setările se aleg din DJANGO_SETTINGS_MODULE (mediu sau .env)."""

import os
import sys
from pathlib import Path


def main():
    from dotenv import load_dotenv

    load_dotenv(os.getenv("TASKPILOT_ENV_FILE") or Path(__file__).resolve().parent / ".env")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    from django.core.management import execute_from_command_line

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
