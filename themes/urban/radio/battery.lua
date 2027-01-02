local suite = ...
local shape = suite.load("shape.lua")
local parts = suite.load("parts.lua")
local C, state = parts.colors, suite.state
local text, strong, number, pair = parts.text, parts.strong, parts.number, parts.pair
local views = {}

local function measure(w, h)
  local width, bar = w - 24, h // 8
  local body = h * 42 // 100
  return {
    close = math.max(28, bar - 6),
    title = parts.label("@i18n(widgets.dashboard.battery)@", width * 22 // 100, bar * 6 // 10),
    lost = parts.label("@i18n(theme.link_lost)@", width * 37 // 100, bar * 6 // 10),
    none = parts.label("@i18n(theme.no_fc)@", width * 37 // 100, bar * 6 // 10),
    profile = parts.label("@i18n(widgets.dashboard.profile)@", width // 5, bar // 2, true),
    capacity = parts.label("@i18n(theme.capacity)@", width // 5, bar // 2, true),
    header = parts.face("88888 mAh", width // 5, bar // 2),
    cell = parts.label("@i18n(theme.cell_voltage)@", width * 68 // 100, bar // 2),
    volts = parts.face("8.88 V", width * 28 // 100, bar),
    percent = parts.face("100%", width * 40 // 100, body * 7 // 10),
    cells = parts.face("12S", width // 5, body // 5),
    used = parts.face("88888 mAh", width // 4, body // 5),
    pack = parts.label("@i18n(theme.batt_pack)@", width // 2, bar // 2),
    minimum = parts.label("@i18n(theme.cell_min)@", width // 2, bar // 2),
    foot = parts.face("88.88 V", width // 2, bar),
  }
end

local function prepare(w, h)
  local key = w * 65536 + h
  if not views[key] then views[key] = measure(w, h) end
  return views[key]
end

local function pill(face, x, middle, width, height, value)
  shape.round(x, middle - height // 2, width, height, height // 2, C.pill)
  text(face, x + width // 2, middle, value, C.white, CENTERED)
end

local function battery(view, x, y, w, h)
  local cap, pad = w // 50, h // 10
  local width, radius = w - cap, h // 10
  local middle = y + h // 2
  shape.round(x + width - 6, middle - h // 6, cap + 6, h // 3, 5, C.label)
  shape.frame(x, y, width, h, radius, 1, C.label, C.ground)
  local fuel, fill, percent = parts.fuel()
  local left, inner = x + pad, width - 2 * pad
  local lit = math.max(1, fuel // 10)
  for i = 1, 10 do
    local from, to = left + (i - 1) * inner // 10, left + i * inner // 10 - 4
    local color = i <= lit and fill or C.empty
    if i == 1 or i == 10 then
      shape.round(from, y + pad, to - from, h - 2 * pad, radius // 2, color)
      lcd.drawFilledRectangle(i == 1 and (from + to) // 2 or from, y + pad, (to - from) // 2, h - 2 * pad)
    else
      lcd.color(color)
      lcd.drawFilledRectangle(from, y + pad, to - from, h - 2 * pad)
    end
  end
  strong(view.percent, x + width // 2, middle, percent, C.ink, CENTERED)
  local height = view.used.height + 8
  local cellsW, usedW = view.cells.width + height, view.used.width + height
  pill(view.cells, left + 10, middle, cellsW, height, parts.cells())
  pill(view.used, left + inner - 14 - usedW, middle, usedW, height, number(suite.getSensor("consumption"), "%.0f", " mAh"))
end

local function paint(x, y, w, h)
  local view = prepare(w, h)
  lcd.color(C.ground)
  lcd.drawFilledRectangle(x, y, w, h)
  x, w = x + 12, w - 24
  local bar = h // 8
  local closeSize = view.close
  local closeX, closeY = x + w - closeSize, y + 3
  shape.frame(closeX, closeY, closeSize, closeSize, 8, 2, C.label, C.ground)
  lcd.color(C.label)
  local a, b = closeSize // 4, closeSize * 3 // 4
  for i = -1, 1 do
    lcd.drawLine(closeX + a + i, closeY + a, closeX + b + i, closeY + b)
    lcd.drawLine(closeX + b + i, closeY + a, closeX + a + i, closeY + b)
  end
  if state.rfConnected then
    text(view.title, x + (state.armed and parts.badge(w) or 0), y + bar // 2)
  else
    -- The page covers the foot, where this stands else.
    local _, color = parts.connection()
    text(state.flightMode == "inflight" and view.lost or view.none, x, y + bar // 2, nil, color)
  end
  pair(x + w * 46 // 100, y + bar // 2, view.profile, view.header,
    number(suite.getSensor("battery_profile"), "%.0f"))
  pair(x + w * 72 // 100, y + bar // 2, view.capacity, view.header,
    number(state.batteryCapacity, "%.0f", " mAh"))
  parts.line(x, y + bar, w)
  local cell = suite.getSensor("cell_voltage")
  text(view.cell, x, y + h * 18 // 100, nil, C.label)
  local track = w * 68 // 100
  shape.bar(x, y + h * 23 // 100, track, h // 20, cell and (cell - 3.0) / 1.2 or 0, C.neutral, C.track)
  strong(view.volts, x + w, y + h * 23 // 100, number(cell, "%.2f", " V"), C.text, RIGHT)
  battery(view, x, y + h * 34 // 100, w, h * 42 // 100)
  pair(x + w // 4, y + h * 88 // 100, view.pack, view.foot,
    number(suite.getSensor("voltage"), "%.2f", " V"))
  local stats = suite.getSensorStats("cell_voltage")
  pair(x + w * 3 // 4, y + h * 88 // 100, view.minimum, view.foot,
    number(stats and stats.min, "%.2f", " V"))
end

-- The X, with the margin around it: a finger is wider.
local function closeAt(x, y, w, h)
  local size = prepare(w, h).close + 12
  return x >= w - size - 12 and y < size
end

return { prepare = prepare, paint = paint, closeAt = closeAt }
