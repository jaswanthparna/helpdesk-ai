import os

from getpass import getpass

from src.helpdesk.agent.model import (
    create_chat_model,
)


def main() -> None:

    if not os.getenv("GOOGLE_API_KEY"):

        os.environ["GOOGLE_API_KEY"] = getpass(
            "Google Gemini API key: "
        )

    model = create_chat_model()

    response = model.invoke(
        "Reply with exactly: GEMINI_READY"
    )

    print(response.text)


if __name__ == "__main__":
    main()