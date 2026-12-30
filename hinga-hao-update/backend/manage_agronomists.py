"""Add, list or remove agronomist accounts. Run from the backend folder:

    python manage_agronomists.py add 0788123456 "Full Name"
    python manage_agronomists.py list
    python manage_agronomists.py remove 0788123456

The agronomist then logs in like anyone else, with an SMS code.
"""
import sys

from dotenv import load_dotenv

load_dotenv()  # so DB_PATH from .env is respected

import store  # noqa: E402
from notify import PHONE_RE, normalize_phone  # noqa: E402


def main(args: list[str]) -> int:
    store.init_db()
    if args == ["list"]:
        for a in store.list_agronomists():
            print(f"{a['phone']}  {a['name']}")
        return 0
    if len(args) >= 2 and args[0] in ("add", "remove"):
        phone = normalize_phone(args[1])
        if not PHONE_RE.match(phone):
            print("Phone must be a Rwandan mobile number like 0788123456")
            return 1
        if args[0] == "add" and len(args) == 3 and args[2].strip():
            store.add_agronomist(phone, args[2].strip())
            print(f"Added {args[2].strip()} ({phone})")
            return 0
        if args[0] == "remove" and len(args) == 2:
            print("Removed" if store.remove_agronomist(phone) else "No agronomist with that number")
            return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
