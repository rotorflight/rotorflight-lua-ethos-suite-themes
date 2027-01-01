## Theme

- Id: `themes/<id>/`
- New theme / update to version `x.y.z`:

## What changed

<!-- For an update: what a pilot sees differently. For a new theme: one or two sentences. -->

## Tested

- Suite release(s): <!-- the tags you add to suite.tested, e.g. release/9.9.9; with "master" there, the commit of the suite you ran the theme on -->
- On: <!-- radio model, or the radio system's simulator -->
- Screen sizes: <!-- every size in resolutions -->
- Phases run: <!-- preflight / inflight / postflight: each one that ran, and on what. Name any phase
  you could NOT run; the reviewer then runs it before approving. -->

## Checklist

- [ ] `python3 tools/lint_themes.py --suite ethos` passes locally.
- [ ] `screenshots/` has `preflight.png`, `inflight.png` and `postflight.png` at one declared size, taken in English with no marker showing; changed screens have new screenshots.
- [ ] The theme's `README.md` follows the template: screenshots, what each screen shows, settings, changes. Where `theme.json` has `about` and `changes`, its first paragraph and its changes are the same.
- [ ] `version` in `theme.json` is raised (for any change under `radio/` or `i18n/`), and `changes`, where the theme has it, says what is new in it.
- [ ] Code and comments are in English; every text the pilot reads is a `"@i18n(<key>)@"` or `"@i18n(<key>):upper()@"` marker with a key from the suite's tables or the theme's `i18n/`.
- [ ] `languages` lists only languages the theme is fully translated in.
- [ ] Everything in the theme is my own work or licensed for redistribution under terms compatible
      with GPL-3.0-only; any logo is used with its owner's permission.
- [ ] Everybody listed in `maintainers` agrees in this pull request (author, review or comment).
- [ ] I am the theme's maintainer, or its maintainer has approved this change, or has not answered
      for 30 days (see CONTRIBUTING.md).
