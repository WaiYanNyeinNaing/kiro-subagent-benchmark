from app.users import normalize_email


def invite(email: str, team: str) -> dict:
    return {"to": normalize_email(email), "team": team}


def invite_link(team: str) -> str:
    return f"https://example.com/join/{team}"
