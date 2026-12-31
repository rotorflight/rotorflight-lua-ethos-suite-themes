#!/usr/bin/env python3
"""Checks the theme folders of a suite themes repository.

    python3 tools/lint_themes.py --suite edgetx            # every theme under themes/
    python3 tools/lint_themes.py --suite ethos themes/foo  # one theme
    python3 tools/lint_themes.py --suite edgetx --base origin/master   # also: version raised?
    python3 tools/lint_themes.py --suite edgetx --suite-root ../suite themes/foo   # also: i18n keys
    python3 tools/lint_themes.py --self-test               # proves each rule can go red

Exit status 0 when every theme is green, 1 when one is red, 2 on a usage error.

What it checks, per theme folder:
  * theme.json: present, valid JSON, every required field with the right type and form
    (THEME_JSON.md), id equal to the folder name and not a name Windows reserves, ids unique;
  * only theme.json, README.md, radio/, screenshots/ and i18n/ in the folder; no symbolic links; no file
    name containing a backslash, a colon or another character a FAT card or Windows refuses;
  * radio/: Lua source and PNG pictures only (the updater's page serves these files, and a page or a
    script of another kind would run there), at most RADIO_FILES of them, names in printable ASCII of
    at most 200 characters, none that the updater leaves out (UPDATER_NAME_RE), as it uses
    them itself or an operating system makes them on a card;
  * radio/: no string naming the suite's shipped-theme folder (`dashboard/themes/`), init.lua
    present, `name` in init.lua equal to `name` in theme.json, no compiled Lua chunk,
    every .lua accepted by the suite's luac (luac5.3 for EdgeTX, luac5.4 for Ethos; missing -> red
    unless --no-luac), total size and picture sizes within the limits;
  * Ethos: every name a file takes from the radio's Lua is on the list ETHOS_ALLOWED or is a constant, read
    from `luac5.4 -l -l -p`; `form` in configure.lua alone; no global is set;
  * EdgeTX, contract only: every name a file takes from the radio's Lua is on the list ALLOWED,
    read from the compiler's own listing (`luac5.3 -l -l -p`), so it does not matter how the source
    is written; a table on it is used as `lcd.RGB`, never whole, and only for the functions named; no
    global is set, and the table of globals itself (`_ENV`) is not taken. What a theme reads from what the suite
    hands it (`suite`, `ctx`, `state`) is not seen this way, but for the lines below;
  * contract only: `suite.load` (Ethos: `suite.run` too) names its file as a plain string, and the file is in radio/;
  * contract only: no use of the suite's own table `rfsuite` (but `rfsuite.batteryPick`),
    of a file loader (`loadScript`, `loadfile`, `dofile`, `require`) or of `_G`, and nothing on
    `suite` or the drawing context that the contract does not have (SUITE_FIELDS);
  * translation markers: every `@i18n(` in a .lua file is one of the two accepted forms,
    `@i18n(<key>)@` or `@i18n(<key>):upper()@`, inside one double-quoted string,
    not in a comment, not right after a backslash, `\\z` or an escape of one or two digits, and with an
    `@` of its own;
  * the theme's own texts, i18n/<language>.json: one flat object of key and text per file, no key
    twice, en.json with every `theme.` key the code uses and none it does not, no key in another
    language that English lacks, every key in each language of `languages`, and the same `%`
    sequences (`%d`, `%.1f`) in every language;
  * text a pilot reads: a plain string with letters in a `title`, `subtitle`, `label` or `text`
    field is red outside configure.lua (whose `label` and `group` are key names by the suite's
    contract); every such text is a translation marker. Text a theme draws by other routes is the
    review's to check;
  * `contract` in theme.json a whole number from 1 and the same in init.lua; with --suite-root
    not above the version the suite keeps at that checkout (contract_source);
  * with --suite-root: every other marker key is in the suite's English table at that checkout, looked
    up with the suite's own resolver code (load_translations, resolve_key), and every language in
    `languages` other than English has a real translation of every key (EdgeTX: the key is in
    that language's table; Ethos: the entry is there and not marked `needs_translation`);
  * with --suite-root: every field a file reads as `state.<name>` is described in the suite's
    page on the theme contract at that checkout (contract_page);
  * README.md, the page that presents the theme: present, it shows the three phase screenshots and
    has the line TESTED_LINE, or MAINTAINED_LINE for a theme in maintained.json, and MASTER_LINE as long as
    `suite.tested` names the suite's master;
  * `about` and `changes` in theme.json, where a theme has them: plain text of one line within the
    limits, `changes` from the current version down; README.md says the same, `about` as its first
    paragraph and `changes` as all there is under "## Changes";
  * maintained.json, the themes the Rotorflight team maintains: a sorted list of ids, none twice, each
    with its folder; with --base: not changed together with anything of a theme but its page;
  * screenshots: screenshots/preflight.png, inflight.png and postflight.png present, of one size; every PNG in
    screenshots/ exactly the pixel size of one declared resolution and within the size limit;
  * with --base: when a committed file under radio/ or i18n/ differs from the base, `version` went up.
    Compared as base...HEAD (the branch's own change); uncommitted files are not seen.

init.lua is read as text with comments removed and simple patterns, never executed: some themes
load suite modules from init.lua, so it cannot be run outside the suite. A computed module name
or an unusual table form is not seen; the review is the second check. A PNG is checked by its
signature, its IHDR chunk and that chunk's CRC, not decoded.
"""

import argparse
import importlib.util
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

# contract_source: where a suite release says which version of the theme contract it keeps.
# contract_page: the page that describes the contract; it writes a field of the state as `state.<name>`.
SUITES = {
    "edgetx": {"resolutions": {"800x480", "480x320", "480x272"}, "luac": "luac5.3",
               "english_table": "src/rfsuite/i18n/en.lua",
               "contract_source": "src/rfsuite/widgets/dashboard/theme_api.lua",
               "contract_page": "docs/developer/dashboard-themes.md"},
    "ethos": {"resolutions": {"800x480", "640x360", "480x320"}, "luac": "luac5.4",
              "english_table": "src/rfsuite/i18n/en.json",
              "contract_source": "src/rfsuite/widgets/dashboard/theme_contract.lua",
              "contract_page": "docs/dashboard-theme-contract.md"},
}
ALWAYS = ("preflight", "inflight", "postflight")
ALLOWED_TOP = {"theme.json", "README.md", "radio", "screenshots", "i18n"}
REQUIRED = {"schema": int, "id": str, "name": str, "description": str, "version": str,
            "maintainers": list, "suite": dict, "resolutions": list, "languages": list,
            "licence": str}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,23}$")
RESERVED = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}
BAD_NAME_RE = re.compile(r'[\\:*?"<>|\x00-\x1f]')
HANDLE_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
VERSION_RE = re.compile(r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}\Z")  # as the updater reads it
# A suite release tag, written in full: snapshot/0.3.0, release/2.3.0-RC2, snapshot/2.3.1-20260908.
SUITE_TAG_RE = re.compile(r"^(?:snapshot|release)/\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?$")
# In the place of the releases, alone, while none has the contract a theme needs (master_problem).
MASTER = "master"
MASTER_LINE = "No release of the suite has what this theme needs yet."
LANGUAGE_RE = re.compile(r"^[a-z]{2}(?:-[a-z]{2})?$")
# A path into the suite's shipped-theme folder: gone once the theme runs from the user folder.
SHIPPED_PATH_RE = re.compile(r"dashboard/themes/")
# EdgeTX: what a theme takes from the suite comes through the argument its files are run with
# (`local suite = ...`), its settings page's context and `state`. These reach past that, into files
# and tables the suite changes without notice. `rfsuite.batteryPick` is part of the contract.
INTERNAL_RES = (
    (re.compile(r"\brfsuite\b(?!\s*\.\s*batteryPick\b)"), "the suite's own table `rfsuite`"),
    (re.compile(r"\b(?:loadScript|loadfile|dofile|require)\b"), "a file loader of its own"),
    (re.compile(r"\b(?:_G|_ENV)\b"), "the global table"),
)
# What a theme may take from the radio's Lua. What is not here is asked for in the suite's repository,
# as CONTRIBUTING.md says, where the same list stands. A table names the functions that may be used of
# it, True means every one.
ALLOWED = {name: None for name in (
    "assert error ipairs next pairs pcall select tonumber tostring type getDateTime getTime LCD_W LCD_H "
    "WHITE BLACK RED GREEN YELLOW BLUE MAGENTA CYAN GREY DARKGREY LIGHTGREY ORANGE BROWN DARKGREEN DARKRED DARKBLUE "
    "COLOR_THEME_PRIMARY1 COLOR_THEME_PRIMARY2 COLOR_THEME_PRIMARY3 "
    "COLOR_THEME_SECONDARY1 COLOR_THEME_SECONDARY2 COLOR_THEME_SECONDARY3 "
    "COLOR_THEME_WARNING COLOR_THEME_DISABLED COLOR_THEME_FOCUS COLOR_THEME_ACTIVE COLOR_THEME_EDIT "
    "XXLSIZE XLSIZE DBLSIZE MIDSIZE STDSIZE SMLSIZE TINSIZE BOLD INVERS "
    "LEFT RIGHT CENTER TOP BOTTOM VCENTER").split()}
ALLOWED.update({"math": True, "string": True, "table": True,
                "lcd": {"RGB", "sizeText"}, "rfsuite": {"batteryPick"}})
# The same for the Ethos suite, whose themes draw with `lcd` themselves; its names were read from Ethos 26.2.1. Constants (`FONT_L`, `CENTERED`,
# `CATEGORY_TELEMETRY_SENSOR`) are free. `form` is for the settings page alone.
# `lcd.loadBitmap` is left out: `suite.image` loads pictures and gives them back.
ETHOS_LCD = set((
    "GREY RGB antialias color darkMode drawAnnulusSector drawBitmap drawCircle drawFilledCircle "
    "drawFilledRectangle drawFilledTriangle drawLine drawMask drawNumber drawPoint drawRectangle drawText "
    "drawTriangle focusStyle font getContrastingColor getFont getTextSize getWindowSize hasFocus "
    "invalidate isSwiping isVisible loadMask pen renderQrCode resetFocusTimeout setClipping "
    "themeColor").split())
ETHOS_ALLOWED = {name: None for name in (
    "assert error ipairs next pairs pcall print select tonumber tostring type collectgarbage").split()}
ETHOS_ALLOWED.update({"math": True, "string": True, "table": True, "utf8": True, "lcd": ETHOS_LCD, "form": True,
                      "os": {"clock", "date", "time"}, "model": {"name", "bitmap"},
                      "system": {"getSource", "getSources", "getLocale", "getVersion", "playTone", "playHaptic"}})
ETHOS_CONSTANT_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
LISTING54_RE = re.compile(r"^\t(\d+)\t\[(\d+|-)\]\t([A-Z0-9]+)\s+([-\dk ]*?)\s*(?:\t; (.*))?$")
LISTING_RE = re.compile(r"^\t(\d+)\t\[(\d+|-)\]\t([A-Z]+)\s+([-\d ]*?)\s*(?:\t; (.*))?$")
LOAD_RE = re.compile(r"(?<![\w.:])suite\s*\.\s*(load|run)\b"
                     r"(?:\s*\(\s*(\"[^\"\\]+\"|'[^'\\]+')\s*([,)])|\s*(\"[^\"\\]+\"|'[^'\\]+'))?")
# A translation marker as a theme may write it: a key alone, or a key with `:upper()`. Both suites'
# resolvers and both updaters read these two, and the shipped themes use no other form. Upper case
# is applied when the marker is replaced (Python's str.upper), which handles every language; Lua's
# string.upper on the radio does not.
MARKER_START = "@i18n("
MARKER_RE = re.compile(r"@i18n\(\s*([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*\)(:upper\(\))?@")
# A marker for a text of the theme's own (i18n/<language>.json). The suite's tables have no `theme`
# at their top, so a key the suite adds later never changes a theme's text.
OWN_PREFIX = "theme."
OWN_KEY_RE = re.compile(r"^[a-z0-9_]{1,48}$")
OWN_TEXT_LIMIT = 200
# Without the space flag of string.format: "100% full" is a text, and nobody writes "% d".
FORMAT_RE = re.compile(r"%(?:%|[-+#0]*\d*(?:\.\d*)?[aAcdeEfgGioqsuxX])")
# What the contract puts on `suite`, in any version. The drawing context has more names than a list here
# should repeat, so of those only the one that is planned and not there yet is refused.
SUITE_FIELDS = {
    "edgetx": {"contract", "path", "dir", "load", "logo", "log"},
    "ethos": {"contract", "path", "dir", "load", "run", "image", "logo", "state", "getSensor", "getSensorStats",
              "getLanding", "getPreference", "savePreference", "themeColors", "resolveThemeColor", "resolveFont",
              "isFullScreen", "drawArc", "drawBoxBackground", "standardHeaderLayout", "standardHeaderBoxes"},
}
# Those that came after version 1, with the version that brought them. A suite of an earlier one does not have them.
SUITE_SINCE = {"edgetx": {"log": 2}, "ethos": {}}
SUITE_USE_RE = re.compile(r"(?<![\w.:])suite\s*\.\s*(\w+)")
# `suite` keeps its name and is not handed on, so that every use of it can be seen.
SUITE_TAKEN_RE = re.compile(r"(?<![\w.:])local\s+suite\s*=\s*\.\.\.")
# On Ethos a file run by `suite.run` is handed more behind it: `local suite, page = ...`.
ETHOS_TAKEN_RE = re.compile(r"(?<![\w.:])local\s+suite(?:\s*,\s*\w+)*\s*=\s*\.\.\.")
SUITE_WHOLE_RE = re.compile(r"(?<![\w:])(?<!(?<!\.)\.)suite\b(?!\s*\.\s*\w)")
LATER_RE = re.compile(r"\bctx\s*\.\s*(saveOptions)\b")
ETHOS_STATE_RE = re.compile(r"(?<![\w.:])suite\s*\.\s*state\s*\.\s*([A-Za-z_]\w*)")
ETHOS_STATE_LOCAL_RE = re.compile(r"\blocal\s+state\s*=\s*suite\s*\.\s*state\b")
# Fields whose string the suite shows to the pilot as it is.
TEXT_FIELD_RE = re.compile(r"(?<!\w)(title|subtitle|label|text)\s*=[\s(]*$")
# Words that are a unit and no text.
UNITS = {"V", "A", "W", "C", "F", "Ah", "mAh", "Wh", "rpm", "dB", "dBm", "m", "km", "cm", "ft", "mph", "mV", "kV", "mA", "mW", "kW", "kWh", "mm", "deg", "ml", "K", "U", "s", "h", "min", "ms", "g", "Hz", "kHz"}
SHOT_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*\.png$")
TESTED_LINE = "Not continuously tested by the Rotorflight team."
MAINTAINED_LINE = "Maintained by Rotorflight."
MAINTAINED = "maintained.json"
# What the updater shows of a theme beside its description: tools/theme_index.py there has the same limits.
ABOUT_LIMIT, CHANGES, CHANGE_LIMIT = 600, 20, 200
# The updater takes 1024 KB, counted with the texts of the language put in (MAX_BYTES in its standalone/themes.py), so
# this leaves room for them. CI.md and CONTRIBUTING.md name the figure.
RADIO_LIMIT = 1000 * 1024
# The largest file `suite.image()` takes on Ethos.
ETHOS_PICTURE_LIMIT = 250 * 1024
RADIO_FILES = 400
UPDATER_NAME_RE = re.compile(r"^(?:installed\.json|\.ds_store|\._.*|.*\.crswap)$", re.IGNORECASE)
RADIO_NAME_RE = re.compile(r"^[\x20-\x7e]{1,200}$")
# A digit or a backslash the text put in would run into: `\1` followed by a text that starts with 2.
ESCAPE_BEFORE_RE = re.compile(r"(?<!\\)(?:\\\\)*\\(?:\d{1,2}|z\s*)?$")
SHOT_LIMIT = 300 * 1024
LICENCES = {"GPL-3.0-only"}


