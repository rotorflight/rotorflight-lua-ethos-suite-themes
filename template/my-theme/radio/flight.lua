-- In flight: headspeed, battery and time. While the link is lost the suite draws ground.lua instead.
local suite = ...
local parts = suite.load("parts.lua")
local options = suite.load("options.lua")
local state = suite.state

local function paint(x, y, w, h)
  local colors = parts.colors()
  lcd.color(colors.ground)
  lcd.drawFilledRectangle(x, y, w, h)
  local rpm, target = tonumber((suite.getSensor("rpm"))), options.headspeed()
  local cx, cy, radius = x + w // 2, y + h // 2 - 24, h // 3
  suite.drawArc(cx, cy, radius, 14, 225, 495, colors.card)
  if rpm then suite.drawArc(cx, cy, radius, 14, 225, 225 + 270 * math.min(rpm / (target * 1.25), 1), parts.fuelColor(100)) end
  parts.text(cx, cy - 34, FONT_XXL, colors.text, rpm and string.format("%.0f", rpm) or "--", CENTERED)
  parts.text(cx, cy + 30, FONT_S, colors.quiet, "rpm", CENTERED)
  local seconds = math.floor(state.flightSeconds)
  parts.text(x + 12, y + 12, FONT_XL, colors.text, string.format("%d:%02d", seconds // 60, seconds % 60))
  parts.text(x + w - 12, y + 12, FONT_XL, colors.text, parts.reading("current", "%.0f"), RIGHT)
  parts.fuelBar(x + 12, y + h - 52, w - 24, 40, colors)
end

return {layout = {cols = 1, rows = 1}, boxes = {{type = "func", col = 1, row = 1, paint = paint}}}
