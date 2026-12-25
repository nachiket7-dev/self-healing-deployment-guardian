"""A small service that does real work, so that when it is slow it is really slow.

It checks an order: is any line in it twice, and what does it cost? Nothing here is an injected fault. The
two things that go wrong are ordinary mistakes: a check that gets slower with the square of the order, and a
release that starts with an empty cache. One request is worked on at a time, so when more arrive than it can
answer they queue, wait and time out, like in any overloaded service.
"""

from __future__ import annotations

import hashlib
import random
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI

ORDER_LINES = 2500
PRICE_ROUNDS = 400_000  # how much work one price is: about 35 ms on the computer that made the recordings


def order(rid: int) -> list[int]:
    """The lines of order number `rid`. The same number is always the same order."""
    return random.Random(rid).sample(range(1_000_000), ORDER_LINES)


def has_repeat_quick(lines: list[int]) -> bool:
    return len(set(lines)) < len(lines)


def has_repeat_slow(lines: list[int]) -> bool:
    """Gives the same answers, so tests pass. But it compares every line with all the lines before it."""
    seen: list[int] = []
    for line in lines:
        if line in seen:
            return True
        seen.append(line)
    return False


def work_out_price(product: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", b"price", str(product).encode(), PRICE_ROUNDS).hex()


def create_service(*, slow_check: bool = False, products: int = 0, warm: bool = False) -> FastAPI:
    """`products` is how many prices there are to work out and keep. `warm` works them all out first."""
    app = FastAPI(title="order check")
    has_repeat = has_repeat_slow if slow_check else has_repeat_quick
    prices: dict[int, str] = {}
    if warm:
        with ThreadPoolExecutor() as pool:
            prices.update(enumerate(pool.map(work_out_price, range(products))))

    @app.get("/work")
    async def work(rid: int = 0):
        lines = order(rid)
        answer: dict[str, object] = {"repeat": has_repeat(lines)}
        if products:
            product = lines[0] % products
            if product not in prices:
                prices[product] = work_out_price(product)
            answer["price"] = prices[product]
        return answer

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    return app