def global_problems(listing, takes_suite=False):
    """Red lines, as (line, message), for what a file takes from the radio's Lua, from the listing
    of `luac -l -l`. Every access to a global is an instruction of its own there: GETTABUP or
    SETTABUP on the upvalue _ENV, with the name as a constant, or in a register the instruction
    before has just loaded it into (a function with more than 256 constants). `takes_suite`: the source
    has its `local suite = ...`."""
    code, held, where, first = [], {}, None, 0
    for line in listing.splitlines():
        m = LISTING_RE.match(line)
        if m:
            # The listing leaves out the second half of a very long SETLIST, and numbers go on.
            while len(code) < first + int(m.group(1)):
                code.append(("", "-", [], ""))
            code.append((m.group(2), m.group(3), [int(x) for x in m.group(4).split()], m.group(5) or ""))
        elif line.startswith(("main ", "function ")):
            code.append(("", "", [], ""))  # nothing is carried from one function into the next
            first, where = len(code) - 1, None
        elif line.startswith("locals "):
            where = "locals"
        elif line.startswith("upvalues "):
            where = None
        elif where:
            # A local variable and the instructions it stands for: `<n> <name> <from> <to>`. The
            # variables of a moment fill the registers from 0. A loop has some of its own, with names
            # such as `(for index)`.
            m = re.match(r"\t\d+\t[^\t]+\t(\d+)\t(\d+)$", line)
            if m:
                for at in range(first + int(m.group(1)), first + int(m.group(2))):
                    held[at] = held.get(at, 0) + 1
    main_end = next((i for i in range(1, len(code)) if not code[i][1]), len(code))
    if not any(op for _, op, _, _ in code):
        return [("?", "the compiler's listing could not be read")]

    def loaded(at, register):
        """The string the instruction before `at` loads into `register`, or None."""
        _, op, args, note = code[at - 1]
        m = re.match(r'"(.*)"$', note)
        return m.group(1) if op == "LOADK" and args[:1] == [register] and m else None
    out = []
    for i, (line, op, args, note) in enumerate(code):
        if op == "VARARG" and i < main_end and takes_suite:
            takes_suite = False
        elif op == "VARARG" and i < main_end:
            out.append((line, "takes what the suite hands the file by another way than `local suite = ...`"))
        if op in ("GETUPVAL", "SETUPVAL") and note == "_ENV":
            out.append((line, "takes the table of globals itself (`_ENV`)"))
        elif op == "SETUPVAL" and note == "suite":
            out.append((line, "sets `suite` to something else"))
        elif op == "SETTABUP" and note.split(" ")[0] == "_ENV":
            m = re.match(r'_ENV "(\w+)"', note) if args[1] < 0 else None
            out.append((line, f"sets the global `{m.group(1) if m else loaded(i, args[1]) or loaded(i - 1, args[1]) or '?'}`; "
                              "make it `local`"))
        elif op == "GETTABUP" and note.split(" ")[0] == "_ENV":
            m = re.match(r'_ENV "(.*)"$', note)
            name = m.group(1) if m else loaded(i, args[2])
            if name is None:
                out.append((line, "takes a global by a name made at run time"))
            elif name not in ALLOWED:
                out.append((line, f"uses `{name}`, which a theme may not take from the radio"))
            elif ALLOWED[name] is not None:
                # The next instruction has to take one function out of the table; anything else
                # hands the table on, or writes into it.
                at, member = i + 1, None
                if code[at][1] == "LOADK":
                    at += 1
                _, nop, nargs, nnote = code[at]
                kept = args[0] < held.get(i + 1, 0)  # a local variable holds the table from here on
                if nop == "GETTABLE" and nargs[1] == args[0] and not kept:
                    k = re.match(r'"(.*)"$', nnote)
                    member = k.group(1) if k else loaded(at, nargs[2])
                if member is None and ALLOWED[name] is True and taken_by_register(code, i, args[0], held):
                    continue  # one function of it, by a name made at run time
                if member is None:
                    out.append((line, f"uses `{name}` whole; write `{name}.<name>` where it is needed"))
                elif ALLOWED[name] is not True and member not in ALLOWED[name]:
                    out.append((line, f"uses `{name}.{member}`, which a theme may not take from the radio"))
    return out


def global_problems_ethos(listing, filename, takes_suite=False):
    """What global_problems() says, from the listing of Lua 5.4. An instruction that takes a member out of
    a table names it there: GETFIELD."""
    code, out = [], []
    for line in listing.splitlines():
        m = LISTING54_RE.match(line)
        if m:
            code.append((m.group(2), m.group(3), m.group(4).split(), m.group(5) or ""))
        elif line.startswith(("main ", "function ")):
            code.append(("", "", [], ""))
    if len(code) < 2:
        return [("?", "the compiler's listing could not be read")]
    code.extend([("", "", [], "")] * 6)

    def in_register(at):
        """The name an instruction loads into a register. In a function with more than 255 constants the
        ones behind stand there instead of in the instruction that uses them."""
        m = re.match(r'"(.*)"$', code[at][3]) if code[at][1] == "LOADK" else None
        return m.group(1) if m else None
    main_end = next(i for i in range(1, len(code)) if not code[i][1])
    for i, (line, op, args, note) in enumerate(code):
        if op == "VARARG" and i < main_end:
            if not takes_suite:
                out.append((line, "takes what the suite hands the file by another way than `local suite = ...`"))
            takes_suite = False
        m = re.match(r'_ENV "(.*?)"(?: |$)', note)
        if op == "SETTABUP" and note.startswith("_ENV"):
            out.append((line, f"sets the global `{m.group(1) if m else '?'}`; make it `local`"))
            continue
        name, at = m.group(1) if m and op == "GETTABUP" else None, i + 1
        if op in ("GETUPVAL", "SETUPVAL") and note == "_ENV":
            named = in_register(i + 1)
            if named and any(c[1] == "SETTABLE" and c[2][:1] == args[:1] for c in code[i + 2:i + 5]):
                out.append((line, f"sets the global `{named}`; make it `local`"))
                continue
            if op == "SETUPVAL" or not named or code[i + 2][1] != "GETTABLE":
                out.append((line, "takes the table of globals itself (`_ENV`)"))
                continue
            name, at, args = named, i + 3, code[i + 2][2]
        if name is None or ETHOS_CONSTANT_RE.match(name):
            continue
        if name not in ETHOS_ALLOWED:
            out.append((line, f"uses `{name}`, which a theme may not take from the radio"))
        elif name == "form" and filename != "configure.lua":
            out.append((line, "uses `form` outside configure.lua"))
        elif isinstance(ETHOS_ALLOWED[name], set):
            _, nop, nargs, nnote = code[at]
            member = None
            if nop == "GETFIELD" and nargs[1:2] == args[:1]:
                member = nnote.strip('"')
            elif code[at + 1][1] == "GETTABLE" and code[at + 1][2][1:2] == args[:1]:
                member = in_register(at)
            if not member:
                out.append((line, f"uses `{name}` whole; write `{name}.<name>` where it is needed"))
            elif member not in ETHOS_ALLOWED[name]:
                out.append((line, f"uses `{name}.{member}`, which a theme may not take from the radio"))
    return out


def taken_by_register(code, at, register, held):
    """Whether the table that instruction `at` loads into `register` is next used to take one member
    out of it, by a name in another register. What stands between may only work out that name, in
    registers above."""
    for j in range(at + 1, len(code)):
        _, op, args, _ = code[j]
        if register < held.get(j, 0):
            return False  # a local variable holds the table
        if op == "GETTABLE" and args[1] == register and args[2] != register:
            return True
        # A name chosen by a condition (`up and "ceil" or "floor"`): these compare and jump, and what
        # they read may be any register but this one.
        if op == "JMP" or op == "TEST" and args[0] != register or \
                op in ("EQ", "LT", "LE") and register not in args[1:]:
            continue
        if op == "TESTSET" and args[0] > register and args[1] != register:
            continue  # `key or "floor"`, with the key in a local variable; the last operand is a flag
        # The other operands of these are counts, constants or upvalues, no registers.
        others = [] if op in ("LOADK", "LOADNIL", "LOADBOOL", "GETUPVAL", "NEWTABLE", "SETLIST", "CLOSURE", "CALL") \
            else args[2:] if op == "GETTABUP" else args[1:]
        if len(args) < 2 or args[0] <= register or register in others:
            return False
    return False


def suite_handed_on(bare, taken=SUITE_TAKEN_RE):
    """Whether `suite` stands anywhere but in its `local suite = ...`, as `suite.<name>`, or as the key
    of an entry in a table constructor (`{ suite = "x" }`), which is no use of the variable. `bare` is
    Lua source without comments and with its strings blanked."""
    bare = taken.sub("", bare)
    for m in SUITE_WHOLE_RE.finditer(bare):
        before = bare[:m.start()].rstrip()
        if re.match(r"\s*=(?!=)", bare[m.end():]) and before[-1:] in ("{", ",", ";"):
            open_brackets = []
            for c in before:
                if c in "({[":
                    open_brackets.append(c)
                elif c in ")}]" and open_brackets:
                    open_brackets.pop()
            if open_brackets[-1:] == ["{"]:
                continue
        return True
    return False


def load_problems(code, radio):
    """Red lines for `suite.load` and `suite.run`: the file is a plain string, so that the check and a reader see
    which one it is, and it is one of the theme's own."""
    out = []
    spans = string_spans(code)
    for m in LOAD_RE.finditer(code):
        if any(a < m.start() < b for a, b, _ in spans):
            continue  # the words in a text
        name = (m.group(2) or m.group(4) or "")[1:-1]
        if m.group(1) == "load" and m.group(3) == ",":
            out.append("`suite.load` takes the name of the file alone")
        elif not name:
            out.append(f"`suite.{m.group(1)}` takes the name of the file as a plain string")
        elif {"", ".", ".."} & set(name.split("/")) or not os.path.isfile(os.path.join(radio, *name.split("/"))):
            out.append(f"`suite.{m.group(1)}({name!r})`: there is no such file in radio/")
    return out


def png_size(path):
    """(width, height) of a PNG whose signature, IHDR chunk and CRC are right, else None."""
    with open(path, "rb") as f:
        head = f.read(33)
    if len(head) < 33 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[8:16] != b"\x00\x00\x00\x0dIHDR":
        return None
    if struct.unpack(">I", head[29:33])[0] != zlib.crc32(head[12:29]) & 0xFFFFFFFF:
        return None
    return struct.unpack(">II", head[16:24])


def png_whole(path):
    """Whether a PNG goes on in whole chunks to its IEND, and ends there."""
    with open(path, "rb") as f:
        data = f.read()
    pos = 8
    while pos + 12 <= len(data):
        length, kind = struct.unpack(">I", data[pos:pos + 4])[0], data[pos + 4:pos + 8]
        pos += 12 + length
        if kind == b"IEND":
            return pos == len(data)
    return False


def strip_lua_comments(text):
    """Removes Lua comments (line and long-bracket), leaving strings alone."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("--", i):
            m = re.match(r"--\[(=*)\[", text[i:])
            if m:
                end = text.find("]" + m.group(1) + "]", i)
                i = n if end < 0 else end + len(m.group(1)) + 2
            else:
                end = text.find("\n", i)
                i = n if end < 0 else end
        elif c == "[" and re.match(r"\[(=*)\[", text[i:]):
            m = re.match(r"\[(=*)\[", text[i:])
            end = text.find("]" + m.group(1) + "]", i)
            stop = n if end < 0 else end + len(m.group(1)) + 2
            out.append(text[i:stop])
            i = stop
        else:
            out.append(c)
            i += 1
    return "".join(out)


def string_spans(text):
    """(start, end, quote) of every string literal in Lua source without comments."""
    spans, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                if text[j] == "\\" and text[j + 1:j + 2] == "z":
                    # `\z` skips the white space after it, line breaks included.
                    j += 2
                    while j < n and text[j] in " \t\r\n\f\v":
                        j += 1
                else:
                    # Any other escape, an escaped line break included, takes two characters.
                    j += 2 if text[j] == "\\" else 1
            spans.append((i, j, c))
            i = j + 1
        elif c == "[" and re.match(r"\[(=*)\[", text[i:]):
            m = re.match(r"\[(=*)\[", text[i:])
            end = text.find("]" + m.group(1) + "]", i)
            stop = n if end < 0 else end + len(m.group(1)) + 2
            spans.append((i, stop, "["))
            i = stop
        else:
            i += 1
    return spans


def without_strings(text):
    """The source with the inside of every string literal blanked."""
    out, last = [], 0
    for start, end, _ in string_spans(text):
        out.append(text[last:start + 1])
        last = max(end, start + 1)
    out.append(text[last:])
    return "".join(out)


def marker_problems(text):
    """Red lines for translation markers that are not an accepted form inside one double-quoted
    string, and (key, upper) of the ones that are. `text` is Lua source with comments removed."""
    problems, keys = [], []
    spans = string_spans(text)
    # The resolvers find a marker whatever its case, so every spelling is looked at here.
    for found in re.finditer(re.escape(MARKER_START), text, re.IGNORECASE):
        pos = found.start()
        span = next(((a, b, k) for a, b, k in spans if a < pos < b), None)
        m = MARKER_RE.match(text, pos)
        shown = text[pos:pos + 48].split("\n")[0]
        if found.group(0) != MARKER_START:
            problems.append(f"translation marker not written in lower case as {MARKER_START!r}: {shown!r}")
        elif span is None or span[2] != '"':
            problems.append(f"translation marker outside a double-quoted string: {shown!r}")
        elif not m or m.end() > span[1]:
            problems.append(f"translation marker is not one of the two accepted forms, "
                            f"@i18n(<key>)@ or @i18n(<key>):upper()@: {shown!r}")
        elif ESCAPE_BEFORE_RE.search(text[span[0] + 1:pos]):
            problems.append(f"translation marker right after a backslash, \\z or a short number escape: {shown!r}")
        elif text.lower().startswith(MARKER_START, m.end() - 1):
            problems.append(f"two translation markers share one '@'; each has its own: {shown!r}")
        else:
            keys.append((m.group(1), bool(m.group(2))))
    return problems, keys


def plain_text_problems(text, filename):
    """Red lines for a plain string with letters in a field the suite shows as it is. `text` is Lua
    source with comments removed. configure.lua is left out: its `label` and `group` are key names
    the suite resolves itself, with an English `fallback` beside them."""
    if filename.lower() == "configure.lua":
        return []
    out = []
    for a, b, quote in string_spans(text):
        if not TEXT_FIELD_RE.search(text[max(0, a - 40):a]):
            continue
        value = text[a + 1:b]
        # A format such as %.1f is no word.
        if set(re.findall(r"[A-Za-z]+", re.sub(r"%[-+#0-9.]*[aAcdeEfgGioqsuxX%]", " ", value))) - UNITS and MARKER_START not in value:
            field = TEXT_FIELD_RE.search(text[max(0, a - 40):a]).group(1)
            out.append(f"'{field}' is plain text ({value[:40]!r}); text a pilot reads is a translation marker")
    return out


def language_table(suite, lang):
    """The repository path of the suite's table for `lang` (en.lua -> de.lua, en.json -> de.json)."""
    english = SUITES[suite]["english_table"]
    return english.rsplit("/", 1)[0] + "/" + lang + "." + english.rsplit(".", 1)[1]


