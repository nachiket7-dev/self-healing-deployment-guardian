"""The page of one book."""


def book_page(book: dict) -> str:
    return f"""<p>by {book["author"]}</p>
<p>{book["price"]} euro</p>
<form method="post" action="../checkout"><button>Buy this book</button></form>
<p><a href="../books">All books</a></p>"""
