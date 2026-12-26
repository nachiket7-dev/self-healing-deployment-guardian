"""The page of one book."""


def book_page(book: dict) -> str:
    subtitle = book["subtitle"].strip()
    return f"""<p><em>{subtitle}</em></p>
<p>by {book["author"]}</p>
<p>{book["price"]} euro</p>
<form method="post" action="../checkout"><button>Buy this book</button></form>
<p><a href="../books">All books</a></p>"""
