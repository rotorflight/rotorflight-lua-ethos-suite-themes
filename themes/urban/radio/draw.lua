local suite = ...
local Draw = {}
local heights = {}

function Draw.text(x, y, text, font, color, flags)
  lcd.font(font)
  lcd.color(color)
  lcd.drawText(x, y, text, flags or LEFT)
end

function Draw.height(font)
  if not heights[font] then
    lcd.font(font)
    local _, height = lcd.getTextSize("8")
    heights[font] = height
  end
  return heights[font]
end

function Draw.fit(text, width, fonts, height)
  for _, font in ipairs(fonts) do
    if not height or Draw.height(font) <= height then
      lcd.font(font)
      if lcd.getTextSize(text) <= width then return text, font end
    end
  end

  local font = fonts[#fonts]
  if height and Draw.height(font) > height then return "", font end
  lcd.font(font)
  if lcd.getTextSize("...") > width then return "", font end
  local low, high = 0, #text
  while low + 1 < high do
    local middle = (low + high) // 2
    -- Move the cut back to the start of a UTF-8 letter.
    while middle > low and text:byte(middle + 1) >= 128 and text:byte(middle + 1) < 192 do
      middle = middle - 1
    end
    if middle == low then
      middle = low + 1
      while middle < high and text:byte(middle + 1) >= 128 and text:byte(middle + 1) < 192 do
        middle = middle + 1
      end
      if middle == high then break end
    end
    if lcd.getTextSize(text:sub(1, middle) .. "...") <= width then
      low = middle
    else
      high = middle
    end
  end
  return text:sub(1, low) .. "...", font
end

function Draw.ring(cx, cy, radius, thick, share, color, track)
  suite.drawArc(cx, cy, radius, thick, 0, 360, track)
  if share > 0 then
    suite.drawArc(cx, cy, radius, thick, 0, math.min(share, 1) * 360, color)
  end
end

function Draw.bar(x, y, w, h, share, color, track)
  lcd.color(track)
  lcd.drawFilledRectangle(x, y, w, h)
  local length = math.floor(w * math.min(share, 1) + 0.5)
  if length > 0 then
    lcd.color(color)
    lcd.drawFilledRectangle(x, y, length, h)
  end
end

function Draw.steps(x, y, w, h, count, lit, color, track, rising)
  local gap = math.min(2, w // (2 * count))
  for i = 1, count do
    local left = (i - 1) * w // count
    local high = rising and h * i // count or h
    lcd.color(i <= lit and color or track)
    lcd.drawFilledRectangle(x + left, y + h - high, i * w // count - left - gap, high)
  end
end

function Draw.panel(x, y, w, h, corner, fill, frame)
  local c = math.min(corner, (w - 1) // 2, (h - 1) // 2)
  local r, b = x + w - 1, y + h - 1
  lcd.color(fill)
  lcd.drawFilledRectangle(x + c, y, w - 2 * c, h)
  if c > 0 then
    lcd.drawFilledRectangle(x, y + c, c, h - 2 * c)
    lcd.drawFilledRectangle(r - c + 1, y + c, c, h - 2 * c)
    lcd.drawFilledTriangle(x, y + c, x + c, y, x + c, y + c)
    lcd.drawFilledTriangle(r, y + c, r - c, y, r - c, y + c)
    lcd.drawFilledTriangle(x, b - c, x + c, b, x + c, b - c)
    lcd.drawFilledTriangle(r, b - c, r - c, b, r - c, b - c)
  end
  lcd.color(frame)
  lcd.drawLine(x + c, y, r - c, y)
  lcd.drawLine(r - c, y, r, y + c)
  lcd.drawLine(r, y + c, r, b - c)
  lcd.drawLine(r, b - c, r - c, b)
  lcd.drawLine(r - c, b, x + c, b)
  lcd.drawLine(x + c, b, x, b - c)
  lcd.drawLine(x, b - c, x, y + c)
  lcd.drawLine(x, y + c, x + c, y)
end

return Draw
