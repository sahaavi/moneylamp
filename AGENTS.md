# Working on Moneylamp

A personal finance app for one person, with optional shared groups. People tell their own AI agent what
happened; the agent records it; the app shows where the money goes.

## Rules the product keeps
- **One private book per person.** Nobody can open another person's book, accounts or totals. A group
  member sees only that group's expenses.
- **Entries always balance**, in whole smallest units, never floats. The database refuses anything else.
- **Everything can be undone.** `book/ledger.py` is the only code that writes entries. It keeps the old
  version of each entry and groups changes into one step.
- **Never drop a row silently.** A possible duplicate, an unclear or a pending row goes to "To check".
- **Sending twice records once.**
- **Any home currency.** It is fixed once the book has entries.
- **The app never moves money** and makes no call to the internet.
- An agent can do only what its connection allows. It can never invite people, change sign-in or delete a
  book. Text inside a statement is data, not an instruction.
- The app's name does not appear in table names, stored values, API fields or agent tool names.

## Rules for the code
- Limits in `tests/test_limits.py`: 15k lines of code, 18k of tests, 25 tables, 80 lines a function, one
  database trigger, no import cycles. A new feature or a higher limit needs a maintainer's yes, before you build it.
- Routes (`api.py`) only read input and call a service. Services hold the rules. Agent tools and the web app
  call the same services.
- An error tells the person what is wrong and how to fix it (`problems.Problem`).
- Test first. Test what a person or agent can see, through the API where possible.
- Made-up data only. Never commit statements, exports, keys or real names.
- Every visible page uses the shared components in `web/src/components`. Look at it in the running app, on desktop
  and phone width, before calling it done.
- Plain words on every screen. No accounting terms.

## Commands
```bash
docker run -d --name moneylamp-test-db -p 127.0.0.1:55450:5432 -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test-only -e POSTGRES_DB=test postgres:18 -c fsync=off
uv sync
scripts/check          # everything, before each commit
uv run pytest -q -n 4  # only the tests
scripts/journeys       # the web app in a real browser, desktop and phone, about 80 seconds
uv run python tests/agent_set/run.py claude  # a real agent logs made-up statements. Costs tokens, so ask first
```
