def normalize_email(email: str) -> str:
    if not isinstance(email, str) or "@" not in email:
        raise ValueError("invalid email")
    return email.strip().lower()


def register_user(email: str, name: str) -> dict:
    return {"email": normalize_email(email), "name": name.strip()}


def display_name(user: dict) -> str:
    return user["name"].title()
