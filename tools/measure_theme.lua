-- Runs the EdgeTX suite's own instruction measurement with one theme from this repository.
--
--   cd <suite checkout>
--   lua5.3 <this repository>/tools/measure_theme.lua <theme's radio/ folder> <id> [<W>x<H>]
--
-- A theme whose init.lua names another file than preflight.lua for `preflight` is measured with that
-- name in the environment variable THEME_PREFLIGHT, as tools/suite_checks.py sets it.
--
-- bin/accounting/measure.lua measures every folder under the suite's shipped-theme folder, so
-- tools/suite_checks.py copies the theme there first (as `under-test`). A theme from this
-- repository loads its own helper files from the user theme folder, which the measurement's
-- stubs answer from a card of their own in the temp directory, emptied when the run starts. This
-- script puts the theme onto that card as well, so those loads find their files. Linux and macOS
-- only (it copies with cp).
--
-- Two things it changes in the run, and nothing else:
--   * with <W>x<H>, the scene that measures this theme runs in a widget zone and on a screen of
--     that size (`ZONE`, LCD_W, LCD_H). Every other scene keeps the suite's 800x458: some of them
--     check that a layout for that zone was drawn and stop the run at any other. The line that
--     starts the themes' scenes must be found exactly once, or the run stops: a suite that changed
--     it would otherwise be measured at a size nobody asked for. After the run the script checks
--     that the theme's scene did run at that size;
--   * it records whether the theme's preflight module ran to the end and returned a table. The
--     widget shows Default in place of a theme it cannot load and measures that instead, so a row
--     alone cannot tell the two apart. The answer is printed after the run, with the caller's
--     token: `THEME LOADED <token>` or `THEME NOT LOADED <token>`.

local radio, id, size = arg and arg[1], arg and arg[2], arg and arg[3]
if not radio or not id then
  io.stderr:write("usage: lua5.3 measure_theme.lua <radio folder> <id> [<W>x<H>]   (a one-line token on stdin)\n")
  os.exit(2)
end
local zoneW, zoneH
if size then
  zoneW, zoneH = size:match("^(%d+)x(%d+)$")
  if not zoneW then
    io.stderr:write("measure_theme.lua: the size must be <W>x<H>, not " .. size .. "\n")
    os.exit(2)
  end
end

-- A token from the caller, read before any theme code runs and kept in a local, is printed once
-- measure.lua has returned. Output after a theme ended the process early has no such line.
local token = io.read("l")
if not token or token == "" then
  io.stderr:write("measure_theme.lua: no token on stdin\n")
  os.exit(2)
end
local printLine = print

-- The preflight module the theme's init.lua names. suite_checks.py reads it there, where strings and
-- comments are told apart, and hands it over; without that it is the file a theme has by default.
local preflightFile = os.getenv("THEME_PREFLIGHT") or "preflight.lua"
local preflightRan = false

local function copyTheme(dest)
  local ok = os.execute(string.format('mkdir -p "%s" && cp -R "%s/." "%s/"', dest, radio, dest))
  if not ok then error("could not copy the theme to " .. dest) end
end

local realLoadfile = loadfile
loadfile = function(path, ...)
  local chunk, err = realLoadfile(path, ...)
  if chunk and type(path) == "string" and path:match("stubs[/\\]edgetx%.lua$") then
    return function(...)
      local Stubs = chunk(...)
      -- The user folder of the suite release being measured: lib/paths.lua names it where the
      -- release has that file; older releases use /SCRIPTS/TOOLS/rfsuite.user. Only that one is
      -- seeded -- creating the old folder beside the new one would make the suite treat the card
      -- as not yet moved. The stubs answer /SCRIPTS/<rest> at <card>/<rest>.
      local userRoot = "/SCRIPTS/TOOLS/rfsuite.user"
      local f = io.open("src/rfsuite/lib/paths.lua", "r")
      if f then
        local text = f:read("a")
        f:close()
        userRoot = text:match('user%s*=%s*"([^"]+)"') or userRoot
      end
      local rest = userRoot:match("^/SCRIPTS/(.+)$")
      if not rest then error("unexpected user folder " .. userRoot) end
      local function seed()
        copyTheme(Stubs.cardRoot .. "/" .. rest .. "/dashboard/" .. id)
      end
      -- measure.lua empties the card once before anything is measured, measures the themes, and
      -- empties it again before the tool pages. The theme stays on the card from the first empty
      -- to the second only: on the card any longer, it would also appear in the dashboard
      -- settings pages the later rows measure, whose menus the run then cannot follow.
      local clearCard = Stubs.clearCard
      local cleared = 0
      Stubs.clearCard = function(...)
        clearCard(...)
        cleared = cleared + 1
        if cleared == 1 then seed() end
      end
      return Stubs
    end
  end
  -- The theme's preflight module, as the copy under test: note that its body ran to the end and
  -- returned a table. An error inside it propagates unchanged, to the widget's own pcall.
  if chunk and type(path) == "string"
      and path:sub(-#("/themes/under-test/" .. preflightFile)) == "/themes/under-test/" .. preflightFile then
    return function(...)
      local result = table.pack(chunk(...))
      if type(result[1]) == "table" then preflightRan = true end
      return table.unpack(result, 1, result.n)
    end
  end
  return chunk, err
end

local MEASURE = "bin/accounting/measure.lua"
local f = assert(io.open(MEASURE, "r"))
local source = f:read("a")
f:close()
local sized = 0
if zoneW then
  local line = '\n  local run = (theme == "default") and base or runScenario("system/" .. theme, 160)\n'
  local at, till = source:find(line, 1, true)
  if not at or source:find(line, till + 1, true) then
    io.stderr:write("measure_theme.lua: the line that measures a theme was not found exactly once in "
      .. MEASURE .. "; the size cannot be set, so nothing is measured\n")
    os.exit(3)
  end
  -- On that same line, so that the line numbers of an error stay the file's own.
  source = source:sub(1, at - 1)
    .. '\n  local run = (theme == "default") and base or __atSize(theme, runScenario, World, ZONE)\n'
    .. source:sub(till + 1)
  local w, h = math.tointeger(tonumber(zoneW)), math.tointeger(tonumber(zoneH))
  __atSize = function(theme, runScenario, World, ZONE)
    if theme ~= "under-test" then return runScenario("system/" .. theme, 160) end
    local zw, zh, reset = ZONE.w, ZONE.h, World.reset
    ZONE.w, ZONE.h = w, h
    -- The scene starts a new world, which sets the screen to 800x480; the size goes on after that.
    World.reset = function(...)
      reset(...)
      LCD_W, LCD_H = w, h
    end
    local run = runScenario("system/" .. theme, 160)
    World.reset = reset
    if run.widget.zone.w == w and run.widget.zone.h == h and LCD_W == w and LCD_H == h then sized = sized + 1 end
    ZONE.w, ZONE.h = zw, zh
    LCD_W, LCD_H = 800, 480
    return run
  end
end

arg = { [0] = MEASURE }
assert(load(source, "@" .. MEASURE))()
if zoneW and sized ~= 1 then
  io.stderr:write("measure_theme.lua: the theme's scene did not run once at " .. zoneW .. "x" .. zoneH .. "\n")
  os.exit(3)
end
printLine((preflightRan and "THEME LOADED " or "THEME NOT LOADED ") .. token)
printLine("MEASUREMENT COMPLETE " .. token)
