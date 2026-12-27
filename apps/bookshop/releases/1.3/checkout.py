"""What a customer sees after buying."""

from books import DISCOUNT_CODE


def thank_you() -> str:
    return f"""<p>Your order is on its way. This is a demo, so nothing was really bought.</p>
<p>Your code for 10% off the next order: {DISCOUNT_CODE}</p>"""
