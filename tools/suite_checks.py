#!/usr/bin/env python3
"""Runs the suite's own checks on the themes a change adds or touches (CI job 2, CI.md).

    python3 tools/suite_checks.py --suite edgetx --base origin/master   # themes changed since base
    python3 tools/suite_checks.py --suite edgetx                        # every theme
    python3 tools/suite_checks.py --suite edgetx --against-tag snapshot/0.4.0 --report out.json
                                                                        # every theme at a new release
    python3 tools/suite_checks.py --suite edgetx --suite-checkout DIR   # use this clone of the suite
    python3 tools/suite_checks.py --suite edgetx --no-measure           # everything but the cost (says so)

`suite.tested` lists the suite's release tags in full (snapshot/0.3.0); each must exist on the
suite's remote. A theme that needs a theme contract no release has yet names "master" there, alone:
it is checked on the suite's master as it is at that moment, and red once a release has that contract.
The suite is checked out at that tag, or at its master:

  * at every listed tag: the translation keys and the declared languages (lint_themes.py
    --suite-root);
  * at the newest listed tag, on copies of the theme with its texts put in, as it is installed
    (tools/fill_texts.py): the Lua syntax in every declared language, and in English
    EdgeTX bin/themes/validate.lua for every declared resolution, and
    the instruction cost through bin/accounting/measure.lua (tools/measure_theme.lua) at every
    declared resolution, red above the limit and red when the theme's preflight module did not
    load. A tool the tagged suite does not have yet is not run, and that is printed.
    Ethos: the theme in the suite's dashboard widget (tools/measure_theme_ethos.lua), in every phase, in
    full screen and in the smallest window of every declared resolution, with a tap and swipes, and its
    settings page. Red: a paint above the limit, an error, an empty screen, or no run at all.

A change under tools/ or .github/ checks every theme; with no theme in the repository, it checks
a fixture made from the suite's own `rfstatus` theme at the newest release tag, so a change to
the checks is run before it is merged.

With --against-tag, every theme is checked at that tag whatever its `suite.tested` says (the run
after a new suite release); --report writes the red lines per theme as JSON for the job that
opens the issue. That job runs no theme code.

Exit status 0 when everything checked is green (including "no theme changed"), 1 when anything
is red, 2 on a usage error. Needs git, python3 and lua5.3 (EdgeTX) or lua5.4 (Ethos); Linux or macOS.
"""

import argparse
import atexit
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fill_texts  # noqa: E402
import lint_themes  # noqa: E402

REPO_ROOT = os.path.dirname(HERE)
SUITES = {
    "edgetx": {"url": "https://github.com/rotorflight/rotorflight-lua-edgetx-suite.git", "limit": 16200,
               "validate": "bin/themes/validate.lua", "measure": "bin/accounting/measure.lua",
               "shipped": "src/rfsuite/widgets/dashboard/themes"},
    "ethos": {"url": "https://github.com/rotorflight/rotorflight-lua-ethos-suite.git", "limit": 20000,
              "validate": None, "measure": "bin/perf/instruction_harness.lua",
              "shipped": "src/rfsuite/widgets/dashboard/themes"},
}
# The smallest window a dashboard has on a screen of each size, below Ethos' title bar.
ETHOS_SMALL = {"800x480": "784x294", "640x360": "630x236", "480x320": "472x191"}
TAG_PREFIXES = ("snapshot/", "release/")
RESOLUTION_RE = re.compile(r"^\d+x\d+$")
# The widget zone each declared resolution is measured at. 800x480 keeps the zone the suite's own
# measurement uses (so the row compares with the suite's rows); the smaller screens are measured at
# their full size, the largest zone a widget can have there.
MEASURE_ZONE = {"800x480": None, "480x320": "480x320", "480x272": "480x272",
                "640x360": "640x360"}
