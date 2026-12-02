"""Stop Hosting, and what Saga Management says of the host (hosting.HOST).
Host for Players starts it from the Remote seats desk
(forms/remote_seats.py)."""

from __future__ import annotations

from .. import hosting
from ..commands import Command, Confirm, Refuse, notes


def hosting_note() -> str:
    """What Saga Management says beside Stop Hosting (plain text): where
    it is hosted."""
    plan = hosting.HOST.plan
    if plan is None:
        return "End the host, and every player's connection with it."
    return (
        f"Hosted now for Remote seats, through your tunnel at {plan.public_url}. "
        "Stopping ends every player's connection."
    )


def stop_hosting() -> Command:
    """Stop Hosting, after asking: players lose what they haven't saved."""
    if not hosting.HOST.running:
        return Refuse("Stop Hosting", "The saga isn't hosted.")

    def apply() -> list[str]:
        hosting.HOST.stop()
        return notes("Stopped hosting. Every player's connection has closed.")

    return Confirm(
        "Stop hosting? Every player's connection closes at once; what they "
        "have saved is kept.",
        apply,
        yes_label="Stop Hosting",
        title="Stop Hosting",
    )
