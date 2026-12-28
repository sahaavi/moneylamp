# Decisions

What was decided, and why, so that nobody has to ask again. Add a row in the pull request that brings the decision in. To
change one, ask the maintainer, then change its row and say what is different now.

What concerns one issue only stays in that issue.

## The app

| Decision | Why | Since |
|---|---|---|
| One private book per person. Nobody sees another person's accounts, partners included | Sharing a cost must not mean showing what you have | 0.1.0 |
| Sharing is optional, and a group is one more account in each member's book | Most people start alone. The same rules then hold for both | 0.1.0 |
| An agent records clear rows at once. Unclear ones wait | Approving every row is as slow as typing it. Everything can be undone | 0.1.0 |
| Agents get few tools, with names and not ids, and errors that say how to fix the row | An agent could not use the many exact tools of an earlier design | 0.1.0 |
| No bank connection, no price or rate lookups | The app makes no call to the internet, so figures stay where they are | 0.1.0 |
| An investment is worth what you say it is | Follows from the row above | 0.1.0 |
| One plan with an amount a month. No closing of months, no leftovers | Plain enough to keep using | 0.1.0 |
| No mail. A lost password is a command on the computer | Nothing to set up, and nothing that can fail unseen | 0.1.0 |
| The app stays small: `tests/test_limits.py` | An earlier version grew until every fix was slow | 0.1.0 |
| AGPL-3.0, and contributors allow other licences too | Changed versions stay open. A later change of licence stays possible | 0.1.0 |

## How we work

| Decision | Why | Since |
|---|---|---|
| Bugs, ideas and plans are issues, and milestones are the plan. No roadmap file | One place, that everybody can see | 2026-12-27 |
| Work in progress and handovers are in the draft pull request, not in a local file | Another agent, folder or computer cannot see a local file | 2026-12-27 |
| Release notes are on the GitHub release. No changelog file | The pull requests already say it. A second list would fall behind | 2026-12-27 |
| People get the branch `release`, not `main` | `git pull` must never bring something unfinished to real money | 2026-12-27 |
| Questions are issues. No discussions yet | One inbox is enough for one maintainer | 2026-12-27 |
| A new script, check or rule only for what does serious harm, or went wrong more than once | Each one must be read and kept working. The first version of this way to work had too many | 2026-12-28 |
| Agents work with the maintainer's account, and ask before they merge | Simple to run. The rules in [maintaining](maintaining.md#who-may-do-what) hold them back, not GitHub | 2026-12-27 |