# Changes to these paths change the checks themselves: every theme is checked, or the fixture.
TOOLING = ("tools/", ".github/")
# The suite theme a tooling change is checked with while the repository has no theme of its own.
FIXTURE_SOURCE = "rfstatus"
# At a release that has the theme contract it is the template of this repository, since that is what a
# theme here has to look like.
CONTRACT_FIXTURE = os.path.join("template", "my-theme")
UNDER_TEST = "under-test"
# Where the suite's master is fetched to, so that no branch of a given checkout can pass for it.
MASTER_REF = "refs/suite-checks/master"
# The header measure.lua prints above its report table; theme code runs before it.
REPORT_HEADER_RE = re.compile(r"^\s+row\s+measured\s+target\s+margin\s*$", re.M)


def git(*args, cwd=None, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {r.stderr.strip()}")
    return r


def tag_version(tag):
    return tag.split("/", 1)[1] if "/" in tag else tag


def version_key(v):
    """Orders 2.3.0-RC2 before 2.3.0-RC10 before 2.3.0; numbers in a suffix compare as numbers."""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-(.*))?$", v)
    if not m:
        return (0, 0, 0, 0, ())
    suffix = tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in re.findall(r"\d+|[^\d.]+", m.group(4) or ""))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), 0 if m.group(4) else 1, suffix)


def remote_release_tags(url):
    out = git("ls-remote", "--tags", "--refs", url).stdout.split("\n")
    tags = [line.split("refs/tags/", 1)[1] for line in out if "refs/tags/" in line]
    return [t for t in tags if t.startswith(TAG_PREFIXES)]


def changed_paths(base):
    # -z: a name with a space or a letter outside ASCII comes as it is, not quoted.
    return [p for p in git("diff", "--name-only", "-z", f"{base}...HEAD", cwd=REPO_ROOT).stdout.split("\0") if p]


def changed_themes(paths):
    ids = sorted({p.split("/")[1] for p in paths if p.startswith("themes/") and p.count("/") >= 2})
    return [i for i in ids if os.path.isdir(os.path.join(REPO_ROOT, "themes", i))]


def all_themes():
    d = os.path.join(REPO_ROOT, "themes")
    if not os.path.isdir(d):
        return []
    return sorted(i for i in os.listdir(d) if os.path.isdir(os.path.join(d, i)))


def completed_output(output, token):
    """The measurement's output up to its completion line, or None when that line is not the
    last one. measure_theme.lua prints it after measure.lua has returned, with a token the theme
    cannot read, so output a theme printed before ending the process early does not count."""
    lines = output.rstrip("\n").split("\n")
    if lines[-1] != f"MEASUREMENT COMPLETE {token}":
        return None
    return "\n".join(lines[:-1]) + "\n"


def report_row(output, name):
    """(figure, the row's text after the figure) of row `name` in measure.lua's report table, or
    None. Only lines after the last report header count, and there must be exactly one such row."""
    if output is None:
        return None
    heads = list(REPORT_HEADER_RE.finditer(output))
    if not heads:
        return None
    rows = re.findall(r"^\s+" + re.escape(name) + r"\s+(\d+)\s+(.*)$", output[heads[-1].end():], re.M)
    return (int(rows[0][0]), rows[0][1]) if len(rows) == 1 else None


def refs_part(text):
    m = re.search(r"worst pass \d+ \+ sweep \d+ over \d+ refs", text)
    return m.group(0) if m else None


