"""Sells tickets."""

from db import film, sell


def buy(film_id: int, seats: int) -> str:
    chosen = film(film_id)
    total = seats * chosen["price"]
    order = sell(film_id, seats)
    return f"<p>Order {order}: {seats} seats for {chosen['title']}, {total:.2f} euro</p>"