def raw_leaf(tree, dotted):
    """The table entry at a dotted key, as stored (a string, or an Ethos entry object), or None."""
    node = tree
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def check_keys(markers, suite, suite_root, languages=()):
    """Looks every marker's key up in the suite's English table with the suite's own resolver
    code (its `load_translations` and `resolve_key`), literally: no alias the resolver may apply.
    Then, for every language in `languages` other than English, the key must have a real
    translation in that language's table: on EdgeTX the key is in the table (a missing key falls
    back to English); on Ethos the entry is there, carries a non-empty `translation` and is not
    marked `needs_translation`. `markers` are (key, upper) tuples. Returns red lines; an empty
    list means every marker resolves cleanly in every declared language."""
    resolver = os.path.join(suite_root, ".vscode", "scripts", "resolve_i18n_tags.py")
    table = os.path.join(suite_root, *SUITES[suite]["english_table"].split("/"))
    for path in (resolver, table):
        if not os.path.isfile(path):
            return [f"key check could not run: {path} is missing in --suite-root"]
    try:
        spec = importlib.util.spec_from_file_location("suite_resolver", resolver)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tree = module.load_translations(pathlib.Path(table))
        keys = sorted({k for k, _ in markers})
        out = []
        for key in keys:
            if module.resolve_key(tree, key) is None:
                out.append(f"translation key {key!r} is not in the suite's English table ({SUITES[suite]['english_table']})")
        for lang in languages:
            if lang == "en":
                continue
            rel = language_table(suite, lang)
            path = os.path.join(suite_root, *rel.split("/"))
            if not os.path.isfile(path):
                out.append(f"language {lang!r}: the suite has no table {rel} at this version")
                continue
            lang_tree = module.load_translations(pathlib.Path(path))
            missing = []
            for key in keys:
                leaf = raw_leaf(lang_tree, key)
                if isinstance(leaf, dict):
                    ok = (isinstance(leaf.get("translation"), str) and leaf["translation"].strip() != ""
                          and leaf.get("needs_translation") is not True)
                else:
                    ok = leaf is not None and module.resolve_key(lang_tree, key) is not None
                if not ok:
                    missing.append(key)
            if missing:
                out.append(f"language {lang!r} is declared, but {rel} has no translation for "
                           f"{len(missing)} key(s): {', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''}")
    except Exception as e:  # the suite's code at some tag: report, never crash
        return [f"key check could not run: the suite's resolver failed: {type(e).__name__}: {e}"]
    return out


def no_key_twice(items):
    """For json.load: an object with a key twice is an error; it would keep the last one silently."""
    seen = set()
    for k, _ in items:
        if k in seen:
            raise ValueError(f"the key {k!r} stands there twice")
        seen.add(k)
    return dict(items)


def own_texts(folder):
    """The theme's own texts as {language: {key: text}}, and red lines for files that are not in
    the form the updater reads."""
    base, tables, out = os.path.join(folder, "i18n"), {}, []
    if not os.path.isdir(base) or os.path.islink(base):
        return tables, out

    for name in sorted(os.listdir(base)):
        rel, path = "i18n/" + name, os.path.join(base, name)
        lang = name[:-5] if name.endswith(".json") else ""
        if not LANGUAGE_RE.match(lang) or not os.path.isfile(path) or os.path.islink(path):
            out.append(f"{rel}: i18n/ holds one file per language, named like en.json or pt-br.json")
            continue
        try:
            with open(path, encoding="utf-8") as f:
                table = json.load(f, object_pairs_hook=no_key_twice)
        except ValueError as e:
            out.append(f"{rel} cannot be read as JSON in UTF-8: {e}")
            continue
        if not isinstance(table, dict):
            out.append(f"{rel} is not an object of keys and texts")
            continue
        tables[lang] = {}
        for key, text in table.items():
            if not OWN_KEY_RE.match(key):
                out.append(f"{rel}: the key {key!r} must match ^[a-z0-9_]+$, at most 48 characters, without {OWN_PREFIX!r}")
            elif not isinstance(text, str) or not text.strip():
                out.append(f"{rel}: {key!r} has no text")
            elif len(text) > OWN_TEXT_LIMIT:
                out.append(f"{rel}: {key!r} is {len(text)} characters long, over the {OWN_TEXT_LIMIT} limit")
            elif re.search(r"[\x00-\x09\x0b-\x1f\x7f]", text):
                out.append(f"{rel}: {key!r} holds a control character; only a line break is accepted")
            elif any("\ud800" <= c <= "\udfff" for c in text):
                out.append(f"{rel}: {key!r} holds half a character (\\ud800 to \\udfff)")
            elif MARKER_START in text.lower():
                out.append(f"{rel}: {key!r} holds a translation marker; a text is put in as it stands")
            else:
                tables[lang][key] = text
    return tables, out


def check_own_texts(folder, used, languages, uppers=frozenset()):
    """Red lines for the theme's own texts against the keys the code uses (`used`, without the
    prefix, `uppers` the ones put in in capitals) and the languages theme.json lists."""
    tables, out = own_texts(folder)
    if out:
        return out  # a file that is not understood would only make every line below wrong
    english = tables.get("en", {})
    if "en" not in tables and (used or tables):
        return ["i18n/en.json is missing: English is required for a theme with texts of its own"]
    for key in sorted(used - set(english)):
        out.append(f"the text {OWN_PREFIX + key!r} is not in i18n/en.json")
    for lang, table in sorted(tables.items()):
        for key in sorted(set(table) & set(english)):
            # A text with a % sequence goes through string.format, and there a lone % is an error.
            if FORMAT_RE.search(english[key]) and "%" in FORMAT_RE.sub("", table[key]):
                out.append(f"i18n/{lang}.json: {key!r} goes through string.format; a per cent sign is written %% there")
    for key in sorted(uppers & set(english)):
        if any(x != x.upper() for x in FORMAT_RE.findall(english[key])):
            out.append(f"{OWN_PREFIX + key!r} is put in with :upper(), which breaks its % sequence")
    for key in sorted(set(english) - used):
        out.append(f"i18n/en.json: no file uses {key!r}")
    for lang, table in sorted(tables.items()):
        for key in sorted(set(table) - set(english)):
            out.append(f"i18n/{lang}.json: {key!r} is not in i18n/en.json")
        for key in sorted(set(table) & set(english)):
            if FORMAT_RE.findall(table[key]) != FORMAT_RE.findall(english[key]):
                out.append(f"i18n/{lang}.json: {key!r} does not have the % sequences of the English text")
    for lang in languages:
        missing = sorted(set(english) - set(tables.get(lang, {})))
        if missing:
            out.append(f"language {lang!r} is declared, but i18n/{lang}.json has no text for "
                       f"{len(missing)} key(s): {', '.join(missing[:8])}{' ...' if len(missing) > 8 else ''}")
    return out


def init_facts(text):
    """What the checks need from init.lua, read as text without comments. An entry inside a string is a
    text and none of the manifest, and a first line with a # is none of Lua's."""
    code = strip_lua_comments(re.sub(r"\A#[^\n]*", "", text))
    spans = string_spans(code)

    def entry(pattern):
        pattern, m = re.compile(pattern), None
        while True:
            m = pattern.search(code, m.start() + 1 if m else 0)
            if not m or not any(start < m.start() < end for start, end, _ in spans):
                return m

    def field(key):
        m = entry(r"(?<![\w.])" + key + r"""\s*=\s*(?:"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)')""")
        if not m:
            return None
        return m.group(1) if m.group(1) is not None else m.group(2)
    number = entry(r"(?<![\w.])contract\s*=\s*(\d+)\s*[,;}\n]")
    # Lua takes the last of two entries, and this would name the first.
    if len([m for m in re.finditer(r"(?<![\w.])contract\s*=(?!=)", code) if not any(a < m.start() < b for a, b, _ in spans)]) > 1:
        number = None
    return {"files": [f for f in map(field, ("preflight", "armed", "inflight", "postflight", "offline", "configure")) if f is not None], "name": field("name"), "preflight": field("preflight"), "contract": int(number.group(1)) if number else None}


STATE_RE = re.compile(r"(?<![\w.:])state\s*\.\s*([A-Za-z_]\w*)")


def state_problems(used, suite, suite_root):
    """Red lines for fields of `state` the suite's page does not describe. `used`: {name: file}."""
    page = SUITES[suite]["contract_page"]
    try:
        with open(os.path.join(suite_root, *page.split("/")), encoding="utf-8") as f:
            described = set(STATE_RE.findall(f.read()))
    except OSError:
        return [f"the fields of `state` could not be checked: {page} is missing in --suite-root"]
    return [f"{used[name]} reads `state.{name}`, which the suite's page on the theme contract does not describe"
            for name in sorted(set(used) - described)]


def contract_in(source):
    """The version of the theme contract the text of a `contract_source` names, 0 for none."""
    m = re.search(r"^local CONTRACT = (\d+)\s*$", source, re.M)
    return int(m.group(1)) if m else 0


def suite_contract(suite_root, suite="edgetx"):
    """The version of the theme contract at a checkout of the suite, 0 where it has none."""
    try:
        with open(os.path.join(suite_root, *SUITES[suite]["contract_source"].split("/")), encoding="utf-8") as f:
            return contract_in(f.read())
    except OSError:
        return 0


def master_problem(suite_root, suite, needed, tags):
    """Why a theme that needs version `needed` of the theme contract cannot be tested on the suite's master, None
    when it can: one of the releases `tags`, the oldest first, has that version or a later one."""
    def git(*args):  # what cannot be read raises, so that it does not pass for a release without a contract
        return subprocess.run(["git", "-C", suite_root, *args], check=True, capture_output=True, text=True, encoding="utf-8").stdout

    for tag in reversed(tags):
        place = git("ls-tree", f"refs/tags/{tag}", SUITES[suite]["contract_source"]).split()
        if not place:
            continue
        has = contract_in(git("cat-file", "blob", place[2]))
        if not has:
            return f"'suite.tested' names the master, but which version of the theme contract {tag} has cannot be read"
        if type(needed) is int and has >= needed:
            return (f"'suite.tested' names the master, but {tag} has version {has} of the theme contract: "
                    "run the theme on that release and name it instead")
    return None


def version_key(version):
    """Its three numbers, None for what is no version."""
    return tuple(map(int, version.split("."))) if isinstance(version, str) and VERSION_RE.match(version) else None


def line_problem(text, limit):
    """What is wrong with a text the updater shows as one line of plain text, None if nothing is."""
    if not isinstance(text, str) or not text.strip() or len(text) > limit:
        return f"must be a text of 1 to {limit} characters"
    if re.search(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\ud800-\udfff]", text):
        return "holds a control character, such as a line break, or half a character (\\ud800 to \\udfff)"
    return None


def changes_problem(changes, version):
    """What is wrong with `changes`, None if nothing is."""
    if not isinstance(changes, list) or not 0 < len(changes) <= CHANGES or not all(isinstance(x, dict) for x in changes):
        return f"must be a list of 1 to {CHANGES} entries, each with a 'version' and a 'text'"
    keys = [version_key(x.get("version")) for x in changes]
    if None in keys:
        return f"entry {keys.index(None) + 1}: 'version' must be MAJOR.MINOR.PATCH"
    for at, entry in enumerate(changes, 1):
        wrong = line_problem(entry.get("text"), CHANGE_LIMIT)
        if wrong:
            return f"entry {at}: 'text' {wrong}"
    if changes[0]["version"] != version:
        return f"must begin with the theme's version, {version!r}"
    if keys != sorted(set(keys), reverse=True):
        return "must go from the newest version to the oldest, none twice"
    return None


def page_problems(page, said):
    """The theme's page against `about` and `changes` of its theme.json, where these texts are written, as far as
    `said` has them. Where a line is wrapped and the number of spaces do not count."""
    def pieces(text):  # the paragraphs and the items of a list
        return [" ".join(x.split()) for x in re.split(r"^ {0,3}- |\n\s*\n", text, flags=re.M) if x.strip()]

    before, *parts = re.split(r"^ {0,3}(##?)(?![^ \t\n])(.*)$", page, flags=re.M)  # then the marks, the heading and what stands under it, in turn
    parts = [(marks, re.sub(r"(^|[ \t]+)#+$", "", name.strip()), text) for marks, name, text in zip(*[iter(parts)] * 3)]
    titled = parts and parts[0][0] == "#" and parts[0][1] and not before.strip()
    opening = re.split(r"\n\s*\n", parts[0][2].strip())[0] if titled else ""
    under = [text for marks, name, text in parts if (marks, name) == ("##", "Changes")]
    wanted = [("the first paragraph under the title", "about", opening, said.get("about")),
              ("what stands under the one heading '## Changes'", "changes", under[0] if len(under) == 1 else "",
               "\n".join(f"- **{x['version']}** {x['text']}" for x in said.get("changes", ())) or None)]
    return [f"README.md: {where} is not {field!r} of theme.json. It has to be:\n{text}"
            for where, field, there, text in wanted if text and pieces(there) != pieces(text)]


