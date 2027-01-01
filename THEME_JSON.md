# The theme manifest: `theme.json`

Every theme folder carries a `theme.json` beside its `radio/` folder. The radio never reads it.
It is there for the person browsing this repository, for the CI check, and for the Rotorflight updater, which is planned to
install the themes from here as it does those of the EdgeTX themes repository. The form is the same.

## Why JSON and not Lua

The suite already reads a theme's `init.lua`, so a second manifest could look redundant. It is
not, for three reasons:

- **Neither the updater nor the CI checks are written in Lua.** They read JSON without help. Reading
  `init.lua` for these facts would mean running a Lua file from somebody else's pull request on
  the pilot's computer, and some `init.lua` files load suite modules, so they cannot even be run
  outside the suite. (CI's second job does run the theme, inside a checkout of the suite and with
  read-only permissions, because that is what measuring it takes; the manifest is read before
  any of that.)
- **Nothing here concerns the radio.** Maintainer, tested versions, screen sizes and licence are
  facts about the theme, not about what it draws. Adding them to `init.lua` would put them into
  every radio's memory for nothing.
- **GitHub shows JSON as it is.** A reviewer and a pilot can read it in the browser.

Two values stand in both files, the theme's display name and `contract`, because `init.lua` has them
too. The CI check compares them.

## Example

```json
{
  "schema": 1,
  "id": "night-ops",
  "name": "Night Ops",
  "description": "High-contrast dark theme with a large headspeed arc.",
  "about": "For flying at dusk. A headspeed arc fills the middle of the screen, with the battery and the flight time in large digits below it. After the flight it shows the lowest and the highest readings.",
  "version": "1.2.0",
  "changes": [
    { "version": "1.2.0", "text": "The ESC temperature can stand in the corner." },
    { "version": "1.1.0", "text": "A page of settings, with the colour of the arc." },
    { "version": "1.0.0", "text": "First version." }
  ],
  "maintainers": ["octocat"],
  "contract": 1,
  "suite": { "tested": ["master"] },
  "resolutions": ["800x480", "640x360"],
  "languages": ["en", "de"],
  "licence": "GPL-3.0-only",
  "status": "active"
}
```

## Fields

| Field | Required | Type | Rule |
| --- | --- | --- | --- |
| `schema` | yes | integer | `1`. Raised only if this format ever changes incompatibly. |
| `id` | yes | string | Equal to the folder name under `themes/`. `^[a-z0-9][a-z0-9-]{1,23}$`: lower case letters, digits and `-`, 2 to 24 characters, and not a name Windows reserves (`con`, `prn`, `aux`, `nul`, `com1`-`com9`, `lpt1`-`lpt9`). It is also the folder name on the radio. See *The id* below. |
| `name` | yes | string | The display name, at most 24 characters. It must equal `name` in `radio/init.lua`. No quote and no backslash. |
| `description` | yes | string | One sentence, at most 120 characters, in English. |
| `about` | no | string | What a pilot can expect of the theme, in a few sentences: 1 to 600 characters, in English. See *What the updater tells a pilot* below. |
| `version` | yes | string | `MAJOR.MINOR.PATCH`, each of one to six digits. It must go up with every change under `radio/` or `i18n/`. |
| `changes` | no | array of objects | What is new, the newest version first: for each one its `version` and a `text` of 1 to 200 characters, in English. 1 to 20 entries, so the oldest go; the first one is the current `version`, and none stands there twice. |
| `maintainers` | yes | array of strings | GitHub handles without `@`, at least one. The first is the main contact. |
| `contract` | yes | integer | The version of the suite's theme contract the theme needs, from 1, and the same `contract` in `radio/init.lua`. The suite's contract page says what each version brought. Take the lowest that has what the theme uses: every suite with that version or a later one can run it. |
| `suite.tested` | yes | array of strings | Published suite releases this exact theme version was run on, on a radio or in the radio system's simulator, by their full release tag, for example `release/9.9.9`. Or `["master"]` alone, while no release has the `contract` the theme needs or a later one ([CONTRIBUTING.md](CONTRIBUTING.md#tested-suite-release)). No other branch names. |
| `resolutions` | yes | array of strings | Screen sizes the theme was built and checked for. Only the sizes the suite supports (see the README's table). |
| `languages` | yes | array of strings | The languages the theme is fully translated in, as the suite names its language tables (`en`, `de`, `pt-br`). Always includes `en`. CI checks that every text has a translation in each: the suite's at every release in `suite.tested`, or on its master where that names it, the theme's own in `i18n/`. See [CONTRIBUTING.md](CONTRIBUTING.md#text-a-pilot-reads). |
| `licence` | yes | string | `GPL-3.0-only` (see *Licence* in CONTRIBUTING). |
| `status` | no | string | `active` (the default) or `unmaintained`. Set by the repository's maintainers, not by the theme's. See *When a theme is retired*. |

What the manifest does **not** carry, on purpose:

- **Who tests the theme.** A theme that the Rotorflight team maintains, and tests with each suite
  release it lists, stands in `maintained.json` at the top of the repository. Only the team changes
  that list.
- **The size.** It is computed from the files whenever it is needed. A size written by hand
  would be wrong after the next change.
- **The screenshot file list.** The three phase screenshots have fixed names; further ones are
  whatever PNG files `screenshots/` holds.
- **A minimum suite version.** `contract` says what the theme needs and `suite.tested` what was
  tried; anything more would be a guess.

## What the updater tells a pilot

They are for the updater to show beside a theme's `description`, once it installs the themes from here. A theme can go without them.

- Both are plain text of one line: no line break, and no Markdown or HTML, which are shown as they
  stand. Write for the pilot: what they see, not how it is made.
- **They are written here, and the theme's `README.md` says the same.** `about` is the first paragraph under
  its title, and `changes` is the list under `## Changes`, an item `- **<version>** <text>` for each entry and nothing
  else. On the page both may be wrapped. CI compares the two, and prints what has to be on the page where they differ.
- Correcting one of these texts needs no new version.

## The id

The id is the folder name in this repository and on the radio, and the suite stores the theme
under it (`user/<id>`). So it never changes once the theme is merged; a renamed theme is a new
theme. The rule is the strictest form that both the EdgeTX and the Ethos suite accept, so a theme
can keep its id in both themes repositories:

- No dot: the EdgeTX suite does not treat a folder name ending in a dotted extension as a theme.
- No `@`: the Ethos suite does not accept it in a user theme folder name.
- No `_`: the EdgeTX suite derives the theme's settings keys from its path and turns every `-`
  into `_`, so `my-theme` and `my_theme` would share their settings.
- No capitals: the radio's card does not tell `Night` from `night`, so two such ids would be one
  folder.
- Readable: the Ethos suite shows a user theme under its folder name.

An id is unique in this repository. The EdgeTX and Ethos versions of the same theme should use
the same id.
