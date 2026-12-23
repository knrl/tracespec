I need to search the orders.

## Notes
- `book.search(customer=None, status=None, first_day=None, last_day=None, page=1, page_size=20)` returns a list of orders.
- Every filter that is given has to match. The customer is the whole name; upper and lower case do not matter. Both days are included.
- Newest day first; on the same day the higher order number first.
- Pages count from 1. A page past the end is an empty list. A page below 1, or a page size outside 1 to 100, is refused with
  `ShopError("bad_page")`.
- A first day after the last day is refused with `ShopError("bad_period")`.
- The book itself does not change.
