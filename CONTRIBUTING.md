# Contributing

Thank you. This is for people and for coding agents. Saying what is unclear, or repeating a problem somebody reported,
helps too.

- [Tell us something](#tell-us-something)
- [Get ready](#get-ready)
- [Make a change](#make-a-change)
- [Hand over, take over](#hand-over-take-over)
- [Licence](#licence)

**Never** add a real statement, export, name or key, also not in an issue or a picture. `sample_data` fills an app with
a made-up person.

## Tell us something

A bug, an idea or a question is an [issue](https://github.com/sahaavi/moneylamp/issues/new/choose). A security problem is
[not](SECURITY.md). Look for the same one first, also in the closed ones.

For anything bigger than a small fix, wait until the issue has the label `ready`, so nobody builds something that will not
fit.

## Get ready

1. Read [AGENTS.md](AGENTS.md): the rules the product keeps and the commands.
2. Start the test database (the command is there), then `uv sync` and `npm --prefix web ci`.

To see your change in the browser, start the app on port 8080 and run `npm --prefix web run dev`.

Do you also use Moneylamp yourself? Then give the copy you work on
[its own name](docs/install.md#a-second-copy-on-one-computer) first, or both share your real data. With its port 8090, run
`APP_ADDRESS=http://127.0.0.1:8090 npm --prefix web run dev`.

## Make a change

One problem, one branch, one pull request. The maintainer merges.

**A small fix**, such as a wording or a few clear lines: a branch, the change, a pull request. That is all.

**Anything bigger:**

1. **Take the issue.** The name of the branch is the claim. Is the push refused? Then somebody has it: take another one. From
   a fork, write "I take this" in the issue instead.
   ```bash
   git fetch && git switch -c issue-12 origin/main && git commit --allow-empty -m "chore: take issue 12" && git push -u origin issue-12
   ```
2. **Open a draft** with `gh pr create --draft`. Its text is `.github/pull_request_template.md`, filled in, with a short plan
   under "Where it stands".
3. **Test first:** see it fail, then make it pass. While you work, run only the tests of what you change.
4. **Push what works, as soon as it works.** Everything becomes one commit in the end.
5. **Change what belongs to it:**
   - an agent tool: `tests/agent_set/cases.py`
   - who gets in, or what an agent can reach: `SECURITY.md`
   - backups, `compose.yaml` or `docker/`: `docs/install.md`
   - a page: `web/e2e`, and for the first page also `docs/pictures`
   - what the app holds: `ARCHITECTURE.md`
6. **At the end,** read your whole diff once and take out what the issue does not need. Then run `scripts/check`, and
   `scripts/journeys` when a page changed.
7. **Money, sign-in, the database or privacy?** Then somebody who did not write it looks at it: a person, or one agent with
   a fresh start.
8. **Finish:** the title becomes the commit and the release note, so `fix: ...` or `feat: ...` in words a user understands.
   Add a picture when a page changed. Then `gh pr ready`.

Found something else? Unless it is in your way, it is a new issue. Several agents at once: one folder each
(`git worktree add`), and never two on database migrations, on `ledger.py` or on the same page.

## Hand over, take over

Work can stop without a warning, and whoever goes on sees only what is on GitHub. The commits say what is done. "Where it
stands" says what is next and what did not work. Update it when the plan changes and when you stop.

A draft without a push for a day may be taken over: `gh pr checkout NUMBER`. Sooner only when you know that its session is
over. Go on from what is there. Files that were not committed: read them, then push them.

## Licence

What you contribute stays yours. By contributing you agree that:
- you wrote it yourself, or may pass it on;
- it is published under the [AGPL-3.0](LICENSE);
- the owner of this project, [sahaavi](https://github.com/sahaavi), may also publish it under other licences. Without
  this, a later change of licence would need a yes from everybody who ever helped. What is already published under the
  AGPL-3.0 stays available under it.