def check_theme(folder, suite, luac, base_ref, repo_root, problems, suite_root=None, internals=True,
                maintained=()):
    cfg = SUITES[suite]
    tid = os.path.basename(os.path.normpath(folder))

    def bad(msg):
        problems.append(f"{tid}: {msg}")

    for name in sorted(os.listdir(folder)):
        if name not in ALLOWED_TOP:
            bad(f"'{name}' does not belong in a theme folder (allowed: {', '.join(sorted(ALLOWED_TOP))})")
    for base, dirs, files in os.walk(folder):
        for name in dirs + files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, folder).replace(os.sep, "/")
            if os.path.islink(path):
                bad(f"{rel} is a symbolic link; only plain files and folders are accepted")
            if BAD_NAME_RE.search(name):
                bad(f"{rel}: the name holds a character a radio card or Windows refuses")
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(base, d))]

    manifest_path = os.path.join(folder, "theme.json")
    if not os.path.isfile(manifest_path):
        bad("theme.json is missing")
        return None
    try:
        with open(manifest_path, encoding="utf-8") as f:
            m = json.load(f, object_pairs_hook=no_key_twice)
    except (ValueError, UnicodeDecodeError) as e:
        bad(f"theme.json is not valid JSON: {e}")
        return None
    if not isinstance(m, dict):
        bad("theme.json is not an object")
        return None

    def get(key, typ):
        v = m.get(key)
        return v if isinstance(v, typ) and not (typ is int and isinstance(v, bool)) else None

    for key, typ in REQUIRED.items():
        if key not in m:
            bad(f"theme.json has no '{key}'")
        elif get(key, typ) is None:
            bad(f"theme.json '{key}' must be a {typ.__name__}")
    if m.get("schema") != 1:
        bad("theme.json 'schema' must be 1")
    if m.get("id") != tid:
        bad(f"theme.json 'id' ({m.get('id')!r}) differs from the folder name")
    if os.path.islink(os.path.normpath(folder)):
        bad("the theme's folder is a symbolic link; only plain files and folders are accepted")
    if not ID_RE.match(tid):
        bad("the id must match ^[a-z0-9][a-z0-9-]{1,23}$")
    if tid in RESERVED:
        bad("the id is a name Windows reserves")
    name = get("name", str)
    for field, value, limit in (("name", name, 24), ("description", get("description", str), 120)):
        wrong = value is not None and line_problem(value, limit)
        if wrong:
            bad(f"{field!r} {wrong}")
    if name is not None and re.search(r'["\\]', name):
        bad("'name' holds a quote or a backslash")
    version = get("version", str)
    if version is not None and not VERSION_RE.match(version):
        bad("'version' must be MAJOR.MINOR.PATCH")
    said = {}  # what the theme's page has to say too
    for field, problem in (("about", lambda x: line_problem(x, ABOUT_LIMIT)), ("changes", lambda x: changes_problem(x, version))):
        if field in m:
            wrong = problem(m[field])
            if wrong:
                bad(f"{field!r} {wrong}")
            else:
                said[field] = m[field]
    maint = get("maintainers", list)
    if maint is not None and (not maint or not all(isinstance(h, str) and HANDLE_RE.match(h) for h in maint)):
        bad("'maintainers' must list at least one GitHub handle, without '@'")
    tested = (get("suite", dict) or {}).get("tested")
    on_master = tested == [MASTER]  # whether it may is a matter of the suite's releases: suite_checks.py
    if not on_master and not (isinstance(tested, list) and tested and all(isinstance(v, str) and SUITE_TAG_RE.match(v) for v in tested)):
        bad("'suite.tested' must list at least one suite release tag, written in full, such as "
            f"snapshot/0.3.0 or release/2.3.0-RC2, or {MASTER!r} alone while no release has the contract the theme needs")
    elif len(set(tested)) != len(tested):
        bad("'suite.tested' lists a release twice")
    res = []
    for r in get("resolutions", list) or []:
        if isinstance(r, str) and r in cfg["resolutions"]:
            res.append(r)
        else:
            bad(f"resolution {r!r} is not one this suite supports ({', '.join(sorted(cfg['resolutions']))})")
    if not res:
        bad("'resolutions' must list at least one supported screen size")
    languages = get("languages", list)
    if languages is not None:
        if not all(isinstance(x, str) and LANGUAGE_RE.match(x) for x in languages):
            bad("'languages' must list language codes such as en, de or pt-br")
            languages = [x for x in languages if isinstance(x, str) and LANGUAGE_RE.match(x)]
        elif "en" not in languages:
            bad("'languages' must include 'en'")
        if len(set(languages)) != len(languages):
            bad("'languages' lists a language twice")
    if get("licence", str) not in LICENCES:
        bad(f"'licence' must be one of {sorted(LICENCES)}")
    if m.get("status", "active") not in ("active", "unmaintained"):
        bad("'status' must be 'active' or 'unmaintained'")

    radio = os.path.join(folder, "radio")
    facts = {}
    if not os.path.isdir(radio) or os.path.islink(radio):
        bad("radio/ is missing")
    else:
        init_path = os.path.join(radio, "init.lua")
        if not os.path.isfile(init_path):
            bad("radio/init.lua is missing")
        else:
            with open(init_path, encoding="utf-8", errors="replace") as f:
                facts = init_facts(f.read())
            if facts.get("name") != name:
                bad(f"name in init.lua ({facts.get('name')!r}) differs from theme.json ({name!r})")
            for file in facts["files"]:
                if re.search(r"[\\:]|^/|(?:^|/)\.\.?(?:/|$)", file) or not os.path.isfile(os.path.join(radio, file)):
                    bad(f"init.lua names {file!r}, which is no file in radio/")
            if internals:
                contract = m.get("contract")
                if type(contract) is not int or contract < 1:
                    bad("theme.json: 'contract' must be the version of the suite's theme contract the theme needs, a whole number from 1")
                elif facts["contract"] != contract:
                    bad(f"contract in init.lua ({facts['contract']}) differs from theme.json ({contract})")
                elif suite_root and suite_contract(suite_root, suite) < contract:
                    bad(f"needs version {contract} of the theme contract, the suite keeps {suite_contract(suite_root, suite) or 'none'}")
        size = count = 0
        keys_used = []
        state_used, suite_used = {}, {}
        largest = max((tuple(map(int, r.split("x"))) for r in res), default=None)
        for base, dirs, files in os.walk(radio):
            dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(base, d))]
            for fn in dirs + files:
                rel = os.path.relpath(os.path.join(base, fn), folder).replace(os.sep, "/")
                if not RADIO_NAME_RE.match(rel[len("radio/"):]):
                    bad(f"{rel}: names in radio/ are printable ASCII, at most 200 characters with the folder")
                if UPDATER_NAME_RE.match(fn):
                    bad(f"{rel}: the updater leaves out a theme with such a name (installed.json, .DS_Store, ._*, *.crswap)")
            for fn in files:
                path = os.path.join(base, fn)
                if os.path.islink(path):
                    continue
                size += os.path.getsize(path)
                count += 1
                rel = os.path.relpath(path, folder).replace(os.sep, "/")
                with open(path, "rb") as f:
                    first = f.read(1)
                if first == b"\x1b":
                    bad(f"{rel} is a compiled Lua chunk; only source is accepted")
                low = fn.lower()
                if not low.endswith((".lua", ".png")):
                    bad(f"{rel}: this file type is not accepted (Lua source and PNG pictures)")
                if low.endswith(".png"):
                    dims = png_size(path)
                    if dims is None:
                        bad(f"{rel} is not a valid PNG file")
                    elif largest and (dims[0] > largest[0] or dims[1] > largest[1]):
                        bad(f"{rel} is {dims[0]}x{dims[1]}, larger than the largest declared screen")
                    if suite == "ethos" and os.path.getsize(path) > ETHOS_PICTURE_LIMIT:
                        bad(f"{rel} is {os.path.getsize(path)} bytes, over the {ETHOS_PICTURE_LIMIT} that `suite.image` takes")
                if low.endswith(".lua") and first != b"\x1b":
                    with open(path, "rb") as f:
                        raw = f.read()
                    source = raw.decode("utf-8", errors="replace")
                    if source.encode("utf-8") != raw:
                        bad(f"{rel} is not written in UTF-8")
                    # Lua ends a line at a lone carriage return as well.
                    source = source.replace("\r\n", "\n").replace("\r", "\n")
                    code = strip_lua_comments(source)
                    if source.lower().count(MARKER_START) != code.lower().count(MARKER_START):
                        bad(f"{rel}: translation marker in a comment; a text put in there can end the comment")
                    if SHIPPED_PATH_RE.search(code):
                        bad(f"{rel} names a path into the suite's shipped-theme folder ('dashboard/themes/'); "
                            "load the theme's own files from the user theme folder")
                    if internals:
                        bare = without_strings(code)
                        for pattern, what in INTERNAL_RES:
                            if pattern.search(bare):
                                bad(f"{rel} uses {what}; take what the theme needs from the suite's theme contract "
                                    "(`suite` and the settings page's context)")
                        if suite == "ethos" and fn != "configure.lua" and re.search(r"\bsuite\s*\.\s*savePreference\b", bare):
                            bad(f"{rel}: `suite.savePreference` is there in configure.lua alone")
                        # On Ethos the state is `suite.state`, or a local variable that was given it.
                        found = STATE_RE.findall(bare) if suite == "edgetx" or ETHOS_STATE_LOCAL_RE.search(bare) else []
                        for used in found + (ETHOS_STATE_RE.findall(bare) if suite == "ethos" else []):
                            state_used.setdefault(used, rel)
                        for msg in load_problems(code, radio):
                            bad(f"{rel}: {msg}")
                        for used in sorted(set(SUITE_USE_RE.findall(bare))):
                            suite_used.setdefault(used, rel)
                            if used not in SUITE_FIELDS[suite]:
                                bad(f"{rel}: the theme contract has no `suite.{used}`")
                        if suite_handed_on(bare, SUITE_TAKEN_RE if suite == "edgetx" else ETHOS_TAKEN_RE):
                            bad(f"{rel} hands `suite` on or renames it; write `suite.<name>` where it is needed")
                        for used in sorted(set(LATER_RE.findall(bare))):
                            bad(f"{rel}: the theme contract has no `ctx.{used}`")
                    marker_bad, marker_keys = marker_problems(code)
                    for msg in marker_bad + plain_text_problems(code, fn):
                        bad(f"{rel}: {msg}")
                    keys_used.extend(marker_keys)
                if low.endswith(".lua") and luac and first != b"\x1b":
                    r = subprocess.run([luac, "-l", "-l", "-p", path], capture_output=True, text=True,
                                       encoding="utf-8", errors="replace")
                    if r.returncode != 0:
                        bad(f"{rel} does not compile: {(r.stderr or r.stdout).strip()}")
                    elif internals:
                        for line, msg in (global_problems(r.stdout, bool(SUITE_TAKEN_RE.search(without_strings(code))))
                                          if suite == "edgetx" else global_problems_ethos(r.stdout, rel[len("radio/"):], bool(ETHOS_TAKEN_RE.search(without_strings(code))))):
                            bad(f"{rel}:{line} {msg}")
        # A theme that asks for `suite.contract` anywhere is let through; whether it asks before each use is for the review.
        for used, since in SUITE_SINCE[suite].items() if "contract" not in suite_used else ():
            if used in suite_used and type(m.get("contract")) is int and m["contract"] < since:
                bad(f"{suite_used[used]}: `suite.{used}` is there from version {since} of the theme contract on, the theme names {m['contract']}; "
                    "name that version, or ask `suite.contract` first")
        if state_used and suite_root:
            for msg in state_problems(state_used, suite, suite_root):
                bad(msg)
        if count > RADIO_FILES:
            bad(f"radio/ holds {count} files, over the {RADIO_FILES} limit")
        if size > RADIO_LIMIT:
            bad(f"radio/ is {size} bytes, over the {RADIO_LIMIT} limit")
        own = {k[len(OWN_PREFIX):] for k, _ in keys_used if k.startswith(OWN_PREFIX)}
        uppers = {k[len(OWN_PREFIX):] for k, up in keys_used if up and k.startswith(OWN_PREFIX)}
        for msg in check_own_texts(folder, own, languages or (), uppers):
            bad(msg)
        suite_keys = [(k, up) for k, up in keys_used if not k.startswith(OWN_PREFIX)]
        if suite_keys and suite_root:
            for msg in check_keys(suite_keys, suite, suite_root, languages or ()):
                bad(msg)

    shots = os.path.join(folder, "screenshots")
    sizes = {tuple(map(int, r.split("x"))) for r in res}
    for phase in ALWAYS:
        if not os.path.isfile(os.path.join(shots, phase + ".png")):
            bad(f"screenshot screenshots/{phase}.png is missing")
    page = os.path.join(folder, "README.md")
    if not os.path.isfile(page):
        bad("README.md is missing: the page that presents the theme (template/my-theme/README.md)")
    else:
        with open(page, encoding="utf-8", errors="replace") as f:
            shown = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S)
        want, other = (MAINTAINED_LINE, TESTED_LINE) if tid in maintained else (TESTED_LINE, MAINTAINED_LINE)
        lines = {x.strip() for x in shown.splitlines()}
        if want not in lines:
            bad(f"README.md does not have the line {want!r}")
        if other in lines:
            bad(f"README.md says {other!r}, which is not what {MAINTAINED} says")
        if on_master and MASTER_LINE not in lines:
            bad(f"README.md does not have the line {MASTER_LINE!r}, which goes with {MASTER!r} in 'suite.tested'")
        if not on_master and MASTER_LINE in lines:
            bad(f"README.md says {MASTER_LINE!r}, but 'suite.tested' does not name the {MASTER}")
        for phase in ALWAYS:
            if not re.search(r"!\[.*?\]\(\s*(?:\./)?screenshots/" + phase + r"\.png\s*[)\s]", shown):
                bad(f"README.md does not show screenshots/{phase}.png")
        for wrong in page_problems(shown, said):
            bad(wrong)
    phase_sizes = {png_size(os.path.join(shots, phase + ".png")) for phase in ALWAYS
                   if os.path.isfile(os.path.join(shots, phase + ".png"))}
    if len(phase_sizes - {None}) > 1:
        bad("the screenshots of the three phases have to be of one screen size")
    if os.path.isdir(shots):
        for name in sorted(os.listdir(shots)):
            p = os.path.join(shots, name)
            rel = "screenshots/" + name
            if os.path.isdir(p) or not SHOT_NAME_RE.match(name):
                bad(f"{rel}: screenshots/ holds PNG files only, named in lower case letters, digits and '-'")
                continue
            dims = png_size(p)
            if dims is None or not png_whole(p):
                bad(f"{rel} is not a valid PNG file")
            elif sizes and dims not in sizes:
                bad(f"{rel} is {dims[0]}x{dims[1]}, not the size of a declared resolution "
                    f"({', '.join(sorted(res))})")
            if os.path.getsize(p) > SHOT_LIMIT:
                bad(f"{rel} is {os.path.getsize(p)} bytes, over the {SHOT_LIMIT} limit")

    if base_ref:
        # The theme's own texts are installed with radio/, so both raise the version.
        rel_radio = [os.path.relpath(os.path.join(folder, x), repo_root).replace(os.sep, "/") for x in ("radio", "i18n")]
        rel_m = os.path.relpath(manifest_path, repo_root).replace(os.sep, "/")
        diff = subprocess.run(["git", "-C", repo_root, "diff", "--quiet", f"{base_ref}...HEAD", "--", *rel_radio],
                              capture_output=True, text=True)
        if diff.returncode not in (0, 1):
            bad(f"version rule could not run: git diff against {base_ref} failed: {diff.stderr.strip()}")
        elif diff.returncode == 1:
            exists = subprocess.run(["git", "-C", repo_root, "cat-file", "-e", f"{base_ref}:{rel_m}"],
                                    capture_output=True)
            if exists.returncode == 0:
                old = subprocess.run(["git", "-C", repo_root, "show", f"{base_ref}:{rel_m}"],
                                     capture_output=True, text=True)
                try:
                    old_v = json.loads(old.stdout).get("version") if old.returncode == 0 else None
                except ValueError:
                    old_v = None

                if version_key(old_v) is None:
                    bad(f"version rule could not run: no readable version in {base_ref}:{rel_m}")
                elif version_key(version) is not None and version_key(version) <= version_key(old_v):
                    bad(f"radio/ or i18n/ changed but 'version' did not go up (was {old_v})")
            # A theme that is new against the base has no earlier version to compare with.
    return tid


