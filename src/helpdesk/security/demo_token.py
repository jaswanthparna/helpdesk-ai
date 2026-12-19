from getpass import getpass

from .authentication import authenticate_employee
from .tokens import create_access_token, verify_access_token


def main() -> None:

    employee_id = input("Employee ID: ")
    password = getpass("Password: ")

    user = authenticate_employee(
        employee_id,
        password,
    )

    if user is None:
        print("Invalid employee ID or password.")
        return

    token = create_access_token(user)

    print("\nLogin successful!")
    print("Access token generated successfully.")

    claims = verify_access_token(token)

    print("Token verification successful!")
    print(f"Authenticated employee: {claims['sub']}")
    print(f"Token type: {claims['type']}")
    print(f"Issuer: {claims['iss']}")
    print(f"Audience: {claims['aud']}")


if __name__ == "__main__":
    main()