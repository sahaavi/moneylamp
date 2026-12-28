# Contributing

Thank you. For anything bigger than a small fix, open an issue first, so nobody builds something that will not fit.
Some things are [not planned](README.md#what-it-does-not-do). You can help without code too: say what is unclear, or
try to repeat a problem somebody reported.

1. Read [AGENTS.md](AGENTS.md): the rules the product keeps, the limits on the code, and the commands. It is written
   for people and for coding agents.
2. Start the test database (the command is there), then `uv sync` and `npm --prefix web ci`.
3. Write the test first. Run `scripts/check` before each commit, and `scripts/journeys` when you change a page.
4. In the pull request, say what a person can do now that they could not before. Add a picture when a page changes.

To see your change in the browser, start the app on port 8080 and run `npm --prefix web run dev`.

Do you also use Moneylamp yourself? Then give the copy you work on
[its own name](docs/install.md#a-second-copy-on-one-computer) first, or both share your real data. With its port 8090, run
`APP_ADDRESS=http://127.0.0.1:8090 npm --prefix web run dev`.

**Never** add a real statement, export, name or key, also not in an issue or a picture. `sample_data` fills an app with
a made-up person.

## Licence

What you contribute stays yours. By contributing you agree that:
- you wrote it yourself, or may pass it on;
- it is published under the [AGPL-3.0](LICENSE);
- the owner of this project, [sahaavi](https://github.com/sahaavi), may also publish it under other licences. Without
  this, a later change of licence would need a yes from everybody who ever helped. What is already published under the
  AGPL-3.0 stays available under it.
