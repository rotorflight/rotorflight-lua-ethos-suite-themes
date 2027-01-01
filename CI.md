# CI checks

Every pull request runs two jobs, and **both `lint` and `suite-checks` are required**: a merge needs both green. Both also
run on every push to the default branch and once a day. Neither uses a path filter: a pull request that changes
no theme still runs both jobs, and each says so and passes, because a required check that never
reports would block the merge. A pull request that changes `tools/` or `.github/` changes the
checks themselves, so the second job then checks every theme (with none yet, a fixture: see
below) before the change can merge.

Both jobs run on `pull_request` with read-only permissions, and the token is not kept in the checkout. The second runs Lua from
the pull request, so it never runs with a token that can write. It does not copy or run a theme that
the rules refuse at a release it lists. A version that did not go up and a tag that does not exist are red in their own right.

## Job 1: theme rules (`lint`)

`python3 tools/lint_themes.py --suite ethos --base origin/master`

It reads every theme folder and fails on:

| Check | Rule |
| --- | --- |
| Manifest | `theme.json` present and valid; every required field with the right type and form; `id` equal to the folder name; ids unique; `about` and `changes`, where a theme has them, within their limits, and `changes` from the current version down ([THEME_JSON.md](THEME_JSON.md)) |
| Folder | nothing besides `theme.json`, `README.md`, `radio/`, `screenshots/`, `i18n/` |
| Name | `name` in `radio/init.lua` equal to `name` in `theme.json`; every file `init.lua` names for a phase or the settings is in `radio/` |
| Lua | every `.lua` in `radio/` accepted by `luac5.4 -p`; no compiled chunks; no string naming the suite's shipped-theme folder (`dashboard/themes/`), which a theme running from the user folder cannot reach |
| Contract | every name a file takes from the radio's Lua is on the list in [CONTRIBUTING.md](CONTRIBUTING.md#what-the-theme-must-do), read from the compiler's listing (`luac5.4 -l -l -p`), not from the text of the source; no global is set; `suite` keeps its name, is used only by names the contract has, and `suite.load` and `suite.run` name a file in `radio/` as a plain string; `form` in `configure.lua` alone |
| Contract version | `contract` in `theme.json` and in `radio/init.lua` the same whole number; at each tested suite release (job 2) not above the version that release keeps |
| Markers | every translation marker is one of the two accepted forms, `@i18n(<key>)@` or `@i18n(<key>):upper()@`, inside one double-quoted string; not in a comment, not right after a backslash, `\z` or an escape of one or two digits; two in a row have an `@` each (`...)@@i18n(...`) |
| Own texts | `i18n/<language>.json`: valid, no key twice; `en.json` with exactly the `theme.` keys the code uses; no key in another language that English lacks; every key in each language of `languages`; the same `%` sequences in every language |
| Text | no plain string written straight into a `title`, `subtitle`, `label` or `text` field outside `configure.lua`; a unit such as `V` or `mAh` is no text; text a theme draws by other routes is the review's to check |
| Page | `README.md` present, showing the three phase screenshots, with the line *Not continuously tested by the Rotorflight team.*, or *Maintained by Rotorflight.* for a theme in `maintained.json`, and the line *No release of the suite has what this theme needs yet.* if and only if `suite.tested` is `["master"]`; its first paragraph is `about` and what stands under `## Changes` is `changes`, for a theme that has them |
| Marked themes | `maintained.json` is a sorted list of ids, none twice, each with a folder under `themes/`; a pull request that changes it changes nothing else of a theme but its `README.md` |
| Screenshots | `preflight.png`, `inflight.png` and `postflight.png` in `screenshots/`, the three of one size; every PNG there exactly the pixel size of a declared resolution, named in lower case, at most 300 KB |
| Files | `radio/` holds `.lua` and `.png` files only, at most 400, names in printable ASCII, no file or folder called `installed.json` or `.DS_Store`, beginning with `._` or ending with `.crswap` |
| Size | `radio/` at most 1000 KB; no picture larger than the largest declared screen, none over 250 KB (KB is 1024 bytes) |
| Version | when `radio/` or `i18n/` changed against the base branch, `version` went up |

**What the list cannot show.** The check sees what a theme takes from the radio, not what it reads
from the tables the suite hands it. Of these only `suite.state.<name>` is compared with the suite's page on
the contract, at each tested release (job 2). A field inside another one
(`state.units.<name>`), `state["<name>"]`, or the state under another name than `state` passes; the review looks for it.

