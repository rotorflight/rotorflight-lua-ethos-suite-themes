-- Drawing shared by both screens.
local suite = ...
local floor = math.floor
local M = {}

-- Follows the pilot's light or dark radio.
function M.colors()
  if suite.state.scheme == "dark" then
    return {ground = lcd.RGB(16, 18, 22), text = lcd.RGB(240, 244, 248), quiet = lcd.RGB(120, 130, 140), card = lcd.RGB(34, 38, 46)}
  end
  return {ground = lcd.RGB(240, 243, 246), text = lcd.RGB(20, 22, 26), quiet = lcd.RGB(100, 110, 120), card = lcd.RGB(255, 255, 255)}
end

-- Yellow and red where the suite draws them.
function M.fuelColor(fuel)
  local levels = suite.state.fuelLevels
  if not fuel then return lcd.RGB(120, 130, 140) end
  if fuel <= levels.critical then return lcd.RGB(220, 40, 40) end
  if fuel <= levels.low then return lcd.RGB(230, 160, 0) end
  return lcd.RGB(40, 170, 70)
end

function M.text(x, y, font, color, text, flags)
  lcd.font(font)
  lcd.color(color)
  lcd.drawText(x, y, text, flags or LEFT)
end

-- A reading with its unit, or dashes: nil means that nothing was read.
function M.reading(name, pattern)
  local value, unit = suite.getSensor(name)
  value = tonumber(value)
  if not value then return "--" end
  return string.format(pattern, value) .. (unit and (" " .. unit) or "")
end

function M.fuelBar(x, y, w, h, colors)
  local fuel = tonumber((suite.getSensor("fuel")))
  lcd.color(colors.card)
  lcd.drawFilledRectangle(x, y, w, h)
  if fuel then
    lcd.color(M.fuelColor(fuel))
    lcd.drawFilledRectangle(x, y, floor(w * math.min(math.max(fuel, 0), 100) / 100), h)
  end
  M.text(x + w // 2, y + h // 2 - 14, FONT_L, colors.text, fuel and string.format("%.0f %%", fuel) or "--", CENTERED)
end

return M
