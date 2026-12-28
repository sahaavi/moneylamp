# Contributing

Thank you. This is for people and for coding agents. You can help without code too: say what is unclear, or try to
repeat a problem somebody reported.

- [Tell us something](#tell-us-something)
- [Get ready](#get-ready)
- [Make a change](#make-a-change)
- [Stop, hand over, take over](#stop-hand-over-take-over)
- [Licence](#licence)

**Never** add a real statement, export, name or key, also not in an issue or a picture. `sample_data` fills an app with
a made-up person.

## Tell us something

A bug, an idea or a question is an [issue](https://github.com/sahaavi/moneylamp/issues/new/choose). A security problem is
[not](SECURITY.md). Look for the same one first, also in the closed ones. Some things are
[not planned](README.md#what-it-does-not-do), and [the decisions](docs/decisions.md) say why.

`ready` on an issue means: clear and agreed, take it. `needs decision` waits for the maintainer. A milestone means it is
planned for that version. For anything bigger than a small fix, wait for `ready`, so nobody builds something that will not
fit.

## Get ready

1. Read [AGENTS.md](AGENTS.md): the rules the product keeps and the commands.
2. Start the test database (the command is there), then `uv sync` and `npm --prefix web ci`.
3. Run `scripts/start`. It shows what is going on, and turns on a check that keeps private data out of commits.

To see your change in the browser, start the app on port 8080 and run `npm --prefix web run dev`.

Do you also use Moneylamp yourself? Then give the copy you work on
[its own name](docs/install.md#a-second-copy-on-one-computer) first, or both share your real data. With its port 8090, run
`APP_ADDRESS=http://127.0.0.1:8090 npm --prefix web run dev`.

## Make a change

One problem, one branch, one pull request.

1. **Take the issue.** `scripts/start 12` makes the branch `issue-12` and a draft pull request, so everybody sees that it is
   taken. Somebody has it already? It says so. From a fork, write "I take this" in the issue instead. A small fix without an
   issue needs only a branch. Write your plan under "Where it stands" in the draft before you begin.
2. **Look for a clash.** `gh pr diff NUMBER --name-only` shows what another open pull request changes. Never two at the same
   time on database migrations, on `ledger.py` or on the same page. One folder for each agent: `git worktree add`.
3. **Write the test first**, see it fail, and push it (`wip: ...`). Then make it pass.
4. **Change what belongs to it.** `scripts/also-update` holds the list and says what you missed. Nothing to change there?
   Say why in a commit message: `No update: web/e2e - the page looks the same`.
5. **Commit and push after every step** that works, also when it is only half of the whole. Everything becomes one commit in
   the end. Run `scripts/check` before each commit, and `scripts/journeys` when a page changed. Only a `wip:` commit may
   fail them. What looks for private data runs by itself and always counts.
6. **Found something else?** Small and in the way: fix it here. Otherwise it is a new issue, and you go on.
7. **Let somebody look who did not write it:** a person, or one agent with a fresh start. Once, at the end.
8. **Finish the pull request.** The title is `fix: ...` or `feat: ...` in words a user understands, because it becomes the
   commit and the release note. Say what a person can do now that they could not before. Add a picture when a page changed.
   Then `gh pr ready`. The maintainer merges.

## Stop, hand over, take over

Whoever goes on after you sees only what is on GitHub. So before you stop, and after every step:

1. Commit and push, half done or not (`wip: ...`).
2. Bring "Where it stands" in the pull request up to date: what is done, what is next, and what you tried that did not work.

Work may stop without a warning. `scripts/start` shows files that were not committed, commits that were not pushed, and
drafts without a push for a day. **Such a draft may be taken over:** `scripts/start 12 --continue`. Go on from there, never
start again from zero. Less than a day? Only when you know that its session is over. In the folder where it stopped, that
also works with files that were not committed: read them first, then push them.

## Licence

What you contribute stays yours. By contributing you agree that:
- you wrote it yourself, or may pass it on;
- it is published under the [AGPL-3.0](LICENSE);
- the owner of this project, [sahaavi](https://github.com/sahaavi), may also publish it under other licences. Without
  this, a later change of licence would need a yes from everybody who ever helped. What is already published under the
  AGPL-3.0 stays available under it.
