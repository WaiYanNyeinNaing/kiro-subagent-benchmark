from app.users import register_user, display_name


def test_register_user_normalizes_email():
    assert register_user(" A@B.com ", "ann")["email"] == "a@b.com"


def test_display_name():
    assert display_name({"name": "ann lee"}) == "Ann Lee"
