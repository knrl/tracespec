The CSV report breaks in the spreadsheet when a product or a customer has a comma in the name.

## Notes
- Quote cells the way CSV does it, and only the cells that need it.
- Customers type in their own names. A name that starts with `=`, `+`, `-` or `@` must not run as a formula in the spreadsheet: put a `'`
  in front of it. The same goes for product names.
- Numbers stay as they are, and rows still end with a single line feed.
