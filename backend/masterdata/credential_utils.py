"""
Utility for robustly reading, updating, and formatting backend/initial_credentials.txt.
Avoids fragile multiline regex replacements by parsing the structured file line-by-line.
"""

import os
from pathlib import Path
from typing import Dict, Optional


def get_credentials_file_path() -> Path:
    return Path(__file__).resolve().parent.parent / 'initial_credentials.txt'


def read_credentials_file(file_path: Optional[Path] = None) -> Dict[str, str]:
    """
    Parses initial_credentials.txt and returns a dictionary of {username: temp_password}.
    """
    path = file_path or get_credentials_file_path()
    creds = {}
    if not path.exists():
        return creds

    current_user = None
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            stripped = line.strip()
            if stripped.startswith('Username:'):
                parts = stripped.split(':', 1)
                current_user = parts[1].strip()
            elif stripped.startswith('Temporary Password:') and current_user:
                parts = stripped.split(':', 1)
                creds[current_user] = parts[1].strip()
                current_user = None

    return creds


def update_credentials_file(updates: Dict[str, str], file_path: Optional[Path] = None) -> bool:
    """
    Updates temporary passwords for given usernames in initial_credentials.txt line-by-line.
    `updates` is a dict of {username: new_temp_password}.
    Preserves all file headers, spacing, comments, and structure.
    """
    path = file_path or get_credentials_file_path()
    if not path.exists():
        return False

    with open(path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    modified_lines = []
    current_user = None
    updated_users = set()

    for line in lines:
        stripped = line.strip()
        if stripped.startswith('Username:'):
            parts = stripped.split(':', 1)
            current_user = parts[1].strip()
            modified_lines.append(line)
        elif stripped.startswith('Temporary Password:') and current_user in updates:
            indent = line[:line.find('Temporary Password:')]
            modified_lines.append(f"{indent}Temporary Password: {updates[current_user]}\n")
            updated_users.add(current_user)
            current_user = None
        else:
            if stripped.startswith('--------------------') or stripped.startswith('['):
                current_user = None
            modified_lines.append(line)

    with open(path, 'w', encoding='utf-8') as f:
        f.writelines(modified_lines)

    return len(updated_users) == len(updates)
