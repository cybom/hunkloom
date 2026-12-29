"""A fictional booking service. No repository or credentials needed."""

from textwrap import dedent

from .source import Workspace, make_source

QUERY = (
    "Review the cancellation cutoff. Can a ticket be refunded exactly 24 hours before departure?"
)


def demo() -> Workspace:
    files = {}

    def add(name: str, body: str, before: str = "") -> None:
        text = dedent(body).strip() + "\n"
        original = dedent(before).strip() + "\n" if before else text
        files[name] = make_source(name, text, original)

    add(
        "booking/window.py",
        """
        from datetime import datetime, timedelta
        from booking.clock import utc

        NOTICE = timedelta(hours=24)


        def can_cancel(departure: datetime, requested: datetime) -> bool:
            remaining = utc(departure) - utc(requested)
            return remaining > NOTICE


        def cutoff(departure: datetime) -> datetime:
            return utc(departure) - NOTICE
    """,
        """
        from datetime import datetime, timedelta
        from booking.clock import utc

        NOTICE = timedelta(days=1)


        def can_cancel(departure: datetime, requested: datetime) -> bool:
            remaining = departure - requested
            return remaining >= NOTICE


        def cutoff(departure: datetime) -> datetime:
            return departure - NOTICE
    """,
    )
    add(
        "booking/clock.py",
        """
        from datetime import datetime, timezone
        from zoneinfo import ZoneInfo


        def utc(when: datetime) -> datetime:
            if when.tzinfo is None or when.utcoffset() is None:
                raise ValueError("Expected a timezone-aware timestamp")
            return when.astimezone(timezone.utc)


        def display(when: datetime, zone: str) -> str:
            return when.astimezone(ZoneInfo(zone)).isoformat()
    """,
    )
    add(
        "booking/refunds.py",
        """
        from booking.window import can_cancel
        from booking.ledger import refund_once


        def refund_ticket(ticket, requested, ledger):
            if not ticket.paid:
                return {"status": "rejected", "reason": "not-paid"}
            if not can_cancel(ticket.departure, requested):
                return {"status": "rejected", "reason": "cutoff"}
            receipt = refund_once(ledger, ticket.reference, ticket.price)
            return {"status": "accepted", "receipt": receipt}
    """,
    )
    add(
        "booking/ledger.py",
        """
        from decimal import Decimal


        def refund_once(ledger, reference: str, amount: Decimal):
            with ledger.transaction():
                record = ledger.lookup(reference)
                if record:
                    return record
                if amount <= 0:
                    raise ValueError("Expected a positive amount")
                return ledger.credit(reference, amount)


        def receipts(ledger, start, end):
            return sorted(ledger.between(start, end), key=lambda row: row.time)
    """,
    )
    add(
        "api/tickets.py",
        """
        from booking.refunds import refund_ticket
        from booking.window import cutoff
        from booking.clock import display


        def view(ticket, zone):
            return {
                "reference": ticket.reference,
                "cancel_until": display(cutoff(ticket.departure), zone),
                "timezone": zone,
            }


        def cancel(store, reference, requested):
            ticket = store.lookup(reference)
            return refund_ticket(ticket, requested, store.ledger)
    """,
    )
    add(
        "tests/test_window.py",
        """
        from datetime import datetime, timedelta, timezone
        from booking.window import can_cancel, cutoff

        LEAVES = datetime(2027, 3, 28, 9, 0, tzinfo=timezone.utc)


        def test_exact_boundary_is_inclusive():
            assert can_cancel(LEAVES, cutoff(LEAVES))


        def test_one_second_late():
            assert not can_cancel(LEAVES, cutoff(LEAVES) + timedelta(seconds=1))
    """,
    )
    add(
        "tests/test_refunds.py",
        """
        from booking.refunds import refund_ticket


        def test_unpaid_is_never_refunded(ticket, ledger, now):
            ticket.paid = False
            result = refund_ticket(ticket, now, ledger)
            assert result["reason"] == "not-paid"


        def test_repeated_cancellation_returns_same_receipt(ticket, ledger, now):
            first = refund_ticket(ticket, now, ledger)
            second = refund_ticket(ticket, now, ledger)
            assert first["receipt"] == second["receipt"]
    """,
    )
    add(
        "docs/policy.md",
        """
        # Passenger cancellation policy

        A paid ticket can be refunded up to and including exactly 24 hours before
        departure. Use elapsed time, even across a change of local daylight saving
        rules. The cutoff shown in the application uses the passenger's time zone.

        ## Exceptions

        A cancelled train always qualifies for a refund.
    """,
    )
    add(
        "tests/test_clock.py",
        """
        from datetime import datetime, timezone
        from booking.clock import display, utc


        def test_display_roundtrip():
            time = datetime(2027, 6, 1, tzinfo=timezone.utc)
            assert utc(datetime.fromisoformat(display(time, "Asia/Shanghai"))) == time


        def test_naive_rejected():
            try:
                utc(datetime(2027, 6, 1))
            except ValueError:
                return
            raise AssertionError("naive time was accepted")
    """,
    )
    add("docs/setup.md", "# Install the development tools\n\nUse Python 3.12.")
    return Workspace(files, "d2ad981")


def sample():
    from .pack import build

    return build(demo(), QUERY, 770)
