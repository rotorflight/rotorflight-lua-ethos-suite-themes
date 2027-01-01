local suite = ...
local Draw = suite.load("draw.lua")
local options = suite.load("options.lua")
local state = suite.state
local settings = options.read()
local M = { settings = settings }

local function rgb(hex)
  return lcd.RGB(hex >> 16, (hex >> 8) & 255, hex & 255)
end

local dark = settings.scheme == "dark"
local colors = {
  ground = rgb(dark and 0x000000 or 0xFFFFFF),
  text = rgb(dark and 0xFFFFFF or 0x000000),
  label = rgb(dark and 0xF0F4F8 or 0x000000),
  pill = rgb(0x20262C),
  empty = rgb(dark and 0x6A6E72 or 0xC8C8C8),
  track = rgb(dark and 0x283038 or 0xC8C8C8),
  tick = rgb(dark and 0xC0C8D0 or 0x909090),
  disabled = rgb(dark and 0xFFC400 or 0xF83C00),
  warning = rgb(dark and 0xFF1A40 or 0xE83030),
  ok = rgb(dark and 0x39FF14 or 0x20B020),
  warn = rgb(dark and 0xFFE000 or 0xA06800),
  critical = rgb(dark and 0xFF1A40 or 0xE03030),
  neutral = rgb(dark and 0xA8B0B8 or 0x4A4A4A),
  green = rgb(0x00FF00), yellow = rgb(0xFFFF00), red = rgb(0xFF0000),
  ink = rgb(0x000000), white = rgb(0xFFFFFF),
}
M.colors = colors

local fonts = { FONT_XXL, FONT_XL, FONT_L, FONT_STD, FONT_S, FONT_XS, FONT_XXS }
local small = { FONT_STD, FONT_S, FONT_XS, FONT_XXS }

