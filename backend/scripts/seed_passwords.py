"""Helper utility to generate fresh Argon2id password hashes for FreshKart seed users.

Usage (from backend/):
    python scripts/seed_passwords.py
"""

from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()

DEMO_USERS = [
    ("ADM-01", "Demo@2026"),
    ("MGR-01", "Demo@2026"),
    ("MGR-02", "Demo@2026"),
    ("MGR-03", "Demo@2026"),
    ("DP-101", "Partner@2026"),
    ("DP-102", "Partner@2026"),
    ("DP-103", "Partner@2026"),
    ("DP-104", "Partner@2026"),
]


def main() -> None:
    print("-- Generated Argon2id hashes via pwdlib[argon2]")
    for user_id, plain in DEMO_USERS:
        digest = password_hasher.hash(plain)
        print(f"UPDATE users SET password_hash = '{digest}' WHERE id = '{user_id}';")


if __name__ == "__main__":
    main()