def read_maintained(repo_root, base_ref, problems):
    """The ids in maintained.json; no file, no marked theme."""
    path = os.path.join(repo_root, MAINTAINED)
    if base_ref:
        diff = subprocess.run(["git", "-C", repo_root, "diff", "--name-only", f"{base_ref}...HEAD"],
                              capture_output=True, text=True)
        names = diff.stdout.splitlines()
        if diff.returncode != 0:
            problems.append(f"{MAINTAINED}: git diff against {base_ref} failed: {diff.stderr.strip()}")
        elif MAINTAINED in names and any(n.startswith("themes/") and not re.match(r"themes/[^/]+/README\.md$", n)
                                          for n in names):  # the page says it too, so it goes along
            problems.append(f"{MAINTAINED} is changed together with a theme; it has a pull request of its own")
    if not os.path.isfile(path):
        return set()
    try:
        with open(path, encoding="utf-8") as f:
            ids = json.load(f)
    except ValueError as e:
        problems.append(f"{MAINTAINED} is not valid JSON: {e}")
        return set()
    if not isinstance(ids, list) or not all(isinstance(x, str) and ID_RE.match(x) for x in ids):
        problems.append(f"{MAINTAINED} must be a list of theme ids")
        return set()
    if ids != sorted(set(ids)):
        problems.append(f"{MAINTAINED} must be sorted, with no id twice")
    for x in ids:
        if not os.path.isfile(os.path.join(repo_root, "themes", x, "theme.json")):
            problems.append(f"{MAINTAINED}: there is no theme {x!r}")
    return set(ids)


def run(paths, suite, base_ref, repo_root, no_luac=False, quiet=False, suite_root=None, internals=True):
    problems, seen = [], {}
    luac = None
    if not no_luac:
        luac = shutil.which(SUITES[suite]["luac"]) or shutil.which(SUITES[suite]["luac"].replace(".", ""))
        if not luac:
            problems.append(f"{SUITES[suite]['luac']} is not on the PATH, so the Lua syntax check cannot run "
                            "(install it, or pass --no-luac to run the other checks alone)")
    elif not quiet:
        print("NOTE: --no-luac -- the Lua syntax check and the list of allowed names did NOT run")
    if not suite_root and not quiet:
        print("NOTE: no --suite-root -- translation keys were NOT checked against the suite's table")
    maintained = read_maintained(repo_root, base_ref, problems)
    for folder in paths:
        tid = check_theme(folder, suite, luac, base_ref, repo_root, problems, suite_root, internals, maintained)
        if tid:
            if tid in seen:
                problems.append(f"{tid}: id used twice ({seen[tid]} and {folder})")
            seen[tid] = folder
    if not quiet:
        for p in problems:
            print("RED  " + p)
        print(f"{len(paths)} theme(s) checked, {len(problems)} problem(s)")
    return problems


def write_png(path, w, h, pad=0):
    """A valid, decodable PNG of w x h (all transparent), optionally padded by a chunk nobody reads."""
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    raw = (b"\x00" + b"\x00" * (w * 4)) * h
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + (chunk(b"teSt", b"\0" * pad) if pad else b"")
            + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(data)


INIT_LUA = ('local init = {\n  name = "Sample",\n  contract = 1,\n  preflight = "preflight.lua",\n'
            '  inflight = "inflight.lua",\n  postflight = "postflight.lua",\n'
            '  configure = "configure.lua",\n  -- title = "Not code",  (a comment is not looked at)\n'
            '  pages = { { id = "look", title = "@i18n(widgets.dashboard.sample)@" } },\n}\nreturn init\n')


