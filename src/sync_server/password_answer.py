import secrets
import string
from dataclasses import dataclass

from sync_server.password_strength import PasswordStrength

LETTERS = string.ascii_letters + string.digits + "-_!"
PASSWORD_CHARACTERS = 22


@dataclass(frozen=True)
class PasswordAnswer:
    """A password an admin's reset made for a member, to pass on to them."""

    password: str

    @classmethod
    def generated(cls, email: str) -> "PasswordAnswer":
        """A new random password that does not hold the name of the member's email, drawn again until it does not."""
        password = "".join(secrets.choice(LETTERS) for _ in range(PASSWORD_CHARACTERS))
        return cls(password) if not PasswordStrength.holds_name(password, email) else cls.generated(email)