-- A label is never dropped for its height: in the smallest windows the smallest face stands a little over its line.
local function least(height, list)
  return math.max(height, Draw.height(list[#list]))
end

-- `size`: true for the small faces, a number for how many of the largest are left out.
function M.face(sample, width, height, size)
  local list = size == true and small or fonts
  if type(size) == "number" then list = table.move(fonts, 1 + size, #fonts, 1, {}) end
  for _, font in ipairs(list) do
    local size = Draw.height(font)
    if size <= height or font == list[#list] then
      lcd.font(font)
      local length = lcd.getTextSize(sample)
      if length <= width or font == list[#list] then
        return { font = font, height = size, width = length }
      end
    end
  end
end

function M.label(text, width, height, compact)
  local list = compact and small or fonts
  local fitted, font = Draw.fit(text, width, list, least(height, list))
  return { text = fitted, font = font, height = Draw.height(font) }
end

-- Labels that stand together share the largest font all of them fit in; else each is cut in the smallest.
function M.labels(texts, width, height, compact)
  local list = compact and small or fonts
  height = least(height, list)
  local labels
  for _, font in ipairs(list) do
    labels = {}
    local whole = true
    for i, text in ipairs(texts) do
      local fitted = Draw.fit(text, width, { font }, height)
      labels[i] = { text = fitted, font = font, height = Draw.height(font) }
      whole = whole and fitted == text
    end
    if whole then break end
  end
  return labels
end

function M.text(face, x, middle, value, color, flags)
  Draw.text(x, middle - face.height // 2, value or face.text, face.font, color or colors.text, flags)
end

-- A figure that counts, in bold: Ethos has no bold face in the large sizes, so it is set twice.
function M.strong(face, x, middle, value, color, flags)
  M.text(face, x, middle, value, color, flags)
  M.text(face, flags == RIGHT and x - 1 or x + 1, middle, value, color, flags)
end

-- A label over a figure, both centred.
function M.pair(x, y, label, face, value)
  M.text(label, x, y - face.height // 2, nil, colors.label, CENTERED)
  M.text(face, x, y + label.height // 2, value, colors.text, CENTERED)
end

function M.line(x, y, width)
  lcd.color(colors.label)
  lcd.drawLine(x, y, x + width - 1, y)
end

function M.number(value, pattern, unit)
  if value == nil then return "-" end
  return string.format(pattern, value) .. (unit or "")
end

-- A receiver firmware too old for the link quality sends the signal strength there, which is below zero.
function M.reading(name)
  local value, unit = suite.getSensor(name)
  if name == "rssi" and value and value < 0 then unit = "dB" end
  return value, unit
end

function M.total()
  local seconds = state.totalFlightSeconds
  if not state.mcuId or not seconds then return "-" end
  seconds = math.floor(seconds)
  return string.format("%d:%02d h", seconds // 3600, seconds // 60 % 60)
end

function M.flights()
  return M.number(state.mcuId and state.flights, "%.0f")
end

function M.name()
  return state.craftName or model.name() or "-"
end

function M.connection()
  if state.rfConnected then return "@i18n(theme.connected)@", colors.ok end
  if state.flightMode == "inflight" then return "@i18n(theme.link_lost)@", colors.warning end
  return "@i18n(theme.no_fc)@", colors.disabled
end

function M.arm()
  if not state.rfConnected then return M.connection() end
  if not state.armedSeen then return "-", colors.disabled end
  local signal = settings.arm_colors == "signal"
  if state.armed then return "@i18n(theme.armed)@", signal and colors.ok or colors.warn end
  return "@i18n(theme.disarmed)@", signal and colors.warning or colors.neutral
end

local ladders = {
  standard = { temp_esc = { 90, 110 }, temp_mcu = { 75, 90 } },
  early = { temp_esc = { 80, 100 }, temp_mcu = { 65, 80 } },
}

function M.temperature(id, value)
  local ladder = ladders[settings.temp_colors]
  local steps = ladder and ladder[id]
  if not steps or not value then return colors.text end
  local warn, critical = steps[1], steps[2]
  if state.units.temperature == "F" then
    warn, critical = warn * 9 / 5 + 32, critical * 9 / 5 + 32
  end
  if value >= critical then return colors.critical end
  if value >= warn then return colors.warn end
  return colors.text
end

function M.fuel()
  local value = suite.getSensor("fuel")
  if not value then return 0, colors.empty, "--%" end
  value = math.floor(value + 0.5)
  local low, critical = options.levels(settings)
  local fill = colors.green
  if value <= critical then fill = colors.red
  elseif value <= low then fill = colors.yellow end
  return value, fill, string.format("%d%%", value)
end

-- The suite hangs its "Armed" label from the top left corner, over what stands there.
function M.badge(w)
  return w * 18 // 100
end

function M.cells()
  return M.number(state.batteryCellCount, "%.0f", "S")
end

-- Transparent: until a box has been woken once the suite lays its ground there, and the last box covers the whole window.
function M.box(x, y, w, h, paint)
  return { type = "func", x_pct = x, y_pct = y, w_pct = w, h_pct = h, paint = paint, bgcolor = "transparent" }
end

-- The ground of a screen, and what was measured for it. Two dashboards of different size share it, and their paints can
-- alternate. Measuring belongs in the wakeup. The readings do not: behind the last change, a lost link for example, the
-- suite paints and need not wake every box again.
function M.screen(prepare, update, covered)
  local views, current = {}, nil
  local lastW, lastH
  local function ensure(w, h)
    if type(w) ~= "number" or type(h) ~= "number" or w <= 0 or h <= 0 then return end
    local key = w * 65536 + h
    if not views[key] then views[key] = prepare(w, h) end
  end
  local function wakeup()
    ensure(lcd.getWindowSize())
    ensure(lastW, lastH)
  end
  local function ground(x, y, w, h)
    lastW, lastH = w, h
    current = views[w * 65536 + h]
    lcd.color(colors.ground)
    lcd.drawFilledRectangle(x, y, w, h)
    if current and not (covered and covered(current)) then update(current) end
  end
  local box = M.box(0, 0, 1, 1, ground)
  box.wakeup, box.bgcolor = wakeup, colors.ground
  -- For a part that is measured in the wakeup of its own box, so that not all of it falls into the first paint.
  local function own(name, measure)
    return function()
      local w, h = lcd.getWindowSize()
      local view = type(w) == "number" and type(h) == "number" and views[w * 65536 + h]
      if view and not view[name] then view[name] = measure(view) end
    end
  end
  return box, function() return current end, own
end

return M
