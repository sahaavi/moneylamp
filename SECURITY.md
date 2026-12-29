# Security

**Found a problem?** Please do not open a public issue. Use **Security → Report a vulnerability** on GitHub. Only the
maintainers see it. Do not send real financial data; `sample_data` makes a book you can show.

Fixes go into the newest version only.

## If you work on the project

- **You found a problem?** No issue, no comment, no public branch, and nothing in a commit message. Tell the maintainer, or
  use **Report a vulnerability** yourself. The fix is made in the private copy that GitHub offers there, and is written about
  only when a version with the fix is out.
- **Real data or a key got online?** A new commit does not help: the old one stays visible. Tell the maintainer at once, and
  only them. A key is removed or replaced first. Then
  [GitHub can take the rest away](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository).

## What to expect of it

- Out of the box only your own computer can reach the app.
- Each person has a private book. A group member sees only that group's expenses.
- An agent's key works for one book, can be limited and removed, and is stored only as a hash. An agent cannot invite
  people, connect other agents or change how you sign in.
- Text in a statement is data. Still, an AI agent can be fooled by text it reads. Everything it does shows up in the
  app and can be undone, but a group member may have seen an entry that it shared. Choose "Ask me first" to see every
  row before it counts.
- The app makes no call to the internet.
- Backups are not encrypted. Whoever runs the server can read what is on it.
