-- Runs one theme of this repository in the Ethos suite's own dashboard widget, through every phase.
--
--   cd <suite checkout>
--   lua5.4 <this repository>/tools/measure_theme_ethos.lua <the theme's prepared radio/ folder> <W>x<H>
--
-- A one-line token on stdin is read before any code of the theme runs and printed in the last line,
-- so output of a run that the theme ended early can be told from a whole one.
--
-- The widget runs on the stubs of the suite's bin/perf/instruction_harness.lua. Printed is, for each phase,
-- the dearest wakeup and the dearest paint in Lua instructions, the theme's and the suite's together, and as SAID what
-- went wrong: what the suite prints about the theme (a file that did not load, a failed box, tap or swipe), an error
-- in a callback, a phase whose file was not loaded or that draws nothing, a box type the suite does not have. In each
-- phase the layout is tapped once and swiped twice to each side. Then the settings page is opened and saved.

local radio, size = arg[1], arg[2]
local W, H_ = tostring(size):match("^(%d+)x(%d+)$")
local token = io.read("l")
if not radio or not W or not token or token == "" then
  io.stderr:write("usage: lua5.4 measure_theme_ethos.lua <radio folder> <W>x<H>   (a one-line token on stdin)\n")
  os.exit(2)
end
local printLine, openFile = print, io.open
local H = dofile("bin/perf/instruction_harness.lua")
H.window.w, H.window.h = tonumber(W), tonumber(H_)

