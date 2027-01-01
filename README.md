# Rotorflight Lua Suite for Ethos: dashboard themes

Dashboard themes for the [Rotorflight Lua Suite for Ethos](https://github.com/rotorflight/rotorflight-lua-ethos-suite)
that are **not shipped with the suite**. Each theme lives in its own folder under `themes/`, has
a named maintainer, says which suite releases it was tested with, and comes with screenshots of
its three flight phases.

**State:** no release of the suite has the theme contract yet, which a theme here needs. Until one has it, a theme
is tested with the suite's current development state, its `master`, and runs on no release.

A dashboard theme draws the suite's dashboard widget. It is not one of Ethos' own themes, which set the colours of the
radio's menus.

| | |
| --- | --- |
| Suite | `rotorflight/rotorflight-lua-ethos-suite` |
| Theme folder on the radio | `SCRIPTS:/rfsuite.user/dashboard/<id>/`, the folder `scripts` on the radio's card |
| Screen sizes | 800x480, 640x360, 480x320 |
| Language tables | the suite's `src/rfsuite/i18n/<language>.json` |
| Theme contract | the suite's `docs/dashboard-theme-contract.md`, on its `master` and in the releases that have it |

**Themes here need a suite with the theme contract** (`contract = 1`). An older suite hands a theme nothing, so
it does not run there.

**Themes here are not continuously tested by the Rotorflight team, unless they are marked as
maintained by Rotorflight** (`maintained.json`).

## Installing a theme

The [Rotorflight updater](https://github.com/rotorflight/radio-updater) does not offer the themes of this repository on a published release of the suite yet.

### By hand

1. Download this repository (*Code* → *Download ZIP*).
2. Pick the theme under `themes/<id>/`. Check `theme.json`: the theme should list your screen
   size under `resolutions` and your suite release under `suite.tested`. `master` there stands for the suite's development state:
   no release has what the theme needs yet.
3. Replace the theme's translation markers with text (see below).
4. Copy the **contents of that copy of `radio/`** onto the radio into a new folder named exactly
   `<id>` inside the user theme folder from the table above, for example
   `scripts/rfsuite.user/dashboard/<id>/init.lua`. The suite stores the theme under its folder
   name.
5. On the radio, open the suite and choose the theme at *System* → *Settings* → *Dashboard* → *Themes*: for *Preflight* with
   *Use same theme* on, or for each phase. It stands there under its folder name. A theme that has settings has a tile of its
   own beside it, at *Dashboard* → *Settings*.

**Every text in a theme is a translation marker** such as `"@i18n(<key>)@"`, which names a text
in the suite's language tables or, with `theme.` in front of the key, in the theme's `i18n/` folder. The suite does not replace the markers of a user theme on the
radio. Copied by hand as it is, a theme shows the markers as they are, for example
`@i18n(widgets.dashboard.voltage)@` where a title should be. So before copying,
let `tools/fill_texts.py` make a copy of `radio/` with the texts put in, as
[CONTRIBUTING.md](CONTRIBUTING.md) describes for testing. That gives the theme in English, or with
`--language` in another language the theme has. The language is fixed with that copy.

Do not copy `screenshots/`, `i18n/` or `theme.json` to the radio. They are for this repository, and
the radio does not need them.

If a theme cannot be loaded, the dashboard shows the suite's *Default* theme in its place. Your choice stays
stored, so once the folder is right again the theme is back with the next start of the radio.

## Support

**A theme belongs to its maintainer.** The maintainer named in the theme's `theme.json` answers
questions, fixes problems and decides on changes. Open an issue in this repository and mention
the maintainer.

The suite's team reviews what is added here (see [CONTRIBUTING.md](CONTRIBUTING.md)), but it does
not support third-party themes. Please do not open issues about a theme from this repository on
the suite's tracker. If you think the suite itself is at fault, first check whether the problem
also happens with the shipped *Default* theme.

A theme names the version of the suite's theme contract it needs, and the suite releases it was tested
with. A suite that keeps an older version of the contract cannot run it. On a release it was not tested
with it may work, but its maintainer has not said that it was tried there.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to add or update a theme, `template/my-theme/` for a
complete example to start from,
[THEME_JSON.md](THEME_JSON.md) for the manifest and [CI.md](CI.md) for the checks a pull request
has to pass.

## Licence

Everything in this repository is released under the GNU General Public License, version 3
(`GPL-3.0-only`). The suite is under the GPL version 3 as well. The full text is in [LICENSE](LICENSE).