This job reads `init.lua` as text and does not run it; the second one does. The job also runs `--self-test`, which builds a valid theme and one broken copy
per rule (all but the Lua syntax itself), and fails unless the valid one passes and every broken one is refused with its own
message. Without `luac5.4` the check fails rather than skipping the syntax check.

## Job 2: the suite's own checks (`suite-checks`)

For every theme the pull request adds or changes (on a push: every theme), the job checks out the
suite and runs the suite's own tools on the theme. Nothing of the suite is changed in this
repository.

The job is `python3 tools/suite_checks.py --suite ethos --base origin/master`.

**Which suite release.** `suite.tested` names the suite's release tags in full
(`release/9.9.9`, for example); a tag the suite's repository does not have fails the job. The suite is checked
out **at that tag**:

- at **every** listed release, the translation keys and the languages:
  `lint_themes.py --suite-root <checkout>` looks every marker key of the suite's up in the English table with the
  suite's own resolver code and fails on every key that is not there, and on every language in
  `languages` whose table lacks a key (the suite falls back to English for it). It also fails on a
  field `state.<name>` the suite's page on the theme contract does not describe at that release;
- at the **newest** listed release, the theme as it is installed: its texts are put in with
  `tools/fill_texts.py`, for every language in `languages`, and every file has to compile. A language that fails
  there is red and does not stop the others; without an English copy that compiles, what follows is not run. The theme
  rules and the instruction cost below run on the English copy.

**A theme on the suite's master.** While no release has the version of the theme contract a theme needs, its
`suite.tested` is `["master"]` ([CONTRIBUTING.md](CONTRIBUTING.md#tested-suite-release)). The job then
reads the version of the contract in every release. If one has the theme's version or a later one, the job is red and
names that release, which belongs in `suite.tested` instead. If none has it, the suite is checked out at the `master` of
its own repository as it is at that moment, and what this page says of a tested release holds for it. The log names the commit.
That master moves, so such a theme can turn red without a change here, and with it a pull request that changes the checks, since
that runs every theme. Both jobs therefore also run once a day over every theme.
When a daily run fails, GitHub tells the person who last changed its time in `checks.yml`; no issue is opened.

A tag does not move, so for a theme that lists releases the result of a pull request depends only on that pull request. A new
suite release turns none of these red by itself: a theme is checked against a new version only when a
pull request adds that version to its `suite.tested`, and if the check fails there, that pull
request does not merge until the theme is fixed or the version is left out. An open pull request
that changes only themes which list releases is not affected by a suite release.

Then `tools/measure_theme_ethos.lua` runs the English copy in the suite's own dashboard widget, on the stubs of the suite's
`bin/perf/instruction_harness.lua`, in full screen and in the smallest window of every declared resolution: before the flight, armed, in flight, after it and
with the link lost in flight and behind the landing. In each phase the layout is tapped once and swiped twice to each side,
and behind them the settings page is opened twice, its fields are read and set, and it is saved. The job is red when

- a paint takes 20 000 instructions or more, the suite's own part included;
- a file of the theme does not load, a phase draws nothing, a box is of a kind the suite does not have, or a box, a tap, a
  swipe or the settings page fails;
- the run does not finish. The script prints a completion line with a token it read before any code of the theme ran, and
  output without that line is red. That guards against mistakes and against a theme that ends the run early; it is not a
  defence against a contributor who sets out to deceive the check, which the review is for.

The dearest wakeup is printed and not judged: Ethos interrupts a wakeup and does not end it. The stubs draw nothing, so
what a screen looks like is the review's to check, with the screenshots.

## A change to the checks

A pull request that changes `tools/` or `.github/` runs the second job over every theme in the
repository. While the repository has no theme yet, the job runs `template/my-theme` with blank screenshots, at the newest
suite release. Where that release has no theme contract yet, the job says that nothing was run.

## One set of tools for two repositories

`tools/` is the same in this repository and in
[rotorflight-lua-edgetx-suite-themes](https://github.com/rotorflight/rotorflight-lua-edgetx-suite-themes); `--suite` names the one that is meant.
A change is made there first and copied here. The job `tools-in-step` compares the files and shows a difference. It is not
required for a merge.

## After a suite release

Planned, and added once there are themes to check: a scheduled run that checks every theme at a new
suite release, whatever its `suite.tested` says, and opens one issue naming the themes that fail and
their maintainers. That run will block nothing.
