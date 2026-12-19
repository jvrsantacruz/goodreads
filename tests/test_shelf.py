from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from hamcrest import assert_that, contains_exactly, equal_to

import goodreads
from goodreads import (
    Book,
    ShelfError,
    get_previous_list,
    get_widget,
    to_book,
)

# A widget answer as Goodreads serves it: HTML inside a JavaScript string.
WIDGET = r"""  var widget_code = '  <div class=\"gr_custom_container_7\">\n    <h2 class=\"gr_custom_header_7\">\n    <a href=\"https://www.goodreads.com/review/list/1-x?shelf=to-read&amp;utm_medium=api\">shelf<\/a>\n    <\/h2>\n      <div class=\"gr_custom_each_container_7\">\n          <div class=\"gr_custom_book_container_7\">\n            <a href=\"https://www.goodreads.com/review/show/11?utm_medium=api&amp;utm_source=custom_widget\"><img alt=\"x\" src=\"https://i.gr-assets.com/images/S/compressed.photo.goodreads.com/books/1612784168l/1136437._SY75_.jpg\" /><\/a>\n          <\/div>\n          <div class=\"gr_custom_title_7\">\n            <a href=\"https://www.goodreads.com/review/show/11?utm_medium=api&amp;utm_source=custom_widget\">Don\'t Panic<\/a>\n          <\/div>\n          <div class=\"gr_custom_author_7\">\n            by <a href=\"https://www.goodreads.com/author/show/2.B\">Belén Gopegui<\/a>\n          <\/div>\n      <\/div>\n      <div class=\"gr_custom_each_container_7\">\n          <div class=\"gr_custom_book_container_7\">\n            <a href=\"https://www.goodreads.com/review/show/12\"><img src=\"https://s.gr-assets.com/assets/nophoto/book/50x75-1b9.png\" /><\/a>\n          <\/div>\n          <div class=\"gr_custom_title_7\"><a href=\"https://www.goodreads.com/review/show/12\">El deseo<\/a><\/div>\n          <div class=\"gr_custom_author_7\">by <a href=\"#\">A<\/a><\/div>\n      <\/div>\n  <\/div>\n'
  var widget_div = document.getElementById('gr_custom_widget_7')"""


class Answer:
    content = WIDGET.encode()


@pytest.fixture
def widget(monkeypatch):
    monkeypatch.setattr(goodreads, "get", lambda url, **params: Answer())


@pytest.mark.usefixtures("widget")
def test_the_widget_gives_title_author_review_and_cover_book_id():
    entries = get_widget("1", "to-read", "date_added", "d")

    assert_that(
        entries,
        contains_exactly(
            equal_to({"title": "Don't Panic", "url": "https://www.goodreads.com/review/show/11", "author": "Belén Gopegui", "book_id": "1136437"}),
            equal_to({"title": "El deseo", "url": "https://www.goodreads.com/review/show/12", "author": "A", "book_id": None}),
        ),
    )


@pytest.mark.usefixtures("widget")
def test_a_widget_of_another_shelf_fails():
    with pytest.raises(ShelfError):
        get_widget("1", "read", "date_added", "d")


def test_a_known_book_keeps_its_full_title_and_fields():
    known = Book("Manía (Spanish Edition)", "u", "9", "d", 300, "L", "1", datetime(2020, 1, 1, tzinfo=UTC), 4.0, 2000)

    book = to_book({"title": "Manía", "url": "u", "author": "L", "book_id": "9"}, known)

    assert_that(book, equal_to(known))


def test_the_previous_list_gives_each_name_its_date_in_order(tmp_path):
    path = tmp_path / "list.md"
    path.write_text("Leidos 2 libros (x)\n\n- [[2026-09-21]] ᐧ [[libros/B|B]]\n- [[2026-08-30]] ᐧ [[libros/A|A]]\n")

    assert_that(list(get_previous_list(path).items()), contains_exactly(("B", datetime(2026, 9, 21)), ("A", datetime(2026, 8, 30))))


# A book page's own data, cut to the keys read.
BOOK_PAGE = """<script id="__NEXT_DATA__" type="application/json">{"props": {"pageProps": {"apolloState": {
"Book:kca://book/1": {"legacyId": 4671, "title": "The Great Gatsby", "work": {"__ref": "Work:kca://work/1"},
  "details": {"isbn": null, "isbn13": "9780743273565", "numPages": 180}},
"Work:kca://work/1": {"details": {"publicationTime": -1411488000000}}}}}}</script>"""


