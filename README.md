<p align="center"><img src="docs/pictures/home.webp" alt="Home on a computer and on a phone" width="860"></p>

# Moneylamp

**See where your money goes. Your agent does the logging.**

Tell Claude Code, Codex or another agent on your computer what you spent, or hand it a statement. It writes everything down.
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

**Already have Moneylamp on this computer?** Give the second copy
[its own name](docs/install.md#a-second-copy-on-one-computer) before you start it. Otherwise both use the same data, and
deleting one deletes the other.

```bash
git clone -b release https://github.com/sahaavi/moneylamp && cd moneylamp
```
```bash
docker compose up -d
```

Open **http://localhost:8080** and make your account. Three short steps, no email needed.

Want to look around first? Fill the empty app with a made-up person, and sign in with what it prints:

```bash
docker compose exec app python manage.py sample_data
```

`docker compose down -v` deletes everything in Moneylamp again, for good.

## Connect your agent

It works with **Claude Code** and **Codex**, because they run on your computer. The Claude and ChatGPT chat apps, on the
web or on a phone, connect from the cloud and cannot reach Moneylamp.

In Moneylamp, open **Settings → AI agents → Connect an agent** and pick yours. It shows one thing to paste.
Then open a new chat and say what happened:

> I paid 86.40 at Oak Street Grocer with my Visa.
>
> Log this statement. *(attach the PDF or CSV)*
>
> Rent was 1,800. I paid, split it with Sam and Alex.
>
> What did I spend on eating out this month?

A statement can be a CSV or a PDF that you downloaded. Scanned paper is not tested.

You choose what each agent may do: **Record and show me**, **Ask me first**, or **Read only**.

Good to know: Moneylamp sends your data nowhere. But Claude Code and Codex send what they read
to their makers, so those see the statement you give them and the figures they ask for.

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

This first version is small on purpose. Ideas are welcome: open an issue.

## Take part

[How it is built](ARCHITECTURE.md) · [Contributing](CONTRIBUTING.md) · [Report a security problem](SECURITY.md)

Licence: [AGPL-3.0](LICENSE). Use it, change it and share it. If you offer a changed version to others over a
network, share your changes too.
