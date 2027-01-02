local suite = ...
local shape = suite.load("shape.lua")
local parts = suite.load("parts.lua")
local C = parts.colors
local text, strong, number = parts.text, parts.strong, parts.number
local M = {}

function M.prepare(w, h)
  local inset = math.max(3, w // 12)
  local cap = math.max(5, h * 6 // 100)
  local width, height = w - 2 * inset, h - cap - 6
  local pad = math.max(3, width // 10)
  local inner = height - 2 * pad
  local count = math.max(6, math.min(10, inner // 16))
  local gap = math.max(1, height // 100)
  local gauge = {
    inset = inset, cap = cap, width = width, height = height, pad = pad,
    count = count, segments = {},
    percent = parts.face("88%", width - 2 * pad, height * 26 // 100),
    hundred = parts.face("100%", width - 2 * pad, height * 26 // 100),
    cells = parts.face("12S", width - 2 * pad, height * 11 // 100),
    used = parts.face("8888", width - 2 * pad, height * 20 // 100),
    long = parts.face("88888", width - 2 * pad - 2, height * 20 // 100),
    unit = parts.face("mAh", width - 2 * pad, height * 10 // 100),
  }
  for i = 1, count do
    local bottom = inner - (i - 1) * inner // count
    local top = inner - i * inner // count
    gauge.segments[i] = { top, bottom - top - gap }
  end
  return gauge
end

-- The outer segments are round on the side of the outline.
local function block(x, y, w, h, radius, color, first, last)
  if not first and not last then
    lcd.color(color)
    return lcd.drawFilledRectangle(x, y, w, h)
  end
  shape.round(x, y, w, h, radius, color)
  lcd.drawFilledRectangle(x, first and y or y + h // 2, w, h - h // 2)
end

function M.paint(g, x, y, w)
  local middle = x + w // 2
  local capWidth, radius = g.width * 36 // 100, g.width // 10
  shape.round(middle - capWidth // 2, y + 3, capWidth, g.cap + 6, 5, C.label)
  x, y = x + g.inset, y + 3 + g.cap
  shape.frame(x, y, g.width, g.height, radius, 1, C.label, C.ground)
  local level, fill, percent = parts.fuel()
  -- One always stands, so that the red one does when next to nothing is left.
  local lit = math.max(1, level * g.count // 100)
  for i = 1, g.count do
    local segment = g.segments[i]
    block(x + g.pad, y + g.pad + segment[1], g.width - 2 * g.pad, segment[2], radius // 2, i <= lit and fill or C.empty, i == 1, i == g.count)
  end
  local bottom = y + g.height - g.pad - 3
  text(g.cells, middle, y + g.pad + 3 + g.cells.height // 2, parts.cells(), C.ink, CENTERED)
  strong(level < 100 and g.percent or g.hundred, middle, y + g.height // 2, percent, C.ink, CENTERED)
  local used = suite.getSensor("consumption")
  local face = used and used >= 9999.5 and g.long or g.used
  strong(face, middle, bottom - g.unit.height - g.used.height // 2, number(used, "%.0f"), C.ink, CENTERED)
  text(g.unit, middle, bottom - g.unit.height // 2, "mAh", C.ink, CENTERED)
end

return M
