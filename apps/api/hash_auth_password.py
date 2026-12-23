from getpass import getpass

from app.auth import hash_password


def main() -> None:
    password = getpass("New Reconra operator password (minimum 12 characters): ")
    if len(password) < 12:
        raise SystemExit("Password must be at least 12 characters.")
    print(hash_password(password))


if __name__ == "__main__":
    main()