def check_theme(tid, suite, checkout, tags, red, measure=True, folder=None, against=None, shipped=False):
    cfg = SUITES[suite]
    folder = folder or os.path.join(REPO_ROOT, "themes", tid)
    try:
        with open(os.path.join(folder, "theme.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        on_master = manifest["suite"]["tested"] == [lint_themes.MASTER] and not against
        tested = [v for v in manifest["suite"]["tested"] if isinstance(v, str)]
        resolutions = [r for r in manifest["resolutions"] if isinstance(r, str) and RESOLUTION_RE.match(r)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        red.append(f"{tid}: theme.json cannot be read for the suite checks ({e}); job 1 names the cause")
        return
    if against:
        tested = [against]
    resolved = []
    if on_master:
        releases = sorted(tags, key=lambda t: version_key(tag_version(t)))
        why = lint_themes.master_problem(checkout, suite, manifest.get("contract"), releases)
        if why:
            red.append(f"{tid}: {why}")
            return
        at = git("log", "-1", "--format=%H of %cs", MASTER_REF, cwd=checkout).stdout.strip()
        print(f"{tid}: no release of the suite has the contract it needs, so it is checked on the suite's master, {at}")
        resolved, tested = tested, []
    for tag in tested:
        if tag in tags and tag not in resolved:
            resolved.append(tag)
        elif tag in tags:
            print(f"{tid}: {tag} is listed twice; job 1 names it")
        else:
            red.append(f"{tid}: suite.tested names {tag}, which is not a release tag of the suite")
    if not resolved:
        return
    resolved.sort(key=lambda t: version_key(tag_version(t)))
    newest = resolved[-1]
    if not os.path.isdir(os.path.join(folder, "radio")):
        red.append(f"{tid}: radio/ is missing; job 1 names the cause")
        return
    with tempfile.TemporaryDirectory() as tmp:
        # The suite's tools take a theme folder's name as its id, so the theme is given to them
        # under its id rather than as `radio/`.
        radio = os.path.join(tmp, "en", tid)
        blocked = False
        for tag in resolved:
            git("checkout", "-q", "--force", MASTER_REF if tag == lint_themes.MASTER else f"refs/tags/{tag}", cwd=checkout)
            print(f"{tid}: suite {tag}: translation keys and languages")
            r = subprocess.run([sys.executable, os.path.join(HERE, "lint_themes.py"), "--suite", suite,
                                "--suite-root", checkout, *(["--allow-internals", "--no-luac"] if shipped else []), folder],
                               capture_output=True, text=True)
            reds = [line[5:] for line in r.stdout.splitlines() if line.startswith("RED  ")]
            red.extend(f"{line} (suite {tag})" for line in reds)
            blocked = blocked or r.returncode != 0
            if r.returncode not in (0, 1) or (r.returncode == 1) != bool(reds) or "theme(s) checked" not in r.stdout:
                red.append(f"{tid}: the theme rules did not complete at {tag} (exit {r.returncode}): "
                           f"{(r.stdout + r.stderr).strip()[-300:]}")
            if tag != newest:
                continue
            if blocked:
                # Nothing of a theme that breaks a rule is copied or run: the rules name what it may reach.
                print(f"{tid}: the theme rules are red, so the theme is not run")
                continue
            if not prepared(tid, suite, folder, checkout, tag, manifest, tmp, red):
                print(f"{tid}: suite {tag}: there is no English copy that compiles, so the theme is not run")
                continue
            if cfg["validate"]:
                if os.path.isfile(os.path.join(checkout, cfg["validate"])):
                    for res in resolutions:
                        print(f"{tid}: suite {tag}: {cfg['validate']} --size {res}")
                        r = subprocess.run(["lua5.3", cfg["validate"], radio, "--size", res], cwd=checkout,
                                           capture_output=True, text=True)
                        print(r.stdout.rstrip())
                        if r.returncode != 0:
                            red.append(f"{tid}: {cfg['validate']} is red at {res} (suite {tag}, exit {r.returncode})")
                else:
                    print(f"{tid}: suite {tag} has no {cfg['validate']}; not run")
            if not measure:
                print(f"{tid}: --no-measure -- the instruction cost was NOT measured")
                continue
            if not os.path.isfile(os.path.join(checkout, cfg["measure"])):
                print(f"{tid}: suite {tag} has no {cfg['measure']}; instruction cost not measured")
                if suite == "ethos":  # every suite with the contract has it
                    red.append(f"{tid}: could not be run at suite {tag}, which has no {cfg['measure']}")
                continue
            for res in resolutions:
                if suite == "ethos":
                    for window in (res, ETHOS_SMALL.get(res)):
                        if window:
                            measure_ethos(tid, radio, checkout, tag, window, red)
                    continue
                measure_once(tid, radio, checkout, tag, res, red)


def prepared(tid, suite, folder, checkout, tag, manifest, tmp, red):
    """Puts the texts in for every declared language, in tmp/<language>/<id>, and has each file
    compiled. Whether the English copy is there, which the checks behind run on; another language that
    fails is red and stops nothing."""
    languages = manifest.get("languages")
    english = True
    # What is no language code is red in the rules above, and makes no folder here.
    others = [x for x in languages if isinstance(x, str) and lint_themes.LANGUAGE_RE.match(x)] \
        if isinstance(languages, list) else []
    for lang in dict.fromkeys(["en"] + others):
        before = len(red)
        print(f"{tid}: suite {tag}: the theme as it is installed in {lang!r}")
        out = os.path.join(tmp, lang, tid)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        why = fill_texts.prepare(folder, checkout, lang, out)
        if why:
            red.append(f"{tid}: the texts cannot be put in for {lang!r} (suite {tag}): {why}")
            english = english and lang != "en"
            continue
        for base, _, files in os.walk(out):
            for name in sorted(files):
                if name.lower().endswith(".lua"):
                    r = subprocess.run([lint_themes.SUITES[suite]["luac"], "-p", os.path.join(base, name)], capture_output=True, text=True)
                    if r.returncode != 0:
                        red.append(f"{tid}: {name} does not compile with its texts in {lang!r}: {r.stderr.strip()}")
        if lang == "en" and len(red) != before:
            english = False
    return english


def measure_ethos(tid, radio, checkout, tag, res, red):
    """Runs the theme in the suite's own dashboard widget, in every phase, at `res`. Ethos ends a paint at
    `limit` instructions; its wakeup is only paused, so that figure is printed and not judged."""
    limit = SUITES["ethos"]["limit"]
    print(f"{tid}: suite {tag}: every phase at {res}")
    token = secrets.token_hex(16)
    try:
        r = subprocess.run(["lua5.4", os.path.join(HERE, "measure_theme_ethos.lua"), radio, res], cwd=checkout,
                           input=token + "\n", capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        red.append(f"{tid}: the run at {res} did not come to an end (suite {tag})")
        return
    done = completed_output(r.stdout, token)
    if done is None or r.returncode != 0:
        red.append(f"{tid}: the run at {res} did not complete (suite {tag}, exit {r.returncode}): "
                   f"{(r.stdout + r.stderr).strip()[-400:]}")
        return
    print(done.rstrip())
    rows = re.findall(r"^  (\S+) +wakeup +(\d+) +paint +(\d+)$", done, re.M)
    if [row[0] for row in rows] != ["preflight", "armed", "inflight", "link-lost", "postflight", "offline"]:
        red.append(f"{tid}: the run at {res} does not have every phase once (suite {tag})")
    for phase, _, paint in rows:
        if int(paint) >= limit:
            red.append(f"{tid}: a paint in {phase} at {res} takes {paint} instructions, Ethos ends it at {limit} (suite {tag})")
    for line in re.findall(r"^  SAID (.*)$", done, re.M):
        red.append(f"{tid}: at {res} the suite says: {line} (suite {tag})")


def measure_once(tid, radio, checkout, tag, res, red):
    """One run of measure.lua with the theme copied in, at the zone for `res`."""
    cfg = SUITES["edgetx"]
    target = os.path.join(checkout, cfg["shipped"], UNDER_TEST)
    if os.path.exists(target):
        red.append(f"{tid}: the suite at {tag} already has a theme folder named {UNDER_TEST}")
        return
    zone = MEASURE_ZONE.get(res)
    args = ["lua5.3", os.path.join(HERE, "measure_theme.lua"), radio, tid] + ([zone] if zone else [])
    token = secrets.token_hex(16)
    try:
        shutil.copytree(radio, target)
        print(f"{tid}: suite {tag}: instruction cost at {res} (zone {zone or '800x458, as the suite measures'})")
        preflight, init = "preflight.lua", os.path.join(radio, "init.lua")
        if os.path.isfile(init):  # without it the theme does not load, which the measurement says
            with open(init, encoding="utf-8") as f:
                preflight = lint_themes.init_facts(f.read())["preflight"] or preflight
        r = subprocess.run(args, cwd=checkout, input=token + "\n", capture_output=True, text=True,
                           env={**os.environ, "THEME_PREFLIGHT": preflight})
    finally:
        shutil.rmtree(target, ignore_errors=True)
    done = completed_output(r.stdout, token)
    if done is None or r.returncode != 0:
        red.append(f"{tid}: the measurement at {res} did not complete (suite {tag}, exit {r.returncode}): "
                   f"{(r.stdout + r.stderr).strip()[-400:]}")
        return
    loaded = done.rstrip("\n").split("\n")[-1]
    if loaded != f"THEME LOADED {token}":
        red.append(f"{tid}: the theme's preflight module did not load in the measurement at {res}, so the "
                   f"widget measured the Default theme in its place (suite {tag})")
        return
    row = report_row(done, "theme." + UNDER_TEST)
    if row is None:
        red.append(f"{tid}: the measurement at {res} has no single row for the theme (suite {tag})")
        return
    default = report_row(done, "theme.default")
    if default and refs_part(row[1]) and refs_part(row[1]) == refs_part(default[1]):
        # Only a note: a theme close to Default can cost exactly what Default costs.
        print(f"{tid}: NOTE the row at {res} equals the Default theme's ({refs_part(row[1])}); "
              "the theme loaded, so this is its own cost")
    cost = row[0]
    print(f"{tid}: preflight worst pass plus one full sweep at {res} = {cost} instructions "
          f"(limit {cfg['limit']})")
    if cost > cfg["limit"]:
        red.append(f"{tid}: {cost} instructions at {res}, over the limit of {cfg['limit']} (suite {tag})")


def make_fixture(suite, checkout, tag, tmp):
    """(folder, shipped): a theme folder made from CONTRACT_FIXTURE where the suite at `tag` has the
    contract the template needs, else from the suite's shipped FIXTURE_SOURCE theme, with a manifest
    and blank screenshots: what a tooling change is checked with when no theme exists here."""
    git("checkout", "-q", "--force", f"refs/tags/{tag}", cwd=checkout)
    src = os.path.join(REPO_ROOT, CONTRACT_FIXTURE)
    with open(os.path.join(src, "theme.json"), encoding="utf-8") as f:
        own = json.load(f)
    shipped = lint_themes.suite_contract(checkout, suite) < own["contract"]
    if not shipped:
        print(f"the fixture is {CONTRACT_FIXTURE}, against the suite at {tag}")
        if not lint_themes.ID_RE.match(str(own["id"])):
            raise RuntimeError(f"{CONTRACT_FIXTURE}/theme.json: 'id' is not allowed: {own['id']!r}")
        folder = os.path.join(tmp, own["id"])
        shutil.copytree(src, folder, symlinks=True)
        own["suite"]["tested"] = [tag]
        with open(os.path.join(folder, "theme.json"), "w", encoding="utf-8") as f:
            json.dump(own, f)
        for phase in ("preflight", "inflight", "postflight"):
            lint_themes.write_png(os.path.join(folder, "screenshots", phase + ".png"), 800, 480)
        return folder, shipped
    if suite == "ethos":
        return None, shipped
    src = os.path.join(checkout, SUITES["edgetx"]["shipped"], FIXTURE_SOURCE)
    print(f"the fixture is {os.path.relpath(src, checkout)} at {tag}")
    folder = os.path.join(tmp, "fixture")
    shutil.copytree(src, os.path.join(folder, "radio"))
    name = None
    with open(os.path.join(folder, "radio", "init.lua"), encoding="utf-8") as f:
        text = f.read()
        m = re.search(r'name\s*=\s*"([^"]+)"', text)
        name = m.group(1) if m else "Fixture"
        m = re.search(r"\bcontract\s*=\s*(\d+)", text)
        contract = int(m.group(1)) if m else 1
    manifest = {"schema": 1, "id": "fixture", "name": name, "description": "Fixture for a tooling change.",
                "version": "1.0.0", "maintainers": ["fixture"], "contract": contract, "suite": {"tested": [tag]},
                "resolutions": ["800x480"], "languages": ["en"], "licence": "GPL-3.0-only"}
    with open(os.path.join(folder, "theme.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f)
    for phase in ("preflight", "inflight", "postflight"):
        lint_themes.write_png(os.path.join(folder, "screenshots", phase + ".png"), 800, 480)
    lint_themes.write_page(os.path.join(folder, "README.md"))
    return folder, shipped


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", choices=sorted(SUITES), required=True)
    ap.add_argument("--base", help="git ref: check only the themes changed since it")
    ap.add_argument("--against-tag", help="check every theme at this suite release tag")
    ap.add_argument("--report", help="write the red lines per theme to this JSON file")
    ap.add_argument("--suite-checkout", help="an existing clone of the suite to use (default: clone one)")
    ap.add_argument("--no-measure", action="store_true", help="skip the instruction measurement (says so)")
    a = ap.parse_args()
    if a.against_tag and a.base:
        ap.error("--against-tag checks every theme; it takes no --base")
    tooling = False
    if a.base:
        paths = changed_paths(a.base)
        tooling = any(p.startswith(TOOLING) for p in paths)
        themes = all_themes() if tooling else changed_themes(paths)
        if tooling:
            print("the change touches tools/ or .github/: every theme is checked")
    else:
        themes = all_themes()
    if not themes and not tooling:
        print("no theme added or changed; nothing for the suite checks to do")
        return 0
    url = SUITES[a.suite]["url"]
    checkout = a.suite_checkout
    if not checkout:
        # Beside the repository, never in it: what a pull request brings along must not pass for the suite.
        own = tempfile.mkdtemp(prefix="suite-checks-")
        atexit.register(shutil.rmtree, own, ignore_errors=True)
        checkout = os.path.join(own, "suite")
        git("clone", "-q", "--filter=blob:none", "--no-checkout", url, checkout)
    tags = remote_release_tags(url)
    git("fetch", "-q", "--force", url, f"refs/heads/{lint_themes.MASTER}:{MASTER_REF}",
        *[f"refs/tags/{t}:refs/tags/{t}" for t in tags], cwd=checkout)
    if a.against_tag and a.against_tag not in tags:
        ap.error(f"{a.against_tag} is not a release tag of the suite")
    red, per_theme = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        if not themes:
            newest = max(tags, key=lambda t: version_key(tag_version(t)))
            print("no theme in the repository: checking a fixture made from a theme of the suite")
            folder, shipped = make_fixture(a.suite, checkout, newest, tmp)
            if folder is None:
                print(f"{newest}, the newest release of the suite, has no theme contract yet: the tooling change "
                      "was NOT run against a theme")
                return 0
            folders = [(os.path.basename(folder), folder)]
        else:
            shipped = False
            folders = [(tid, None) for tid in themes]
        for tid, folder in folders:
            before = len(red)
            check_theme(tid, a.suite, checkout, tags, red, measure=not a.no_measure, folder=folder,
                        against=a.against_tag, shipped=shipped)
            per_theme[tid] = red[before:]
    for line in red:
        print("RED  " + line)
    print(f"{len(folders)} theme(s) checked against the suite, {len(red)} problem(s)")
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            json.dump({"suite": a.suite, "tag": a.against_tag, "themes": per_theme}, f, indent=1)
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
