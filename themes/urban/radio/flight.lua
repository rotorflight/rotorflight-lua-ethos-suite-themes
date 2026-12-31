local suite = ...
local Draw = suite.load("draw.lua")
local parts = suite.load("parts.lua")
local gauge = suite.load("gauge.lua")
local options = suite.load("options.lua")
local state, C, settings = suite.state, parts.colors, parts.settings
local text, strong, number = parts.text, parts.strong, parts.number
local page, full

-- postflight.lua lays its table over these boxes then.
local function landed()
  return state.flightMode == "postflight" or state.flightMode == "offline"
end

local governor = {
  [0] = "@i18n(theme.gov_off)@",
  "@i18n(theme.gov_idle)@",
  "@i18n(theme.gov_spool)@",
  "@i18n(theme.gov_recovery)@",
  "@i18n(theme.active)@",
  "@i18n(theme.gov_throttle_off)@",
  "@i18n(theme.gov_lost)@",
  "@i18n(theme.gov_autorotation)@",
  "@i18n(theme.gov_bailout)@",
  "@i18n(theme.gov_bypass)@",
}

local rows = {}
for i = 1, 5 do
  rows[i] = options.byName[settings["row" .. i]]
end

local date = settings.clock == "date_time"
local clockFormat = date and "%d.%m.%y  %H:%M" or "%H:%M"
local clockSample = date and "88.88.88  88:88" or "88:88"

