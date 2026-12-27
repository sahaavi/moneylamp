<p align="center"><img src="docs/pictures/home.webp" alt="Home on a computer and on a phone" width="860"></p>

# Moneylamp

**See where your money goes. Your agent does the logging.**

Tell Claude, Codex or another AI agent what you spent, or hand it a statement. It writes everything down.
You open Moneylamp to look. It runs on your own computer, and your figures stay there.

| | |
|---|---|
| **Log by talking** | "Coffee 4.50 on my Visa." "Here is my November statement." Clear rows are recorded, unclear ones wait for you, and everything can be undone. |
| **See it at a glance** | Net worth, what you spent and where, your bills, what is unusual, and what your investments grew. |
| **Plan a little** | One amount a month for the categories you care about, and a budget for a trip. |
| **Split when you want to** | Start a group with a partner or roommates. They see the shared expenses, never your accounts. |

Any home currency. Accounts in other currencies too. Works by hand as well, without an agent.

## Install

You need [Docker](https://docs.docker.com/get-started/get-docker/).

```bash
git clone https://github.com/sahaavi/moneylamp && cd moneylamp
```
```bash
docker compose up -d
```

Open **http://localhost:8080** and make your account. Three short steps, no email needed.

Want to look around first? Fill the empty app with a made-up person, and sign in with what it prints:

```bash
docker compose exec app python manage.py sample_data
```

`docker compose down -v` throws everything away again.

## Connect your agent

In Moneylamp, open **Settings → AI agents → Connect an agent** and pick yours. It shows one thing to paste.
Then open a new chat and say what happened:

> I paid 86.40 at Oak Street Grocer with my Visa.
>
> Log this statement. *(attach the PDF or CSV)*
>
> Rent was 1,800. I paid, split it with Sam and Alex.
>
> What did I spend on eating out this month?

You choose what each agent may do: **Record and show me**, **Ask me first**, or **Read only**.

Good to know: Moneylamp sends your data nowhere. But an agent such as Claude or Codex works in its maker's
cloud, so its maker sees the statement you give it and the figures it asks for.

## Look after it

| | |
|---|---|
| **Use it on your phone** | [A private network or your own address](docs/install.md#on-your-phone-and-other-devices) |
| **Update** | `git pull && docker compose up -d --build`. It saves everything first. |
| **Backups** | Made every day. [Keep a copy elsewhere, and put one back](docs/install.md#backups) |
| **Locked out** | `docker compose exec app python manage.py new_password you@example.com` |

## What it does not do

It does not connect to your bank, move money, trade, or look up prices. An investment is worth what you, or the
statement you give your agent, say it is.

## Take part

[What is next](ROADMAP.md) · [How it is built](ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Report a security problem](SECURITY.md)

Licence: [AGPL-3.0](LICENSE). Use it, change it and share it. If you offer a changed version to others over a
network, share your changes too.