local USER = "SCRIPTS:/rfsuite.user/dashboard/under-test/"
local function inTheme(path)
  path = tostring(path)
  return path:sub(1, #USER) == USER and radio .. "/" .. path:sub(#USER + 1)
end
local said, seen = {}, {}
local function say(line)
  if not seen[line] then
    seen[line] = true
    said[#said + 1] = line
  end
end

local suiteLoadfile, loadedFiles = loadfile, {}
loadfile = function(path, ...)
  local file = inTheme(path)
  if not file then
    local chunk, err = suiteLoadfile(path, ...)
    if not chunk and tostring(path):find("widgets/dashboard/objects/", 1, true) then say("there is no box of this kind: " .. path) end
    return chunk, err
  end
  loadedFiles[path:sub(#USER + 1)] = true
  local f = openFile(file, "rb")
  if not f then return nil, "cannot open " .. file end
  local source = f:read("a")
  f:close()
  -- The counter counts what comes from this folder.
  return load(source, "@/src/rfsuite/theme/" .. path:sub(#USER + 1), "t")
end
os.stat = function(path)
  local file = inTheme(path)
  local f = file and openFile(file, "rb")
  if not f then return not file and {size = 1000} or nil end
  local bytes = f:seek("end")
  f:close()
  return {size = bytes}
end

local suitePrint = print
print = function(...)
  local parts = table.pack(...)
  for i = 1, parts.n do parts[i] = tostring(parts[i]) end
  local line = table.concat(parts, " ")
  if line:find("not loaded, using Default", 1, true) or line:find(" failed: ", 1, true) or line:find("given up", 1, true) then say(line) end
  suitePrint(...)
end

H.settings = {dashboard = {use_same_theme = true, theme_preflight = "user/under-test"}}
local requireModule = assert(loadfile("lib/require.lua"))()
local bus = requireModule("lib/bus.lua")
requireModule("widgets/dashboard.lua").init({})
local dashboard = H.registered.widgets[1]
local widget = dashboard.create()

-- What is drawn, to see a screen that stays empty. What the dashboard lays under and over a theme
-- does not count.
local drawn, grounding = 0, false
local utils = requireModule("widgets/dashboard/context.lua").widgets.dashboard.utils
for _, name in ipairs({"setBackgroundColourBasedOnTheme", "drawScreenBorder"}) do
  local lay = assert(utils[name])
  utils[name] = function(...)
    grounding = true
    lay(...)
    grounding = false
  end
end
for _, name in ipairs({"drawText", "drawNumber", "drawLine", "drawRectangle", "drawFilledRectangle", "drawCircle", "drawFilledCircle",
    "drawFilledTriangle", "drawAnnulusSector", "drawBitmap", "drawMask", "drawPoint", "drawTriangle", "renderQrCode"}) do
  local draw = lcd[name]
  lcd[name] = function(...)
    if not grounding and not debug.getinfo(2, "S").source:find("widgets/dashboard.lua", 1, true) then drawn = drawn + 1 end
    return draw(...)
  end
end
local function call(name, ...)
  local result
  local cost = H.measure(function(...)
    local ok, err = pcall(dashboard[name], widget, ...)
    if not ok then say("error in " .. name .. ": " .. tostring(err)) end
  end, ...)
  return cost
end

local manifest = loadfile(USER .. "init.lua")()
local rows = {}
local function phase(name, file, mode, armed, connected)
  local wakeup, paint, empty = 0, 0, false
  local function ticks(n)
    for i = 1, n do
      H.advance(0.05)
      if i % 3 == 1 then
        local snapshot = H.sessionSnapshot(armed)
        snapshot.flightState, snapshot.armedUnconfirmed, snapshot.connected = mode, armed, connected
        if not connected then snapshot.isArmed = nil end
        bus.publish("session.update", snapshot)
      end
      wakeup = math.max(wakeup, call("wakeup"))
      drawn = 0
      paint = math.max(paint, call("paint"))
    end
    empty = empty or drawn == 0
  end
  ticks(40)
  local x, y = H.window.w // 2, H.window.h // 2
  for _, way in ipairs({0, 1, -1, -1, 1}) do
    call("event", EVT_TOUCH, TOUCH_START, x, y)
    if way ~= 0 then
      for step = 1, 4 do call("event", EVT_TOUCH, TOUCH_MOVE, x + way * step * 25, y) end
    end
    call("event", EVT_TOUCH, TOUCH_END, x + way * 100, y)
    ticks(12)
  end
  if not loadedFiles[manifest[file] or file .. ".lua"] then say(name .. ": its file was not loaded") end
  if empty then say(name .. ": nothing is drawn") end
  rows[#rows + 1] = string.format("  %-10s wakeup %6d  paint %6d", name, wakeup, paint)
end
H.start()
phase("preflight", "preflight", "preflight", false, true)
phase("armed", "preflight", "armed", true, true)
phase("inflight", "inflight", "inflight", true, true)
phase("link-lost", "postflight", "offline", true, false)
phase("postflight", "postflight", "postflight", false, true)
phase("offline", "postflight", "offline", false, false)
H.stop()

local page = openFile(radio .. "/configure.lua", "rb")
if page then
  page:close()
  local ok, err = pcall(function()
    local contract = assert(loadfile("widgets/dashboard/theme_contract.lua"))()
    contract.refresh({})
    -- A short test of the page. It is opened three times, each time with what was set before: it is built, its fields are
    -- read and set one after the other, and it writes where it can. No button is pressed and no value typed. Every call that
    -- adds something hands something back, and so does a panel's addLine: a page that goes on only with what it was handed
    -- would leave its fields out here otherwise, and pass.
    local fields, third = {}, false
    local function place() return {x = 0, y = 0, w = 100, h = 30} end
    local function thing() return H.permissive({addLine = thing, rect = place}) end
    form = setmetatable({
      height = function() return H.window.h end,
      clear = function() fields = {} end,
      getFieldSlots = function(_, slots)
        local places = {}
        for i = 1, #(slots or {0}) do places[i] = place() end
        return places
      end,
    }, {__index = function(_, name)
      return function(...)
        if name:find("^add%a+Field$") then
          local get, set, off
          for i = 3, select("#", ...) do  -- behind the line and the place
            local given = select(i, ...)
            if type(given) == "function" then get, set = get or given, set or get and given end
          end
          local _, _, low, high = ...
          fields[#fields + 1] = function(on)
            assert(get and set, name .. " without a getter and a setter")
            local value = get()
            if on and (value or name ~= "addBooleanField") then return end
            if name == "addBooleanField" then value = not value
            elseif type(low) == "number" and type(high) == "number" then value = math.min(math.max(value, low), high) end
            if not (off and third) then set(value) end
          end
          return H.permissive({addLine = thing, rect = place, enable = function(_, on) off = on == false end})
        end
        return thing()
      end
    end})
    local context = requireModule("widgets/dashboard/context.lua")
    local module = assert(loadfile(USER .. "configure.lua"))(contract.create(context, "user/under-test", USER:sub(1, -2), true))
    for opened = 1, 3 do
      fields, third = {}, opened == 3
      module.configure()
      -- By number, since a setter may build the page again; the end is far above what a page has. The third time the switches
      -- that are off are set on first: a field above the one that brings it is there for the walk then. One the page has
      -- disabled is read alone that time.
      for _, on in ipairs(third and {true, false} or {false}) do
        for i = 1, 200 do
          if fields[i] then fields[i](on) end
        end
      end
      if module.write then module.write() end
    end
  end)
  if not ok then say("the settings page: " .. tostring(err)) end
end

for _, row in ipairs(rows) do printLine(row) end
for _, line in ipairs(said) do printLine("  SAID " .. line) end
printLine("MEASUREMENT COMPLETE " .. token)