def write_page(path, phases=ALWAYS, tested=TESTED_LINE, opening="", end=""):
    """The least a theme's README.md has to hold."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# Sample\n\n{opening}{tested}\n\n" + "".join(f"![{p}](screenshots/{p}.png)\n" for p in phases) + end)


def write_texts(t, lang, table):
    os.makedirs(os.path.join(t, "i18n"), exist_ok=True)
    with open(os.path.join(t, "i18n", lang + ".json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(table if isinstance(table, str) else json.dumps(table, ensure_ascii=False))


def make_fixture(root, tid="sample"):
    t = os.path.join(root, "themes", tid)
    os.makedirs(os.path.join(t, "radio"))
    with open(os.path.join(t, "radio", "init.lua"), "w", newline="\n") as f:
        f.write(INIT_LUA)
    for mod in ("preflight", "inflight", "postflight"):
        with open(os.path.join(t, "radio", mod + ".lua"), "w", newline="\n") as f:
            # What the contract offers is accepted, and a comment is not code.
            f.write("local suite = ...\n-- rfsuite.require, loadScript and _G are not for a theme\n"
                    "local C = suite.load(\"colours.lua\")\nlocal pick = rfsuite --[[ the prompt ]] .batteryPick\n"
                    "local dark, w = lcd.RGB(1, 2, 3), lcd.sizeText(\"x\", SMLSIZE)\n"
                    "local floor, now = math.floor, getTime and getTime() or 0\n"
                    "local units = {}\nunits.label = \"V\"\nunits.text = \"km/h\"\nunits.title = \"mW\"\nlocal D = suite.load \"colours.lua\"\nlocal key = \"max\"\nlocal biggest = math[key]\n"
                    "local function pick(up, v) return math[up and \"ceil\" or \"floor\"](v), math[v > 1 and \"ceil\" or key](v) end\n"
                    "local function named(k, v) for i = 1, 2 do v = math[k or \"floor\"](v) end return math[k or \"floor\"](v) end\n"
                    "local function any(v) return math[key](v), math[\"m\" .. v], math[({ v })[1]] end\n"
                    "assert(suite.load(\"colours.lua\"), \"suite.load failed\")\n"
                    "local logo = suite.logo(\"dark\")\nif suite.contract >= 2 then suite.log(\"debug\", \"later than version 1\") end\n"
                    "local info = { suite = \"Rotorflight\", { 1, suite = 2 }; suite = 3 }\ninfo.suite = info[\"suite\"]\n"
                    "local function r(state) return state.voltage end\n"
                    "floor = math.max\nnow = now + math.min(floor(1, 2), math.pi)\n"
                    "return { layout = {}, boxes = {} }\n")
    # More constants than an instruction can number: the names of globals then go through a register.
    with open(os.path.join(t, "radio", "colours.lua"), "w", newline="\n") as f:
        f.write("local t = { " + ", ".join(f'"c{i}"' for i in range(300)) + " }\n"
                "t.a = string.format(\"%d\", tonumber(\"1\"))\nt.b = lcd.RGB(0, 0, 0)\nreturn t\n")
    # Both accepted marker forms in double-quoted strings; a unit
    # is not text a pilot reads as a word.
    with open(os.path.join(t, "radio", "inflight.lua"), "w", newline="\n") as f:
        f.write('local title = "@i18n(widgets.dashboard.sample)@"\n'
                'local upper = "@i18n(widgets.dashboard.sample):upper()@ / @i18n(widgets.dashboard.sample)@"\n'
                'local e = "\\\\@i18n(theme.left)@ \\065@i18n(theme.left)@"\n'
                'local own = "@i18n(theme.left)@@i18n(theme.colour):upper()@"\n'
                'return { layout = {}, boxes = { { type = "text", title = title, unit = "V" } } }\n')
    # Texts of the theme's own: a line break and quotes are fine, and a language nobody declared may
    # be unfinished.
    write_texts(t, "en", {"colour": "Colour\nof \"it\", 100% full, 100%max / 50%", "left": "%d left, 100 %% of %.1f"})
    write_texts(t, "de", {"colour": "Farbe", "left": "%d \u00fcbrig, 100 %% von %.1f"})
    write_texts(t, "fr", {"colour": "Couleur"})
    # configure.lua names keys with an English fallback, by the suite's contract.
    with open(os.path.join(t, "radio", "configure.lua"), "w", newline="\n") as f:
        f.write('return { { key = "warn", label = "widgets.dashboard.warning", fallback = "Warning" } }\n')
    manifest = {"schema": 1, "id": tid, "name": "Sample", "description": "A test theme.",
                "version": "1.0.0", "maintainers": ["octocat"], "contract": 1,
                "suite": {"tested": ["snapshot/0.3.0", "release/2.3.0-RC2"]},
                "resolutions": ["800x480", "480x320"], "languages": ["en", "de"], "licence": "GPL-3.0-only"}
    with open(os.path.join(t, "theme.json"), "w") as f:
        json.dump(manifest, f)
    for phase in ALWAYS:
        write_png(os.path.join(t, "screenshots", phase + ".png"), 800, 480)
    write_page(os.path.join(t, "README.md"))
    write_png(os.path.join(t, "screenshots", "settings-small.png"), 480, 320)
    return t


def self_test(own_suite):
    """A green fixture, then one mutation per rule; each must turn red WITH its own message."""
    def edit_manifest(t, **changes):
        p = os.path.join(t, "theme.json")
        with open(p) as f:
            m = json.load(f)
        for k, v in changes.items():
            if v is None:
                m.pop(k, None)
            else:
                m[k] = v
        with open(p, "w") as f:
            json.dump(m, f)

    def on_master(t, tested):
        edit_manifest(t, suite={"tested": tested})
        write_page(os.path.join(t, "README.md"), end="\n" + MASTER_LINE + "\n")

    def edit_init(t, old, new, name="init.lua"):
        p = os.path.join(t, "radio", name)
        with open(p) as f:
            s = f.read()
        assert old in s
        with open(p, "w", newline="\n") as f:
            f.write(s.replace(old, new))

    def rename_dir(t, a, b):
        os.rename(os.path.join(t, *a.split("/")), os.path.join(t, *b.split("/")))

    def tell(t, about="What to expect.", changes=(("1.0.0", "Two."), ("0.9.0", "One.")), opening="What to\nexpect.\n\n",
             end="\n## Changes\n\n- **1.0.0** Two.\n- **0.9.0**\n  One.\n\n## Origin\n\nMine.\n", **more):
        """`about` and `changes` in the manifest and on the page, right unless told otherwise."""
        if isinstance(changes, tuple):  # in place of a pair the entry itself
            changes = [x if isinstance(x, dict) else dict(zip(("version", "text"), x)) for x in changes]
        edit_manifest(t, about=about, changes=changes, **more)
        write_page(os.path.join(t, "README.md"), opening=opening, end=end)

    def page_with(t, old, new):
        p = os.path.join(t, "README.md")
        with open(p, encoding="utf-8") as f:
            s = f.read()
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(s.replace(old, new, 1))

    en = {"colour": "Colour", "left": "%d left, 100 %% of %.1f"}

    # label -> (mutation, a fragment the red message must contain)
    mutations = {
        "missing field": (lambda t: edit_manifest(t, licence=None), "has no 'licence'"),
        "wrong field type": (lambda t: edit_manifest(t, licence=[]), "'licence' must be a str"),
        "non-string resolution": (lambda t: edit_manifest(t, resolutions=[{}, "800x480"]), "not one this suite supports"),
        "id differs from folder": (lambda t: edit_manifest(t, id="other"), "differs from the folder name"),
        "bad version": (lambda t: edit_manifest(t, version="1.0"), "MAJOR.MINOR.PATCH"),
        "maintainer with @": (lambda t: edit_manifest(t, maintainers=["@octocat"]), "GitHub handle"),
        "unsupported resolution": (lambda t: edit_manifest(t, resolutions=["320x240"]), "not one this suite supports"),
        "no tested version": (lambda t: edit_manifest(t, suite={"tested": []}), "suite.tested"),
        "tested version is a branch name": (lambda t: edit_manifest(t, suite={"tested": ["main"]}), "'suite.tested' must list"),
        "the master beside a release": (lambda t: on_master(t, ["master", "snapshot/0.3.0"]), "'suite.tested' must list"),
        "the master twice": (lambda t: on_master(t, ["master", "master"]), "'suite.tested' must list"),
        "the master, and a page that does not say it": (lambda t: edit_manifest(t, suite={"tested": ["master"]}), f"does not have the line {MASTER_LINE!r}"),
        "a release, and a page that says there is none": (lambda t: write_page(os.path.join(t, "README.md"), end="\n" + MASTER_LINE + "\n"),
                                                          f"says {MASTER_LINE!r}, but"),
        "path into shipped themes": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local c = loadScript(rfsuite.paths.core .. "/widgets/dashboard/themes/x/common.lua")\n'), "shipped-theme folder"),
        "the suite's own table": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local s = rfsuite.session\n'), "own table `rfsuite`"),
        "a file loader": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local c = loadScript("/x.lua")\n'), "a file loader of its own"),
        "a global": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            '_G.mine = 1\n'), "the global table"),
        "the environment": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local l = _ENV.load\n'), "the global table"),
        "a name the contract does not have": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'suite.read("pid", print)\n'), "has no `suite.read`"),
        "a name of a later contract than the theme's": (lambda t: [edit_init(t, "suite.contract >= 2", "w > 2", f) for f in ("preflight.lua", "postflight.lua")],
            "`suite.log` is there from version 2 of the theme contract on"),
        "a context name of a later contract": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local function p(ctx) ctx.saveOptions({}) end\n'), "has no `ctx.saveOptions`"),
        "own text not in English": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local o = "@i18n(theme.nowhere)@"\n'), "'theme.nowhere' is not in i18n/en.json"),
        "own texts without English": (lambda t: os.remove(os.path.join(t, "i18n", "en.json")), "i18n/en.json is missing"),
        "no i18n folder at all": (lambda t: shutil.rmtree(os.path.join(t, "i18n")), "i18n/en.json is missing"),
        "own text nobody uses": (lambda t: [write_texts(t, x, dict(en, old="Old")) for x in ("en", "de")], "no file uses 'old'"),
        "own text only in another language": (lambda t: write_texts(t, "fr", {"neu": "x"}), "i18n/fr.json: 'neu' is not in"),
        "declared language with a gap": (lambda t: write_texts(t, "de", {"colour": "Farbe"}), "i18n/de.json has no text for 1 key(s): left"),
        "declared language without its file": (lambda t: os.remove(os.path.join(t, "i18n", "de.json")), "i18n/de.json has no text for 2 key(s)"),
        "% sequence changed": (lambda t: write_texts(t, "de", dict(en, left="%s left, 100 %% of %.1f")), "does not have the % sequences"),
        "lone % in a text for string.format": (lambda t: write_texts(t, "de", dict(en, left="%d left, 100 % of %.1f")), "a per cent sign is written %%"),
        "lone % at the end": (lambda t: [write_texts(t, "en", dict(en, colour="%d left")), write_texts(t, "de", dict(en, colour="%d %"))], "a per cent sign is written %%"),
        "half a character": (lambda t: write_texts(t, "de", '{"colour": "a \\ud800", "left": "x"}'), "holds half a character"),
        "own key twice": (lambda t: write_texts(t, "en", '{"left": "a", "left": "b"}'), "stands there twice"),
        "own texts nested": (lambda t: write_texts(t, "en", {"colour": {"a": "b"}}), "'colour' has no text"),
        "own key with the prefix": (lambda t: write_texts(t, "en", {"theme.colour": "Colour"}), "must match ^[a-z0-9_]+$"),
        "own text empty": (lambda t: write_texts(t, "en", dict(en, colour=" ")), "'colour' has no text"),
        "own text too long": (lambda t: write_texts(t, "en", dict(en, colour="x" * 201)), "over the 200 limit"),
        "own text with a tab": (lambda t: write_texts(t, "en", dict(en, colour="a\tb")), "holds a control character"),
        "marker in an own text": (lambda t: write_texts(t, "en", dict(en, colour="@i18n(theme.left)@")), "holds a translation marker"),
        "own texts not JSON": (lambda t: write_texts(t, "en", "{"), "cannot be read as JSON"),
        "file name not a language": (lambda t: write_texts(t, "German", en), "one file per language"),
        "no contract version": (lambda t: edit_manifest(t, contract=None), "'contract' must be the version"),
        "contract version as text": (lambda t: edit_manifest(t, contract="1"), "'contract' must be the version"),
        "contract version differs from init.lua": (lambda t: edit_manifest(t, contract=2), "contract in init.lua (1) differs"),
        "a release twice": (lambda t: edit_manifest(t, suite={"tested": ["snapshot/0.3.0", "snapshot/0.3.0"]}), "lists a release twice"),
        "a line behind a lone carriage return": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "ab").write(
            b'-- comment\rlocal c = "dashboard/themes/x"\n'), "shipped-theme folder"),
        "a file not in UTF-8": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "ab").write(b"-- \xfc\n"), "is not written in UTF-8"),
        "tested version without tag prefix": (lambda t: edit_manifest(t, suite={"tested": ["0.3.0"]}), "suite.tested"),
        "no languages": (lambda t: edit_manifest(t, languages=None), "has no 'languages'"),
        "languages without en": (lambda t: edit_manifest(t, languages=["de"]), "must include 'en'"),
        "bad language code": (lambda t: edit_manifest(t, languages=["en", "German"]), "language codes"),
        "old licence value": (lambda t: edit_manifest(t, licence="GPL-3.0-or-later"), "'licence' must be one of"),
        "screenshot missing": (lambda t: os.remove(os.path.join(t, "screenshots", "inflight.png")), "screenshots/inflight.png is missing"),
        "screenshot wrong size": (lambda t: write_png(os.path.join(t, "screenshots", "inflight.png"), 480, 272), "not the size of a declared"),
        "no page that presents the theme": (lambda t: os.remove(os.path.join(t, "README.md")), "README.md is missing"),
        "page without a screenshot": (lambda t: write_page(os.path.join(t, "README.md"), ("preflight", "postflight")),
                                      "does not show screenshots/inflight.png"),
        "page without the line on testing": (lambda t: write_page(os.path.join(t, "README.md"), tested=""), "does not have the line"),
        "about too long": (lambda t: tell(t, about="x" * 601), "'about' must be a text of 1 to 600 characters"),
        "about empty": (lambda t: tell(t, about=" "), "'about' must be a text"),
        "about no text": (lambda t: tell(t, about=["x"]), "'about' must be a text"),
        "about of two lines": (lambda t: tell(t, about="What to\nexpect."), "'about' holds a control character"),
        "about with half a character": (lambda t: tell(t, about="a \ud800"), "'about' holds a control character"),
        "about not on the page": (lambda t: tell(t, opening="Something else.\n\n"), "has to be:\nWhat to expect."),
        "about on two lines by another sign": (lambda t: tell(t, about="a\u2028b"), "'about' holds a control character"),
        "page without a title": (lambda t: [tell(t), page_with(t, "# Sample\n", "")], "the first paragraph under the title is not 'about'"),
        "about behind another sign of a new line": (lambda t: tell(t, about="a\u2029b"), "'about' holds a control character"),
        "about with a control character of the second set": (lambda t: tell(t, about="a\u0085b"), "'about' holds a control character"),
        "page with a text before its title": (lambda t: [tell(t), page_with(t, "# Sample", "Intro.\n\n# Sample")], "the first paragraph under the title is not 'about'"),
        "page with a title of another level": (lambda t: [tell(t), page_with(t, "# Sample", "## Sample")], "the first paragraph under the title is not 'about'"),
        "page with an empty title": (lambda t: [tell(t), page_with(t, "# Sample", "# ###")], "the first paragraph under the title is not 'about'"),
        "a change in two items": (lambda t: tell(t, changes=(("1.0.0", "B - C"),), end="## Changes\n- **1.0.0** B\n- C\n"), "the one heading '## Changes' is not 'changes'"),
        "a change in two paragraphs": (lambda t: tell(t, changes=(("1.0.0", "B"),), end="## Changes\n- **1.0.0**\n\n  B\n"), "the one heading '## Changes' is not 'changes'"),
        "another heading for the changes": (lambda t: tell(t, end="## Changes#\n- **1.0.0** Two.\n- **0.9.0** One.\n"), "the one heading '## Changes' is not 'changes'"),
        "about not first on the page": (lambda t: tell(t, opening="Hello.\n\nWhat to expect.\n\n"), "the first paragraph under the title is not 'about'"),
        "changes no list": (lambda t: tell(t, changes="1.0.0"), "'changes' must be a list"),
        "changes empty": (lambda t: tell(t, changes=()), "'changes' must be a list"),
        "changes of strings": (lambda t: tell(t, changes=["1.0.0"]), "'changes' must be a list"),
        "too many changes": (lambda t: tell(t, version="1.0.20", changes=tuple((f"1.0.{x}", "x") for x in range(20, -1, -1))), "'changes' must be a list"),
        "change without a version": (lambda t: tell(t, changes=(("1.0.0", "Two."), ("0.9", "One."))), "entry 2: 'version' must be"),
        "change with no version": (lambda t: tell(t, changes=({"text": "x"},)), "entry 1: 'version' must be"),
        "change without a text": (lambda t: tell(t, changes=(("1.0.0", None),)), "entry 1: 'text' must be a text"),
        "change with no text": (lambda t: tell(t, changes=({"version": "1.0.0"},)), "entry 1: 'text' must be a text"),
        "change too long": (lambda t: tell(t, changes=(("1.0.0", "x" * 201),)), "1 to 200 characters"),
        "version without its change": (lambda t: tell(t, version="1.0.1"), "must begin with the theme's version, '1.0.1'"),
        "a version of very many digits": (lambda t: tell(t, version="1" * 5000 + ".0.0"), "'version' must be MAJOR.MINOR.PATCH"),
        "a version that cannot be printed": (lambda t: tell(t, version="\ud800"), "theme's version, '\\ud800'"),
        "a version with a line break": (lambda t: edit_manifest(t, version="1.0.0\n"), "'version' must be MAJOR.MINOR.PATCH"),
        "changes not from the newest down": (lambda t: tell(t, changes=(("1.0.0", "a"), ("0.9.0", "b"), ("0.10.0", "c"))), "from the newest version"),
        "a change twice": (lambda t: tell(t, changes=(("1.0.0", "a"), ("1.0.0", "b"))), "from the newest version"),
        "changes not on the page": (lambda t: tell(t, end=""), "has to be:\n- **1.0.0** Two.\n- **0.9.0** One."),
        "a change only on the page": (lambda t: tell(t, changes=(("1.0.0", "Two."),)), "the one heading '## Changes' is not 'changes'"),
        "changes under two headings": (lambda t: tell(t, end="## Changes\n- **1.0.0** Two.\n- **0.9.0** One.\n## Changes\n"), "the one heading '## Changes' is not 'changes'"),
        "phase screenshots of two sizes": (lambda t: write_png(os.path.join(t, "screenshots", "inflight.png"), 480, 320), "of one screen size"),
        "screenshot too big": (lambda t: write_png(os.path.join(t, "screenshots", "inflight.png"), 800, 480, SHOT_LIMIT), "over the"),
        "screenshot corrupt header": (lambda t: open(os.path.join(t, "screenshots", "inflight.png"), "r+b").write(b"\x89PNG\r\n\x1a\n\0\0\0\x0dIHDR\0\0\x03\x20\0\0\x01\xe0\x08\x06\0\0\0\0\0\0\0"), "not a valid PNG"),
        "screenshot in a sub-folder": (lambda t: write_png(os.path.join(t, "screenshots", "480x320", "inflight.png"), 480, 320), "PNG files only"),
        "screenshot name not lower case": (lambda t: write_png(os.path.join(t, "screenshots", "Extra.png"), 800, 480), "PNG files only"),
        "plain title": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local b = { title = "Voltage" }\n'), "'title' is plain text"),
        "plain label in init.lua": (lambda t: edit_init(t, 'title = "@i18n(widgets.dashboard.sample)@"', 'label = "Look"'), "'label' is plain text"),
        "stray file in theme folder": (lambda t: open(os.path.join(t, "notes.txt"), "w").close(), "does not belong"),
        "compiled chunk": (lambda t: open(os.path.join(t, "radio", "extra.lua"), "wb").write(b"\x1bLua"), "compiled Lua chunk"),
        "radio too big": (lambda t: open(os.path.join(t, "radio", "big.lua"), "wb").write(b"-" * (RADIO_LIMIT + 1)), f"over the {RADIO_LIMIT} limit"),
        "a page in radio": (lambda t: open(os.path.join(t, "radio", "x.html"), "w").close(), "file type is not accepted"),
        "a sound in radio": (lambda t: open(os.path.join(t, "radio", "x.wav"), "w").close(), "file type is not accepted"),
        "too many files": (lambda t: [open(os.path.join(t, "radio", f"f{i}.lua"), "w").close() for i in range(RADIO_FILES)], f"over the {RADIO_FILES} limit"),
        "file name not ASCII": (lambda t: open(os.path.join(t, "radio", "f\u00fcr.lua"), "w").close(), "printable ASCII"),
        "the updater's record": (lambda t: os.makedirs(os.path.join(t, "radio", "installed.json")), "the updater leaves out"),
        "a file macOS makes on a card": (lambda t: open(os.path.join(t, "radio", "._init.lua"), "w").close(), "the updater leaves out"),
        "a folder macOS makes on a card": (lambda t: os.makedirs(os.path.join(t, "radio", ".DS_Store")), "the updater leaves out"),
        "a name a browser writes under": (lambda t: os.makedirs(os.path.join(t, "radio", "img.CRSWAP")), "the updater leaves out"),
        "marker in a comment": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            '-- @i18n(widgets.dashboard.sample)@\n'), "marker in a comment"),
        "marker in a comment behind a \\z string": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local w = "A\\z\n  " --[=[\n@i18n(theme.left)@\n]=]\n'), "marker in a comment"),
        "two markers with one @": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local w = "@i18n(theme.left)@i18n(theme.colour)@"\n'), "share one '@'"),
        "marker after \\z": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local w = "A\\z\n  @i18n(theme.left)@"\n'), "right after a backslash"),
        "% sequence in capitals": (lambda t: [write_texts(t, x, dict(en, colour="%d Colours")) for x in ("en", "de")]
                                   + [open(os.path.join(t, "radio", "preflight.lua"), "a").write(
                                       'local w = "@i18n(theme.colour):upper()@"\n')], "breaks its % sequence"),
        "plain title set on a table": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local b = {}\nb.title = "Voltage"\n'), "'title' is plain text"),
        "plain title in brackets": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local b = {}\nb.title = ("Voltage")\n'), "'title' is plain text"),
        "% sequence without digits in capitals": (lambda t: [write_texts(t, x, dict(en, colour="%.f rpm")) for x in ("en", "de")]
                                                  + [open(os.path.join(t, "radio", "preflight.lua"), "a").write(
                                                      'local w = "@i18n(theme.colour):upper()@"\n')], "breaks its % sequence"),
        "plain title in long brackets": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local b = { title = [=[Voltage]=] }\n'), "'title' is plain text"),
        "name with a quote": (lambda t: edit_manifest(t, name='Sam"ple'), "holds a quote"),
        "page that denies the line": (lambda t: write_page(os.path.join(t, "README.md"), tested="It is false: " + TESTED_LINE), "does not have the line"),
        "marker in a long comment": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            '--[[ x\n@i18n(widgets.dashboard.sample)@ ]]\n'), "marker in a comment"),
        "marker after a backslash": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local q = "\\@i18n(widgets.dashboard.sample)@"\n'), "right after a backslash"),
        "marker after a short escape": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local q = "\\1@i18n(widgets.dashboard.sample)@"\n'), "right after a backslash"),
        "theme.json with a key twice": (lambda t: open(os.path.join(t, "theme.json"), "w").write('{"schema": 1, "schema": 1}'), "stands there twice"),
        "control character in the name": (lambda t: edit_manifest(t, name="Sam\nple"), "'name' holds a control character"),
        "screenshot cut off": (lambda t: open(os.path.join(t, "screenshots", "inflight.png"), "r+b").truncate(60), "not a valid PNG"),
        "screenshot with something behind it": (lambda t: open(os.path.join(t, "screenshots", "inflight.png"), "ab").write(b"x"), "not a valid PNG"),
        "picture larger than screen": (lambda t: write_png(os.path.join(t, "radio", "bg.png"), 1024, 480), "larger than the largest"),
        "name differs from init.lua": (lambda t: edit_manifest(t, name="Other"), "differs from theme.json"),
        "file name with backslash": (lambda t: open(os.path.join(t, "radio", "a\\b.lua") if os.name != "nt" else os.path.join(t, "radio", "a:b.lua"), "w").close(), "refuses"),
        "marker in single quotes": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            "local a = '@i18n(widgets.dashboard.sample)@'\n"), "outside a double-quoted string"),
        "marker outside any string": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            "-- not a comment once the line breaks\nlocal b = 1 -- \n@i18n(x.y)@\n"), "outside a double-quoted string"),
        "marker with inline fallback": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local c = "@i18n(widgets.dashboard.sample|Sample)@"\n'), "not one of the two accepted forms"),
        "marker with ,upper modifier": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local d = "@i18n(widgets.dashboard.sample,upper)@"\n'), "not one of the two accepted forms"),
        "marker with lower": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local e = "@i18n(widgets.dashboard.sample):lower()@"\n'), "not one of the two accepted forms"),
        "transform chain after upper": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local m = "@i18n(widgets.dashboard.sample):prefix(\'a:upper\')@"\n'), "not one of the two accepted forms"),
        "marker running past its string": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local f = "@i18n(widgets.dashboard.sample" .. ")@"\n'), "not one of the two accepted forms"),
        "marker in upper case": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local g = "@I18N(widgets.dashboard.sample)@"\n'), "not written in lower case"),
        "single-quoted marker after a \\z string": (lambda t: open(os.path.join(t, "radio", "preflight.lua"), "a").write(
            'local h = "prefix\\z\n   "; local i = \'@i18n(widgets.dashboard.sample)@\'\n'),
            "outside a double-quoted string"),
        "reserved id": (lambda t: (rename_dir(os.path.dirname(t), "sample", "aux"), edit_manifest(os.path.join(os.path.dirname(t), "aux"), id="aux")), "Windows reserves"),
    }
    # What only the compiler shows: a line of Lua -> a fragment the red message must contain.
    many = "local t = { " + ", ".join(f'"c{i}"' for i in range(300)) + " }\n"
    lua_mutations = {
        "load with a name put together": ('load("return " .. "rf" .. "suite")()', "uses `load`"),
        "the pilot's model": ("model.insertMix(0, 0, {})", "uses `model`"),
        "a global variable of the model": ("model.setGlobalVariable(0, 0, 1)", "uses `model`"),
        "a file written": ('io.open("/x", "w")', "uses `io`"),
        "own MSP over CRSF": ("crossfireTelemetryPush(0x7A, {})", "uses `crossfireTelemetryPush`"),
        "own MSP over S.Port": ("sportTelemetryPush(13, 48, 0, 0)", "uses `sportTelemetryPush`"),
        "a sound": ('playFile("/x.wav")', "uses `playFile`"),
        "a sensor past the suite": ('local v = getValue("RxBt")', "uses `getValue`"),
        "the debug library": ("local r = debug.getregistry()", "uses `debug`"),
        "a global set": ("mine = 1", "sets the global `mine`"),
        "a global set in a function": ("local function f() mine = 1 end", "sets the global `mine`"),
        "a global function": ("function mine() end", "sets the global `mine`"),
        "the environment as a value": ("local e = _ENV", "takes the table of globals"),
        "the environment handed on from a function": ("local function f() return _ENV end", "takes the table of globals"),
        "a global by a computed name": ('local n = "rf" .. "suite"\nlocal x = _ENV[n]', "made at run time"),
        "a global behind many constants": (many + "local m = model", "uses `model`"),
        "a global set behind many constants": (many + "mine = 1", "sets the global `mine`"),
        "a table of the radio under another name": ("local l = lcd\nl.setColor(1, 2)", "uses `lcd` whole"),
        "a table of the radio in a variable from before": ("local l\nl = lcd\nlocal c = l.RGB(1, 2, 3)", "uses `lcd` whole"),
        "a table of the radio in a table": ("local t = {}\nt.l = lcd", "uses `lcd` whole"),
        "a table of the radio handed on": ("tostring(string)", "uses `string` whole"),
        "a function of lcd that is not on the list": ("lcd.setColor(1, 2)", "uses `lcd.setColor`"),
        "a function of a library replaced": ("string.format = nil", "uses `string` whole"),
        "the battery prompt replaced": ("rfsuite.batteryPick = nil", "uses `rfsuite` whole"),
        "the suite's table behind a comment": ("local s = rfsuite --[[ .batteryPick ]] .session", "uses `rfsuite.session`"),
        "what the suite hands over under another name": ("local s = ...", "by another way than `local suite = ...`"),
        "what the suite hands over in a table": ("local s = { ... }", "by another way than `local suite = ...`"),
        "suite under another name": ("local s = suite", "hands `suite` on"),
        "suite as a value in a table": ("local t = { x = suite }", "hands `suite` on"),
        "suite as a value under its own name": ("local t = { suite = suite }", "hands `suite` on"),
        "suite behind two dots": ('local t = "" ..suite', "hands `suite` on"),
        "suite in a list": ("local t = { 1, suite }", "hands `suite` on"),
        "suite set to something else": ("suite = nil", "hands `suite` on"),
        "suite set beside another name": ("local a\na, suite = 1, 2", "hands `suite` on"),
        "suite set in a function in a table": (
            "local suite = ...\nlocal t = { function() local a; a, suite = 1, 2 end }", "sets `suite` to something else"),
        "suite handed to a function": ("local function f(x) end\nf(suite)", "hands `suite` on"),
        "a metatable": ('getmetatable("").__index = nil', "uses `getmetatable`"),
        "a table handed on in a call with a name": ('local key = "x"\nlocal function f() return type(math, key) end', "uses `math` whole"),
        "a table of the radio chosen by a condition": ("local a = LCD_W\nlocal function f() return a and math end", "uses `math` whole"),
        "a table of the radio behind a condition": ("local a = LCD_W\nlocal m = math or a", "uses `math` whole"),
        "a table of the radio in a local of a loop, behind a condition": (
            "local function f(a, g, k) for i = 1, 2 do local m = math if a then g(m[k]) end g(m) end end", "uses `math` whole"),
        "a table of the radio in a local of a loop over a list, written into": (
            "local function f(a, g) for _, n in ipairs(a) do local m = table if n then g(m[n]) end m.insert = g end end", "uses `table` whole"),
        "a table of the radio in a local of a loop": (
            "local function f(g, k) for i = 1, 2 do local m = math g(m[k]) g(m) end end", "uses `math` whole"),
        "a table of the radio compared": ("local a = math == LCD_W", "uses `math` whole"),
        "a table of the radio indexed by itself": ("local x = math[math]", "uses `math` whole"),
        "a table with few names by a name made at run time": ('local key = "setColor"\nlcd[key](1, 2)', "uses `lcd` whole"),
        "a table handed on as self": ("table:insert(1)", "uses `table` whole"),
        "a table of the radio behind a very long list": (
            "local t = { " + "1," * 25551 + " }\nlocal l = lcd\nlocal c = l.RGB", "uses `lcd` whole"),
        "a global set to a text, behind many constants": (
            'local ok = "ok"\n' + many + 'mine = "ok"', "sets the global `mine`"),
        "suite.load by a variable": ('local n = "colours.lua"\nlocal c = suite.load(n)', "as a plain string"),
        "suite.load by a joined name": ('local c = suite.load("co" .. "lours.lua")', "as a plain string"),
        "suite.load under another name": ("local l = suite.load", "as a plain string"),
        "suite.load out of the folder": ('local c = suite.load("../x.lua")', "no such file in radio/"),
        "suite.load of a file that is not there": ('local c = suite.load("x.lua")', "no such file in radio/"),
    }
    luac = shutil.which("luac5.3") or shutil.which("luac53")
    if not luac:
        print("FAIL luac5.3 is not on the PATH: the list of allowed names cannot be tested")
        return False
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        base = make_fixture(os.path.join(tmp, "green"))
        green = run([base], "edgetx", None, tmp, no_luac=True, quiet=True)
        if green:
            print("FAIL the green fixture is red: " + "; ".join(green))
            failures += 1
        green = run([base], "edgetx", None, tmp, quiet=True)
        if green:
            print("FAIL the green fixture is red with the compiler: " + "; ".join(green))
            failures += 1
        many = [f"1.0.{x}" for x in range(CHANGES - 1, -1, -1)]
        odd = "<b>\u00a320 & \"50 %s\" {name}</b> \U0001f681" + "x" * 171
        assert len(odd) == CHANGE_LIMIT
        for label, told in (("both", {}), ("about alone", dict(changes=None)), ("changes alone", dict(about=None, opening="Else.\n\n")),
                            ("the longest", dict(about="y" * 600, opening="y" * 600 + "\n\n", end="## Changes\n- **1.0.0** " + odd,
                                                 changes=(("1.0.0", odd),))),
                            ("the most, and a part behind them", dict(changes=tuple((v, "x") for v in many), version="1.0.19",
                                                                      end="## Changes ##\n" + "".join(f"  - **{v}** x\n" for v in many) + "##\n\nMore.\n"))):
            tell(base, **told)
            found = run([base], "edgetx", None, tmp, no_luac=True, quiet=True)
            if found:
                print(f"FAIL about and changes, {label}: red ({found})")
                failures += 1
        for label, (source, expect) in lua_mutations.items():
            root = os.path.join(tmp, "lua_" + re.sub(r"\W+", "_", label))
            t = make_fixture(root)
            path = os.path.join(t, "radio", "preflight.lua")
            with open(path, encoding="utf-8") as f:
                before = f.read()
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(before.replace("return {", source + "\nreturn {", 1))
            found = run([t], "edgetx", None, root, quiet=True)
            if not any(expect in p for p in found) or any("does not compile" in p for p in found):
                print(f"FAIL {label}: no red line containing {expect!r} (got: {found})")
                failures += 1
        for label, (mutate, expect) in mutations.items():
            root = os.path.join(tmp, re.sub(r"\W+", "_", label))
            t = make_fixture(root)
            try:
                mutate(t)
            except OSError as e:
                print(f"SKIP {label}: this file system refuses the fixture ({e})")
                continue
            folder = t if os.path.isdir(t) else os.path.join(os.path.dirname(t), "aux")
            found = run([folder], "edgetx", None, root, no_luac=True, quiet=True)
            if not any(expect in p for p in found):
                print(f"FAIL {label}: no red line containing {expect!r} (got: {found})")
                failures += 1
        # The key check calls the suite's resolver code. Here a stand-in that knows one key proves
        # the plumbing: a known key passes, an unknown one is named, a missing resolver is red. The
        # real resolvers are the controls run against suite checkouts (the repository's CI).
        suite = os.path.join(tmp, "suite")
        os.makedirs(os.path.join(suite, ".vscode", "scripts"))
        os.makedirs(os.path.join(suite, "src", "rfsuite", "i18n"))
        for lang in ("en", "de", "fr", "es"):
            with open(os.path.join(suite, "src", "rfsuite", "i18n", lang + ".lua"), "w") as f:
                f.write("return {}\n")
        with open(os.path.join(suite, ".vscode", "scripts", "resolve_i18n_tags.py"), "w") as f:
            f.write("\n".join([
                "TABLES = {",
                "    'en': {'widgets': {'dashboard': {'sample': 'Sample'}}},",
                "    'de': {'widgets': {'dashboard': {'sample': 'Beispiel'}}},",
                "    'fr': {'widgets': {'dashboard': {'sample': {'english': 'Sample', 'translation': 'Sample',",
                "                                                'needs_translation': True}}}},",
                "    'es': {'widgets': {'dashboard': {}}},",
                "}",
                "def load_translations(path):",
                "    return TABLES[path.stem]",
                "def resolve_key(tree, dotted):",
                "    node = tree",
                "    for part in dotted.split('.'):",
                "        if not isinstance(node, dict) or part not in node:",
                "            return None",
                "        node = node[part]",
                "    if isinstance(node, dict):",
                "        node = node.get('translation') or node.get('english')",
                "    return (node, None) if isinstance(node, str) else None",
                ""]))
        api = os.path.join(suite, *SUITES["edgetx"]["contract_source"].split("/"))
        os.makedirs(os.path.dirname(api))
        with open(api, "w") as f:
            f.write("local CONTRACT = 1\n")
        page = os.path.join(suite, *SUITES["edgetx"]["contract_page"].split("/"))
        os.makedirs(os.path.dirname(page))
        with open(page, "w") as f:
            f.write("| `state.voltage` | volts |\n")
        key_cases = 0
        # The file of the first phase, where a text on the same line looks like a comment.
        facts = init_facts('return { name = "Up -- down", preflight = "ground.lua" } -- preflight = "no.lua"')
        key_cases += 1
        if facts["preflight"] != "ground.lua" or facts["name"] != "Up -- down":
            print(f"FAIL init.lua with -- in a text: {facts}")
            failures += 1
        # A file the manifest names has to be there.
        root = os.path.join(tmp, "named")
        t = make_fixture(root)
        with open(os.path.join(t, "radio", "init.lua")) as f:
            named = f.read()
        with open(os.path.join(t, "radio", "init.lua"), "w") as f:
            f.write('local other = { inflight = "none.lua" }\n' + named)
        found = run([t], "edgetx", None, root, no_luac=True, quiet=True)
        key_cases += 1
        if not any("init.lua names 'none.lua'" in p for p in found):
            print(f"FAIL a file that init.lua names and that is not there stayed green ({found})")
            failures += 1
        for entry in ('configure = "../README.md"', 'armed = "none.lua"', 'offline = "none.lua"', 'offline = ""', 'armed = "./init.lua"'):
            with open(os.path.join(t, "radio", "init.lua"), "w") as f:
                f.write("local other = { " + entry + " }\n" + named)
            found = run([t], "edgetx", None, root, no_luac=True, quiet=True)
            key_cases += 1
            if not any("init.lua names " in p for p in found):
                print(f"FAIL {entry} in init.lua stayed green ({found})")
                failures += 1
        # And where a text looks like an entry of the manifest.
        for text in ("'preflight = \"init.lua\", contract = 7, name = \"No\"'", "[[\npreflight = \"init.lua\"\ncontract = 7,\nname = \"No\"]]",
                     '"preflight = \'init.lua\', contract = 7, name = \'No\'"', "'name = \"'", "'preflight = \"'", '1\nlocal b = 2'):
            facts = init_facts(f'# [[ a first line Lua skips\nlocal note = {text}\nreturn {{ name = "Up", contract = 1, preflight = "ground.lua" }}')
            key_cases += 1
            if facts != {"files": ["ground.lua"], "name": "Up", "preflight": "ground.lua", "contract": 1}:
                print(f"FAIL init.lua with an entry in a text: {facts}")
                failures += 1
        # A field of the state the suite describes is fine (keys_green below); one it does not is not,
        # and neither is a suite without the page.
        for label, there, expect in (("field", True, "reads `state.secret`"), ("page", False, "could not be checked")):
            root = os.path.join(tmp, "state_" + label)
            t = make_fixture(root)
            with open(os.path.join(t, "radio", "preflight.lua"), "a") as f:
                f.write("" if not there else "local function q(state) return state.secret end\n")
            if not there:
                os.rename(page, page + ".away")
            found = run([t], "edgetx", None, root, no_luac=True, quiet=True, suite_root=suite)
            if not there:
                os.rename(page + ".away", page)
            key_cases += 1
            if len(found) != 1 or expect not in found[0]:
                print(f"FAIL state {label}: wanted one red line with {expect!r} (got: {found})")
                failures += 1
        # The list of the themes the team maintains: the text of the file, the line on the theme's page,
        # and what has to be said about it (None: green).
        for text, line, expect in (
                ('["sample"]', MAINTAINED_LINE, None),
                ("[]", TESTED_LINE, None),
                ('["sample"]', TESTED_LINE, f"does not have the line {MAINTAINED_LINE!r}"),
                ("[]", MAINTAINED_LINE, "which is not what maintained.json says"),
                ('["other", "sample"]', MAINTAINED_LINE, "there is no theme 'other'"),
                ('["sample", "sample"]', MAINTAINED_LINE, "no id twice"),
                ('{"sample": true}', TESTED_LINE, "must be a list of theme ids"),
                ("[", TESTED_LINE, "maintained.json is not valid JSON")):
            root = os.path.join(tmp, f"maintained_{key_cases}")
            t = make_fixture(root)
            write_page(os.path.join(t, "README.md"), tested=line)
            with open(os.path.join(root, MAINTAINED), "w") as f:
                f.write(text)
            found = run([t], "edgetx", None, root, no_luac=True, quiet=True)
            key_cases += 1
            if found if expect is None else not any(expect in p for p in found):
                print(f"FAIL maintained.json {text}, page {line!r}: wanted {expect!r} (got: {found})")
                failures += 1
        # Against a base: the list alone is fine, with a theme it is not.
        root = os.path.join(tmp, "maintained_base")
        t = make_fixture(root)

        def git(*args):
            subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                           check=True, capture_output=True)
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "base")
        git("branch", "base")
        for step, name, wanted in (("list", os.path.join(root, MAINTAINED), False),
                                   ("page", os.path.join(t, "README.md"), False),
                                   ("theme", os.path.join(t, "screenshots", "more.png"), True)):
            if step == "list":
                with open(name, "w") as f:
                    f.write('["sample"]')
            elif step == "page":
                write_page(name, tested=MAINTAINED_LINE)
            else:
                write_png(name, 800, 480)
            git("add", "-A")
            git("commit", "-q", "-m", step)
            found = any("changed together with a theme" in p
                        for p in run([t], "edgetx", "base", root, no_luac=True, quiet=True))
            key_cases += 1
            if found != wanted:
                print(f"FAIL maintained.json against a base, {step}: red is {found}, wanted {wanted}")
                failures += 1
        # Tested on the suite's master: fine while no release has the contract the theme needs.
        root = os.path.join(tmp, "on_master")
        t = make_fixture(root)
        on_master(t, ["master"])
        found = run([t], "edgetx", None, root, no_luac=True, quiet=True)
        key_cases += 1
        if found:
            print(f"FAIL tested on the master: red ({found})")
            failures += 1
        root = os.path.join(tmp, "releases")
        source = os.path.join(root, *SUITES["edgetx"]["contract_source"].split("/"))
        os.makedirs(os.path.dirname(source))
        git("init", "-q")
        for tag, text in (("snapshot/0.1.0", None), ("snapshot/0.2.0", "local CONTRACT = 1\n"), ("release/0.3.0", "local CONTRACT = 3\n"),
                          ("release/0.4.0", "local CONTRACT = 3 -- three\n"), ("release/0.5.0", "local CONTRACT = 1\n")):
            if text:
                with open(source, "w") as f:
                    f.write(text)
            git("add", "-A")
            git("commit", "-q", "--allow-empty", "-m", tag)
            git("tag", tag)
        tags = ["snapshot/0.1.0", "snapshot/0.2.0", "release/0.3.0"]
        for label, needed, known, expect in (("no release has a contract", 1, tags[:1], None), ("only an older one", 2, tags[:2], None),
                                             ("a release has it", 1, tags[:2], "snapshot/0.2.0 has version 1"),
                                             ("a later one", 2, tags, "release/0.3.0 has version 3"),
                                             ("the newest of two", 1, tags, "release/0.3.0 has version 3"),
                                             ("one, and a newer release without it", 2, [*tags, "release/0.5.0"], "release/0.3.0 has version 3"),
                                             ("a version that cannot be read", 4, ["release/0.4.0"], "release/0.4.0 has cannot be read")):
            why = master_problem(root, "edgetx", needed, known)
            key_cases += 1
            if why if expect is None else expect not in (why or ""):
                print(f"FAIL the master, {label}: wanted {expect!r} (got: {why!r})")
                failures += 1
        # What cannot be read is no "there is none".
        try:
            master_problem(root, "edgetx", 1, ["snapshot/9.9.9"])
            print("FAIL the master, a release that cannot be read: nothing said")
            failures += 1
        except subprocess.CalledProcessError:
            pass
        key_cases += 1
        # A theme that needs more than the release keeps, and a release that has no contract at all.
        for label, source, expect in (("newer", "local CONTRACT = 1\n", "needs version 2 of the theme contract, the suite keeps 1"),
                                      ("none", "", "needs version 2 of the theme contract, the suite keeps none")):
            root = os.path.join(tmp, "contract_" + label)
            t = make_fixture(root)
            edit_manifest(t, contract=2)
            edit_init(t, "contract = 1", "contract = 2")
            with open(api, "w") as f:
                f.write(source)
            found = run([t], "edgetx", None, root, no_luac=True, quiet=True, suite_root=suite)
            key_cases += 1
            if not any(expect in p for p in found):
                print(f"FAIL contract {label}: no red line containing {expect!r} (got: {found})")
                failures += 1
            with open(api, "w") as f:
                f.write("local CONTRACT = 1\n")
        # A change of a text alone raises the version, as one under radio/ does.
        for label, change, wanted in (("text", lambda t: write_texts(t, "fr", {"colour": "Teinte"}), True),
                                      ("screenshot", lambda t: write_png(os.path.join(t, "screenshots", "more.png"), 800, 480), False)):
            root = os.path.join(tmp, "version_" + label)
            t = make_fixture(root)
            for step in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "base"), ("branch", "base")):
                git(*step)
            change(t)
            git("add", "-A")
            git("commit", "-q", "-m", label)
            found = any("'version' did not go up" in p for p in run([t], "edgetx", "base", root, no_luac=True, quiet=True))
            key_cases += 1
            if found != wanted:
                print(f"FAIL version rule, {label}: red is {found}, wanted {wanted}")
                failures += 1
        root = os.path.join(tmp, "keys_green")
        t = make_fixture(root)
        found = run([t], "edgetx", None, root, no_luac=True, quiet=True, suite_root=suite)
        key_cases += 1
        if found:
            print(f"FAIL known key: the key check is red ({found})")
            failures += 1
        root = os.path.join(tmp, "keys_red")
        t = make_fixture(root)
        open(os.path.join(t, "radio", "preflight.lua"), "a").write('local z = "@i18n(widgets.dashboard.nowhere)@"\n')
        found = run([t], "edgetx", None, root, no_luac=True, quiet=True, suite_root=suite)
        key_cases += 1
        if not any("'widgets.dashboard.nowhere' is not in the suite's English table" in p for p in found):
            print(f"FAIL unknown key: not named (got: {found})")
            failures += 1
        # A .LUA file is read like .lua.
        root = os.path.join(tmp, "keys_upper_ext")
        t = make_fixture(root)
        open(os.path.join(t, "radio", "EXTRA.LUA"), "w").write('return "@i18n(widgets.dashboard.nowhere)@"\n')
        found = run([t], "edgetx", None, root, no_luac=True, quiet=True, suite_root=suite)
        key_cases += 1
        if not any("'widgets.dashboard.nowhere' is not in the suite's English table" in p for p in found):
            print(f"FAIL unknown key in a .LUA file: not named (got: {found})")
            failures += 1
        # Languages: a declared language needs a real translation of every key. The fixture declares
        # en and de, which is green above; fr marks its entry needs_translation, es lacks the key, it
        # has no table at all.
        for lang, expect in (("fr", "language 'fr' is declared, but"),
                             ("es", "language 'es' is declared, but"),
                             ("it", "the suite has no table")):
            root = os.path.join(tmp, "keys_lang_" + lang)
            t = make_fixture(root)
            edit_manifest(t, languages=["en", lang])
            found = run([t], "edgetx", None, root, no_luac=True, quiet=True, suite_root=suite)
            key_cases += 1
            if not any(expect in p for p in found):
                print(f"FAIL language {lang}: no red line containing {expect!r} (got: {found})")
                failures += 1
        root = os.path.join(tmp, "keys_noresolver")
        t = make_fixture(root)
        found = run([t], "edgetx", None, root, no_luac=True, quiet=True, suite_root=os.path.join(tmp, "nosuite"))
        key_cases += 1
        if not any("key check could not run" in p for p in found):
            print(f"FAIL missing resolver: not red (got: {found})")
            failures += 1
        # The template a contributor starts from passes the rules as soon as it has its screenshots.
        template = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "template", "my-theme")
        if os.path.isdir(template):
            root = os.path.join(tmp, "template")
            t = os.path.join(root, "themes", "my-theme")
            shutil.copytree(template, t)
            for phase in ALWAYS:
                write_png(os.path.join(t, "screenshots", phase + ".png"), 800, 480)
            found = run([t], own_suite, None, root, quiet=True)
            key_cases += 1
            if found:
                print(f"FAIL template/my-theme is red ({found})")
                failures += 1
        root = os.path.join(tmp, "ethos")
        t = make_fixture(root)
        edit_manifest(t, resolutions=["480x272"])
        if not any("not one this suite supports" in p for p in run([t], "ethos", None, root, no_luac=True, quiet=True)):
            print("FAIL 480x272 on ethos stayed green")
            failures += 1
        ethos = {
            "": None,
            "x = 1": "sets the global `x`",
            "local r = loadfile": "a file loader of its own",
            "local r = rfsuite.session": "own table `rfsuite`",
            "local r = io.open": "uses `io`",
            "local r = os.remove": "uses `os.remove`",
            "local r = os": "uses `os` whole",
            "local r = system.registerTask": "uses `system.registerTask`",
            "form.clear()": "outside configure.lua",
            "local r = _ENV": "the global table",
            'suite.run("none.lua", 1)': "no such file in radio/",
            'suite.read("PID")': "has no `suite.read`",
            'suite.savePreference("a", 1)': "in configure.lua alone",
            "local r = lcd.drawTex": "uses `lcd.drawTex`",
            'local r = lcd.loadBitmap("a.png")': "uses `lcd.loadBitmap`",
            'local r = { title = "%.1f" }': None,
            'local r = { title = "50%L" }': "is plain text",
            'local r = { title = "Volts %.1f" }': "is plain text",
            "local r = suite.run": "as a plain string",
            'suite.load("init.lua", 1)': "the name of the file alone",
            "local r = ...": "by another way than",
            "local t = { suite }": "hands `suite` on",
        }
        if own_suite == "ethos" and not shutil.which("luac5.4") and not shutil.which("luac54"):
            print("FAIL luac5.4 is not on the PATH: the list of allowed names cannot be tested")
            failures += 1
        for n, (source, expect) in enumerate(ethos.items() if shutil.which("luac5.4") or shutil.which("luac54") else ()):
            root = os.path.join(tmp, f"ethos_{n}")
            t = make_fixture(root)
            for name in os.listdir(os.path.join(t, "radio")):
                if name not in ("init.lua", "inflight.lua", "configure.lua"):
                    with open(os.path.join(t, "radio", name), "w", newline="\n") as f:
                        f.write("local suite, more = ...\nlocal many = { " + ", ".join(f'"c{i}"' for i in range(300)) + " }\n"
                                "lcd.font(FONT_L)\nlocal now, name = os.clock(), model.name()\n"
                                'suite.run("init.lua", many)\n' + source + "\nreturn { now, name, suite.state }\n")
            edit_manifest(t, resolutions=["800x480", "480x320", "640x360"])
            found = run([t], "ethos", None, root, quiet=True)
            key_cases += 1
            if (expect is None and found) or (expect and not any(expect in p for p in found)):
                print(f"FAIL ethos, {source or 'the green fixture'}: {found}")
                failures += 1
    print(f"self-test: {len(mutations) + len(lua_mutations) + 8 + key_cases} cases, {failures} failure(s)")
    return failures == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", choices=sorted(SUITES))
    ap.add_argument("--base", help="git ref to compare against for the version rule")
    ap.add_argument("--no-luac", action="store_true", help="skip what needs the Lua compiler (says so)")
    ap.add_argument("--suite-root", help="a checkout of the suite at a tested version: check translation keys")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("themes", nargs="*", help="theme folders (default: every folder under themes/)")
    ap.add_argument("--allow-internals", action="store_true",
                    help="for a theme shipped with the suite, which may use the suite's own files")
    a = ap.parse_args()
    if a.self_test:
        return 0 if self_test(a.suite or "edgetx") else 1
    if not a.suite:
        ap.error("--suite is required")
    repo_root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    paths = a.themes
    themes_dir = os.path.join(repo_root, "themes")
    if not paths and os.path.isdir(themes_dir):
        paths = sorted(os.path.join(themes_dir, d) for d in os.listdir(themes_dir)
                       if os.path.isdir(os.path.join(themes_dir, d)))
    if not os.path.isfile(os.path.join(repo_root, MAINTAINED)):
        print(f"RED  {MAINTAINED} is missing; it is [] while no theme is marked")
        return 1
    if not paths:
        problems = []
        read_maintained(repo_root, a.base, problems)
        print("\n".join(["RED  " + p for p in problems] + ["no theme folders found"]))
        return 1 if problems else 0
    if a.suite_root and not os.path.isdir(a.suite_root):
        ap.error(f"--suite-root {a.suite_root} is not a folder")
    return 1 if run(paths, a.suite, a.base, repo_root, no_luac=a.no_luac, suite_root=a.suite_root,
                    internals=not a.allow_internals) else 0


if __name__ == "__main__":
    sys.exit(main())