local function prepare(w, h)
  local bar, body = h * 75 // 1000, h * 85 // 100
  local side = w * 2 // 5
  local inner = side - 10
  local rest = body * 68 // 100
  local meta, gov, profiles = rest * 28 // 100, rest * 30 // 100, rest * 26 // 100
  local small, large = 42, 55
  local totals = parts.labels({ "@i18n(widgets.dashboard.flights)@", "@i18n(theme.total_time)@" },
    inner // 2 - 4, meta * small // 100, true)
  local drive = parts.labels({ "@i18n(theme.governor)@", "@i18n(widgets.dashboard.throttle)@" },
    inner * 38 // 100, gov * small // 100, true)
  local profile = parts.labels({ "@i18n(widgets.dashboard.profile)@", "@i18n(theme.rate)@", "@i18n(theme.battery_profile)@" },
    inner // 3 - 4, profiles * 44 // 100, true)
  if profile[3].text ~= "@i18n(theme.battery_profile)@" then
    profile = parts.labels({ "@i18n(widgets.dashboard.profile)@", "@i18n(theme.rate)@", "@i18n(theme.battery_profile_short)@" },
      inner // 3 - 4, profiles * 44 // 100, true)
  end
  return {
    w = w, h = h, full = suite.isFullScreen(w, h) == true,
    clock = parts.face(clockSample, w * 23 // 100 - 6, bar - 3),
    link = parts.face("100%", w * 15 // 100, bar - 3),
    flights = totals[1], total = totals[2],
    totals = parts.face("888:88 h", inner // 2, meta * large // 100),
    governor = drive[1], throttle = drive[2],
    throttleValue = parts.face("100%", inner * 38 // 100, gov * large // 100),
    word = { inner * 62 // 100, gov * large // 100 },
    pid = profile[1], rate = profile[2], profile = profile[3],
    profileValue = parts.face("888", inner // 3, profiles * 53 // 100),
  }
end

local function prepareGauge(view)
  return gauge.prepare(view.w // 5, view.h * 85 // 100)
end

local function prepareRows(view)
  local inner, bar = view.w * 2 // 5 - 10, view.h * 75 // 1000
  local names, fields = {}, {}
  for i, row in ipairs(rows) do names[i] = row[3] and row[2] or "" end
  names = parts.labels(names, inner * 55 // 100 - 3, bar - 2)
  for i, row in ipairs(rows) do
    if row[3] then fields[i] = { label = names[i], width = inner * 45 // 100, height = view.h * 85 // 100 // 5 - 3 } end
  end
  return fields
end

local function update(view)
  local name = parts.name()
  if view.name ~= name then
    view.name = name
    view.model = parts.label("@i18n(theme.model)@: " .. name, view.w * 29 // 100 - 6, view.h * 75 // 1000 - 2)
  end
  local status, color = parts.arm()
  if view.status ~= status then
    view.status = status
    view.arm = parts.label(status, view.w * 40 // 100, view.h * 75 // 1000 - 2)
  end
  view.color = color
  local word = governor[suite.getSensor("governor")] or "-"
  if view.said ~= word then
    view.said, view.gov = word, parts.label(word, view.word[1], view.word[2])
  end
end

local function updateRows(view)
  for i, row in ipairs(rows) do
    local field = view.rows[i]
    if field then
      local value, unit = suite.getSensor(row[1])
      -- A reading that is gone keeps its place, so that nothing is measured anew.
      unit = settings.units == "on" and (unit or field.unit) or ""
      if field.unit ~= unit then
        field.unit = unit
        local room = field.width
        if unit ~= "" then
          field.unitFace = parts.face(unit, room // 2, field.height, true)
          room = room - field.unitFace.width - 3
        end
        -- The cell voltage is the figure that counts, so the others stay below its size.
        field.figure = parts.face(row[3], room, field.height, row[1] ~= "cell_voltage" and 1 or 0)
      end
      field.value = number(value, row[4])
      field.color = parts.temperature(row[1], value)
    end
  end
end

local function covered(view)
  full = view and view.full
  return landed() or full and page
end

local ground, current, own = parts.screen(prepare, update, covered)

local function visible()
  if not landed() and not (full and page) then return current() end
end

local function top(x, y, w, h)
  local view = visible()
  if not view then return end
  local middle = y + h // 2
  local clockX = x + 5
  if state.armed then clockX = clockX + parts.badge(w) end
  text(view.clock, clockX, middle, os.date(clockFormat))
  local quality, unit = suite.getSensor("rssi")
  local left = x + w * 42 // 100
  local height = math.max(3, h // 3)
  lcd.color(C.label)
  lcd.drawFilledRectangle(left - 1, middle - height // 2 - 1, w * 21 // 100 + 2, height + 2)
  Draw.bar(left, middle - height // 2, w * 21 // 100, height, (quality or 0) / 100, C.ok, C.track)
  if quality then text(view.link, x + w * 79 // 100, middle, number(quality, "%.0f", unit), C.text, RIGHT) end
  parts.line(x, y + h - 1, w)
end

local function stack(label, face, x, y, height, value)
  local top = y + (height - label.height - face.height) // 2
  text(label, x, top + label.height // 2, nil, C.label, CENTERED)
  text(face, x, top + label.height + face.height // 2, value, C.text, CENTERED)
end

local function left(x, y, w, h)
  local view = visible()
  if not view then return end
  x, w = x + 5, w - 10
  local image = h * 32 // 100
  local rest = h - image
  local meta, gov = rest * 28 // 100, rest * 30 // 100
  y = y + image
  parts.line(x, y, w)
  stack(view.flights, view.totals, x + w // 4, y, meta, parts.flights())
  stack(view.total, view.totals, x + w * 3 // 4, y, meta, parts.total())
  y = y + meta
  parts.line(x, y, w)
  local throttle = number(suite.getSensor("throttle_percent"), "%.0f", "%")
  if state.rfConnected and state.armedSeen and not state.armed then
    throttle = "@i18n(theme.throttle_safe)@"
  end
  stack(view.governor, view.gov, x + w * 31 // 100, y, gov)
  stack(view.throttle, view.throttleValue, x + w * 81 // 100, y, gov, throttle)
  y = y + gov
  parts.line(x, y, w)
  y = y + rest * 16 // 100
  parts.line(x, y, w)
  local height = rest - meta - gov - rest * 16 // 100
  stack(view.pid, view.profileValue, x + w // 6, y, height, number(suite.getSensor("pid_profile"), "%.0f"))
  stack(view.rate, view.profileValue, x + w // 2, y, height, number(suite.getSensor("rate_profile"), "%.0f"))
  stack(view.profile, view.profileValue, x + w * 5 // 6, y, height, number(suite.getSensor("battery_profile"), "%.0f"))
end

local function battery(x, y, w, h)
  local view = visible()
  if not view then return end
  if view.gauge then gauge.paint(view.gauge, x, y, w) end
end

local function values(x, y, w, h)
  local view = visible()
  if not view or not view.rows then return end
  updateRows(view)
  for i = 1, 5 do
    local field = view.rows[i]
    local middle = y + h * (2 * i - 1) // 10
    if field then
      text(field.label, x + 5, middle, nil, C.label)
      local right = x + w - 5
      if field.unit ~= "" and field.value ~= "-" then
        text(field.unitFace, right, middle, field.unit, C.tick, RIGHT)
        right = right - field.unitFace.width - 3
      end
      strong(field.figure, right, middle, field.value, field.color, RIGHT)
    end
    if i < 5 then parts.line(x + 5, y + h * i // 5, w - 10) end
  end
end

local function foot(x, y, w, h)
  local view = visible()
  if not view then return end
  parts.line(x, y, w)
  text(view.model, x + 5, y + h // 2)
  text(view.arm, x + w // 2, y + h // 2, nil, view.color, CENTERED)
end

local function detail(x, y, w, h)
  if page and full then page.paint(x, y, w, h) end
end

local function close()
  page = nil
end

-- In full screen alone (`touch` below).
local function tap(x, y, w, h)
  if landed() then return end
  if page then
    if page.closeAt(x, y, w, h) then close() end
  elseif x >= w * 0.4 and x < w * 0.6 and y >= h * 0.08 and y < h * 0.92 then
    page = suite.run("battery.lua")
    page.prepare(w, h)
  end
end

local function native(box, x, y, w, h)
  box.x_pct, box.y_pct, box.w_pct, box.h_pct = x, y, w, h
  box.bgcolor, box.color, box.textcolor, box.titlecolor = C.ground, C.text, C.text, C.label
  box.fillcolor, box.fillbgcolor = C.ok, C.track
  box.fillwarncolor, box.fillcritcolor = C.warn, C.critical
  box.padding = 0
  return box
end

-- What blocks arming, in the warning colour, else the arm state in the words of the suite. Those can be in another
-- language than the theme's, so the English ones are among them.
local arming = native({ type = "text", subtype = "armflags" }, 0.02, 0.685, 0.36, 0.085)
arming.textcolor = C.warning
arming.thresholds = {}
for i, word in ipairs({ "@i18n(widgets.governor.ARMED)@", "@i18n(widgets.governor.DISARMED)@", "ARMED", "DISARMED", "...", "-" }) do
  arming.thresholds[i] = { value = word, textcolor = C.text }
end

-- What the speed controller says of itself stands at the right of the foot, and nothing where none answers.
local esc = native({ type = "text", subtype = "escstatus", novalue = "", valuealign = "right" }, 0.66, 0.932, 0.33, 0.064)
esc.bgcolor = C.ground

local gaugeBox, rowsBox = parts.box(0.4, 0.075, 0.2, 0.85, battery), parts.box(0.6, 0.075, 0.4, 0.85, values)
gaugeBox.wakeup, rowsBox.wakeup = own("gauge", prepareGauge), own("rows", prepareRows)

local boxes = {
  ground,
  parts.box(0, 0, 1, 0.075, top),
  parts.box(0, 0.075, 0.4, 0.85, left),
  native({ type = "image", subtype = "model", image = suite.logo(settings.scheme) }, 0.01, 0.085, 0.38, 0.26),
  arming,
  gaugeBox,
  rowsBox,
  parts.box(0, 0.925, 1, 0.075, foot),
  esc,
}

for _, entry in ipairs(suite.standardHeaderBoxes()) do
  if entry.source == "txbatt" then
    local tx = {}
    for key, value in pairs(entry) do tx[key] = value end
    native(tx, 0.8, 0, 0.19, 0.07).bgcolor = C.ground
    boxes[#boxes + 1] = tx
    break
  end
end

boxes[#boxes + 1] = parts.box(0, 0, 1, 1, detail)
return { boxes = boxes, tap = tap, touch = "fullscreen", close = close, landed = landed }
