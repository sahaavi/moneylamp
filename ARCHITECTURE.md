# How it is built

One Django process, one PostgreSQL database, and one React app that the same process serves.

| Folder | What it holds |
|---|---|
| `src/moneylamp/people` | Sign-in (django-allauth), the first sign-up, invite links |
| `src/moneylamp/book` | Everything about money. `ledger.py` writes, `api.py` answers the web app |
| `src/moneylamp/agents` | What AI agents use: `tools.py` (what they can do), `mcp.py` (how they ask), `connections.py` (who may) |
| `src/moneylamp/backup.py` | The daily file with everything, and putting it back |
| `web/src/pages`, `components` | One file per page, and the shared parts they are made of |
| `tests`, `web/e2e` | What a person or an agent can see, and whole journeys in a browser |

```
you ── web app ──────┐
                     ├── services in book/ ── ledger.py ── PostgreSQL
your agent ── /mcp ──┘
```

Both sides call the same services, so an agent can never get around a rule that holds for you.

## An entry
An entry is one thing that happened. Its **postings** are the sides: a lunch is `-12.50` on the card and `+12.50` in
"Eating out". The sides of an entry always add up to zero in the home currency. One database trigger guards this, and
that nothing points into another person's book. Balances and spending are sums over postings, so they cannot disagree.

Amounts are whole numbers of the smallest unit: cents, yen, fils.

## Writing and undo
`ledger.commit()` is the only way to write entries. It locks the book, writes one **action** and one **version** per
entry (before and after), and `ledger.undo()` puts the before state back. A deleted entry keeps its versions but has no
postings, so no total can count it. The action also keeps the rows it took away from "To check", and remembers which
ones it put there. Undo puts the first back and takes the second away. What was answered or recorded since stays as it
is.

## A statement
`batches.py` reads all rows or none. A row it has seen before is skipped, the other side of a transfer is matched, and a
row that is unclear waits under "To check" with a question. Clear rows are one action, so one undo takes them all back.

## A balance that somebody gave
"The fund was worth 15,020 on November 30" is a correction that remembers the figure (`stated`). When something older is
recorded later, `stated.py` works the correction out again, so that day stays as it was given. A starting balance works
the same way. The first value of an investment is its start too, unless a deposit came before it: then it started with
nothing, and the rest is growth or loss. `stated.py` decides this when something changes and keeps it on the entry
(`starts`). The pages only read it, so another kind of account changes no day that was. A balance for a past day has all
of that day in it. So each entry also keeps the day it was recorded (`recorded_on`), and another time zone changes no
figure.

## Groups
A group is one more account in each member's own book. Its balance is what the group owes you. Rent of 1,800 that you
paid for three is `-1,800` Chequing, `+600` Rent and `+1,200` Flat. The other two get a copy in their own books. The entry
of the person who wrote it is the original (`copies.py`). What only you can know, such as which account you paid back
from, is asked under "To check" (`questions.py`).

## Agents
An agent gets a key for one book, with one of three modes. `/mcp` speaks the Model Context Protocol over HTTP. The tools
take names, not ids, and answer a mistake with how to fix it. The whole list stays under 12,000 characters, because an
agent reads it in every chat.
