local M = {}

-- A filled rectangle with round corners.
function M.round(x, y, w, h, radius, color)
  local r = math.min(radius, (w - 1) // 2, (h - 1) // 2)
  lcd.color(color)
  if r < 2 then return lcd.drawFilledRectangle(x, y, w, h) end
  lcd.drawFilledRectangle(x + r, y, w - 2 * r, h)
  lcd.drawFilledRectangle(x, y + r, w, h - 2 * r)
  local right, bottom = x + w - r - 1, y + h - r - 1
  lcd.drawFilledCircle(x + r, y + r, r)
  lcd.drawFilledCircle(right, y + r, r)
  lcd.drawFilledCircle(x + r, bottom, r)
  lcd.drawFilledCircle(right, bottom, r)
end

-- A frame with round corners, filled with the ground.
function M.frame(x, y, w, h, radius, thick, color, ground)
  M.round(x, y, w, h, radius, color)
  M.round(x + thick, y + thick, w - 2 * thick, h - 2 * thick, radius - thick, ground)
end

function M.bar(x, y, w, h, share, color, track)
  M.round(x, y, w, h, h // 2, track)
  local length = math.floor(w * math.max(0, math.min(share, 1)) + 0.5)
  if length > 0 then M.round(x, y, math.max(length, h), h, h // 2, color) end
end

return M
