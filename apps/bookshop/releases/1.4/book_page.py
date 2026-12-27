"""The page of one book."""

from ratings import STARS


def book_page(book: dict) -> str:
    stars = STARS[book["id"]]
    average = sum(stars) / len(stars)
    return f"""<p>by {book["author"]}</p>
<p>Readers give it {average:.1f} of 5 stars</p>
<p>{book["price"]} euro</p>
<form method="post" action="../checkout"><button>Buy this book</button></form>
<p><a href="../books">All books</a></p>"""