def test_a_book_page_gives_isbn_pages_and_first_year():
    assert_that(goodreads.parse_book_page(BOOK_PAGE, "4671"), equal_to({"isbn": "9780743273565", "pages": 180, "year": 1925}))


def test_a_challenged_book_page_gives_nothing():
    assert_that(goodreads.parse_book_page("<html></html>", "4671"), equal_to({}))


def test_details_fill_only_what_the_book_lacks():
    book = Book("T", "u", "1", "d", 300, "A", None, datetime(2020, 1, 1, tzinfo=UTC), None, None)

    filled = goodreads.fill(book, {"isbn": "123", "pages": 1, "year": None})

    assert_that((filled.isbn, filled.pages, filled.year), equal_to(("123", 300, None)))


def challenged(url, **params):
    """The profile as Goodreads serves it to a script since 2026-12: a challenge, no body."""
    return SimpleNamespace(status_code=202, headers={"x-amzn-waf-action": "challenge"}, text="")


def test_a_challenged_profile_has_no_count(monkeypatch):
    monkeypatch.setattr(goodreads, "get", challenged)
    assert goodreads.get_shelf_size("1", "to-read") is None


def test_following_takes_the_widget_books_when_the_profile_is_challenged(monkeypatch):
    monkeypatch.setattr(goodreads, "get_shelf_size", lambda user, shelf: None)
    monkeypatch.setattr(goodreads, "get", lambda url, **params: Answer())
    # The second widget book has no cover, so no ID: it would be searched for.
    monkeypatch.setattr(goodreads, "search_book_id", lambda title, author: None)
    books = goodreads.get_shelf("https://www.goodreads.com/review/list/1?shelf=to-read", {}, counted=False)
    assert_that(sorted(book.title for book in books), contains_exactly("Don't Panic", "El deseo"))


def test_a_render_fails_when_the_profile_is_challenged(monkeypatch):
    monkeypatch.setattr(goodreads, "get_shelf_size", lambda user, shelf: None)
    monkeypatch.setattr(goodreads, "get", lambda url, **params: Answer())
    with pytest.raises(ShelfError):
        goodreads.get_shelf("https://www.goodreads.com/review/list/1?shelf=to-read", {})


def a_book(title, author, review):
    return Book(title=title, url=f"https://www.goodreads.com/review/show/{review}", book_id=None,
                description=None, pages=None, author=author, isbn=None,
                read_date=datetime(2026, 1, 1, tzinfo=UTC), rating=None, year=None)


def test_a_render_keeps_the_books_the_widget_missed_when_uncounted(monkeypatch):
    monkeypatch.setattr(goodreads, "get_shelf_size", lambda user, shelf: None)
    monkeypatch.setattr(goodreads, "get", lambda url, **params: Answer())
    monkeypatch.setattr(goodreads, "search_book_id", lambda title, author: None)
    lost = a_book("Pedro Páramo", "Juan Rulfo", 99)
    books = goodreads.get_shelf("https://www.goodreads.com/review/list/1?shelf=to-read", {}, counted=False, last=[lost])
    assert_that(sorted(book.title for book in books), contains_exactly("Don't Panic", "El deseo", "Pedro Páramo"))


def test_a_book_the_widget_shows_is_not_kept_twice(monkeypatch):
    monkeypatch.setattr(goodreads, "get_shelf_size", lambda user, shelf: None)
    monkeypatch.setattr(goodreads, "get", lambda url, **params: Answer())
    monkeypatch.setattr(goodreads, "search_book_id", lambda title, author: None)
    shown = a_book("Don't Panic", "Belén Gopegui", 11)
    books = goodreads.get_shelf("https://www.goodreads.com/review/list/1?shelf=to-read", {}, counted=False, last=[shown])
    assert_that([book.title for book in books].count("Don't Panic"), equal_to(1))


def test_a_counted_shelf_keeps_nothing_from_before(monkeypatch):
    monkeypatch.setattr(goodreads, "get_shelf_size", lambda user, shelf: 2)
    monkeypatch.setattr(goodreads, "get", lambda url, **params: Answer())
    monkeypatch.setattr(goodreads, "search_book_id", lambda title, author: None)
    gone = a_book("Pedro Páramo", "Juan Rulfo", 99)
    books = goodreads.get_shelf("https://www.goodreads.com/review/list/1?shelf=to-read", {}, last=[gone])
    assert_that(sorted(book.title for book in books), contains_exactly("Don't Panic", "El deseo"))

