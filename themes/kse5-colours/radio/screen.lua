local suite = ...
local Draw = suite.load("draw.lua")
local Shape = suite.load("shape.lua")
local read = suite.load("values.lua")
local options = suite.load("options.lua").read()
local look = suite.load("looks.lua")(options.look)

local min, max = math.min, math.max
local small = {FONT_S, FONT_XS, FONT_XXS}
local medium = {FONT_L, FONT_STD, FONT_S, FONT_XS, FONT_XXS}
local large = {FONT_XXL, FONT_XL, FONT_L, FONT_STD, FONT_S, FONT_XS, FONT_XXS}
local digits = {FONT_XL, FONT_L, FONT_STD, FONT_S, FONT_XS, FONT_XXS}
local colors = {look.ok, look.accent, look.current, look.heat}
local line = Draw.height(FONT_XXS)
local function width(text, font)
  lcd.font(font)
  return lcd.getTextSize(text)
end

local function rect(x, y, w, h)
  return {x = x, y = y, w = w, h = h, cx = x + w // 2, cy = y + h // 2}
end

local function fill(x, y, w, h, color)
  lcd.color(color)
  lcd.drawFilledRectangle(x, y, w, h)
end

--- `bold` sets the text twice, one pixel apart: Ethos has no bold letters.
local function label(labels, x, y, w, h, text, fonts, color, flags, bold)
  if not text or text == "" or w <= 0 or h < line then return end
  local fitted, font = Draw.fit(text, w, fonts, h)
  labels[#labels + 1] = {
    x = x, y = y + (h - Draw.height(font)) // 2, text = fitted,
    font = font, color = color, flags = flags, bold = bold,
  }
end

local function transmitter(boxes, x, w, h)
  for _, box in ipairs(suite.standardHeaderBoxes()) do
    if box.source == "txbatt" then
      box.x, box.y, box.w, box.h = x, h // 8, w, h - 2 * (h // 8)
      box.bgcolor, box.textcolor, box.titlecolor = look.head, look.text, look.title
      box.fillbgcolor, box.accentcolor, box.fillcolor = look.track, look.title, look.ok
      for i, threshold in ipairs(box.thresholds or {}) do
        threshold.fillcolor = i == 1 and look.warning or look.ok
      end
      boxes[#boxes + 1] = box
      return
    end
  end
end

local function header(g, boxes)
  local w, h, gap = g.w, g.head, g.gap
  local time = min(w // 4, width("00:00", FONT_XL) + gap * 2)
  local left = (w - time) // 2
  local tx = min(w // 7, 2 * h)
  local bars = min(w // 16, h * 3 // 4)
  local right = w - tx - bars - 2 * gap
  g.name = rect(g.margin, 0, left - gap - g.margin, h)
  g.time = rect(left, 0, time, h)
  g.status = rect(left + time, 0, right - left - time, h)
  g.link = rect(right + gap, h // 4, bars, h // 2)
  g.badge = width("@i18n(widgets.governor.ARMED)@", FONT_S) + 12 + gap
  transmitter(boxes, w - tx, tx, h)
end

local function modelBox(g, boxes, x, y, w, h)
  local pad = g.corner + 2
  local foot = Draw.height(FONT_STD) + pad
  g.model = rect(x, y, w, h)
  g.picture = rect(x + pad, y + pad, w - 2 * pad, h - foot - pad)
  local p = g.picture
  boxes[#boxes + 1] = {
    type = "image", subtype = "model", bgcolor = "transparent",
    x = p.x + pad, y = p.y + pad, w = p.w - 2 * pad, h = p.h - 2 * pad,
    image = look.whiteLogo and suite.dir .. "logo-white.png" or suite.logo(look.scheme),
  }
end

local function layout(w, h, boxes, notice)
  local gap = max(3, min(w // 80, h // 36))
  local margin = gap + gap // 3
  local g = {w = w, h = h, gap = gap, margin = margin, corner = max(3, gap // 2),
    rings = {}, tiles = {}, head = 0}
  local inner = w - 2 * margin
  local tw = (inner - 3 * gap) // 4
  local minW = width("9999", FONT_XXS) + 2 * line + 2 * gap
  local minH = 5 * line + 2 * max(gap, 5)
  local tileH = 2 * line + gap
  local top, bottom = gap, h - gap
  if w >= 400 then
    local headerH = min(w // 15, Draw.height(FONT_L) + 2 * gap)
    g.head = min(h, max(line + gap, headerH, Draw.height(FONT_S) + line + 10))
    header(g, boxes)
    top = g.head + gap
  elseif notice and h >= 2 * line + 3 * gap then
    g.notice = rect(0, 0, w, line + gap)
    top = g.notice.h + gap
  end

  local available = bottom - top
  local cols, count, upper = 4, 4, available
  if g.head > 0 and tw >= minW and available >= minH then
    -- A full screen also needs room for two rows and the picture.
    -- Some title bars leave the full width but take a strip off the height.
    local full = suite.isFullScreen(w, h) and h >= w // 4 + 190
    local rows = full and 2 or 1
    local lower = rows * tileH + (rows - 1) * gap
    if available >= minH + gap + lower then
      upper = max(minH, min(available - lower - gap, (available - gap) * (full and 56 or 72) // 100))
      local y = top + upper + gap
      local th = (bottom - y - (rows - 1) * gap) // rows
      if full then modelBox(g, boxes, margin, y, 2 * tw + gap, bottom - y) end
      for i = 1, 4 do
        local col = full and 2 + (i - 1) % 2 or i - 1
        local row = full and (i - 1) // 2 or 0
        g.tiles[i] = rect(margin + col * (tw + gap), y + row * (th + gap), tw, th)
      end
    end
  else
    cols = min(4, (inner + gap) // (minW + gap))
    local rows = (available + gap) // (minH + gap)
    if cols < 1 or rows < 1 then
      g.bar = rect(margin, top, max(0, inner), max(0, available))
      return g
    end
    -- Two by two where that gives larger rings, and never three beside each other with one below.
    if cols >= 2 and rows > 1 then
      local band = Draw.height(FONT_S) + gap
      local half = (available - gap) // 2
      local one = min((inner - 3 * gap) // 8 - gap, available // 2 - min(available // 5, band))
      local two = min((inner - gap) // 4 - gap, half // 2 - min(half // 5, band))
      if cols == 3 or two > one then cols = 2 end
    end
    count = min(4, cols * rows)
    tw = (inner - (cols - 1) * gap) // cols
  end

  local rows = (count + cols - 1) // cols
  local rh = (upper - (rows - 1) * gap) // rows
  for i = 1, count do
    local x = margin + (i - 1) % cols * (tw + gap)
    local y = top + (i - 1) // cols * (rh + gap)
    local r = rect(x, y, tw, rh)
    r.band = min(rh // 5, Draw.height(FONT_S) + gap)
    r.radius = min(tw // 2 - gap, rh // 2 - r.band)
    r.thick = max(3, r.radius // 6)
    g.rings[i] = r
  end
  return g
end

local function prepareHeader(g, v, view)
  local labels = view.labels
  local name, time, status = g.name, g.time, g.status
  local left, top, height = name.x, 0, g.head
  local text = v.status
  if text and width(text, FONT_XXS) > status.w - 4 then
    if v.disconnected then
      height = g.head // 2
      status = rect(0, height, time.x, g.head - height)
    else
      text = v.short
    end
  end
  if suite.state.armed and not v.disconnected then
    if g.badge + width(v.name, FONT_XXS) <= name.x + name.w then
      left = g.badge
    else
      top = Draw.height(FONT_S) + 9
    end
  end
  label(labels, left, top, name.x + name.w - left, height - top, v.name, medium, look.text, LEFT, true)
  label(labels, time.cx, 0, time.w, g.head, v.time, large, look.text, CENTERED)
  local color = v.warning and look.onError or look.title
  label(labels, status.cx, status.y, status.w - 4, status.h, text, small, color, CENTERED)
  if v.warning then view.warning = status end
end

--- The first of `fonts` in which every one of `texts` fits, so that what stands side by side has letters of one size.
local function common(texts, width, fonts, height)
  local rest = {}
  for i, font in ipairs(fonts) do rest[i] = font end
  for _, text in ipairs(texts) do
    local _, font = Draw.fit(text, width, rest, height)
    while #rest > 1 and rest[1] ~= font do table.remove(rest, 1) end
  end
  return rest
end

local function prepareRing(r, value, labels, color, titles, feet)
  local title = look.title
  if value.level == 2 then
    color, title = look.error, look.onError
  elseif value.level == 1 then
    color, title = look.warning, look.onWarning
  end
  label(labels, r.cx, r.y + 2, r.w - 8, r.band - 2, value.title, titles, title, CENTERED)
  label(labels, r.cx, r.y + r.h - r.band, r.w - 6, r.band - 1, value.foot, feet, look.title, CENTERED)

  local inner = r.radius - r.thick
  local unitH = max(line, min(Draw.height(FONT_S), inner // 2))
  local digitH = max(line, inner * 2 - unitH - 4)
  -- Letters in which four digits fit, for every ring alike.
  local text, font = Draw.fit(value.text, inner * 2 - 4, common({"0000"}, inner * 2 - 4, large, digitH), digitH)
  local height = Draw.height(font)
  local top = r.cy - (height + unitH) // 2
  labels[#labels + 1] = {x = r.cx, y = top, text = text, font = font, color = look.text, flags = CENTERED, bold = true}
  label(labels, r.cx, top + height, inner * 3 // 2, unitH, value.unit, small, look.title, CENTERED)
  return {share = value.share, color = color, warning = value.level}
end

local function prepare(normal, offline, phase)
  local v = read(phase, options)
  local g = v.disconnected and offline or normal
  local labels = {}
  local view = {geometry = g, labels = labels, rings = {}, link = v.link}
  if g.time then
    prepareHeader(g, v, view)
  elseif g.notice then
    local status = g.notice
    if v.warning then view.warning = status end
    label(labels, status.cx, 0, status.w - 4, status.h, v.status, small,
      v.warning and look.onError or look.title, CENTERED)
  end
  local titles, feet = {}, {}
  for i = 1, #g.rings do titles[i], feet[i] = v.rings[i].title, v.rings[i].foot end
  local first = g.rings[1]
  titles = first and common(titles, first.w - 8, small, first.band - 2)
  feet = first and common(feet, first.w - 6, small, first.band - 1)
  for i, r in ipairs(g.rings) do
    view.rings[i] = prepareRing(r, v.rings[i], labels, colors[i], titles, feet)
  end
  for i, t in ipairs(g.tiles) do
    local tile = v.tiles[i]
    local bar = min(4, g.corner)
    local pad = g.corner + 2 * bar
    local titleH = min(t.h // 2, Draw.height(FONT_S) + 2)
    label(labels, t.x + pad, t.y + 1, t.w - pad - 3, titleH, tile.title, small, look.title, LEFT)
    local right, room = t.x + t.w - pad, t.w - 2 * pad
    local shift = g.model and g.corner or 1
    local top, height = t.y + titleH + shift, t.h - titleH - shift - 1
    -- One size for the figures of all tiles. A word keeps clear of the bar, and a long one takes the whole tile.
    local fonts
    if tile.text:find("^%-?%d") then
      fonts = common({"9.99 V", "99999"}, room, digits, height)
    else
      fonts = common({tile.text}, room - pad, digits, height)
      if width(tile.text, FONT_XXS) > room then right, room = t.x + t.w - 4, t.w - 5 - 2 * bar end
    end
    label(labels, right, top, room, height, tile.text, fonts, tile.active and look.okText or look.text, RIGHT)
  end
  if g.model then
    local m, p = g.model, g.picture
    label(labels, m.cx, p.y + p.h, m.w - 2 * g.corner, m.y + m.h - p.y - p.h,
      v.flights, medium, look.text, CENTERED, true)
  end
  if g.bar then
    local b, battery = g.bar, v.rings[1]
    local color = battery.level == 2 and look.error or battery.level == 1 and look.warning or look.ok
    local text = battery.text == "--" and "--" or battery.text .. " " .. battery.unit
    view.bar = {share = battery.share, color = color, height = min(g.gap, b.h // 4)}
    local ink = battery.level == 2 and look.onError or battery.level == 1 and look.onWarning or look.text
    if battery.level then view.bar.warning = true end
    label(labels, b.cx, b.y, b.w, b.h - view.bar.height, text, large, ink, CENTERED, true)
  end
  return view
end

local function paint(g, view)
  fill(0, 0, g.w, g.h, look.page)
  if g.time then
    fill(0, 0, g.w, g.head, look.head)
    fill(0, g.head - 1, g.w, 1, look.rule)
    local l = g.link
    Draw.steps(l.x, l.y, l.w, l.h, 4, view.link, look.ok, look.track, true)
  end
  local s = view.warning
  if s then fill(s.x, s.y, s.w, s.h - 1, look.error) end
  for i, r in ipairs(g.rings) do
    local gauge, c = view.rings[i], g.corner
    Shape.frame(r.x, r.y, r.w, r.h, 2 * c, 1, look.line, look.panel)
    if gauge.warning then Shape.round(r.x + c, r.y + 3, r.w - 2 * c, r.band - 3, c, gauge.color) end
    fill(r.x + 2 * c, r.y, r.w - 4 * c, 2, i == 2 and look.accent or look.title)
    Draw.ring(r.cx, r.cy, r.radius, r.thick, gauge.share, gauge.color, look.track)
  end
  for _, t in ipairs(g.tiles) do
    Shape.frame(t.x, t.y, t.w, t.h, 2 * g.corner, 1, look.line, look.low)
    local bar = min(4, g.corner)
    fill(t.x + bar, t.y + 2 * g.corner, bar, t.h - 4 * g.corner, look.accent)
  end
  if g.model then
    local m, p = g.model, g.picture
    Shape.frame(m.x, m.y, m.w, m.h, 2 * g.corner, 1, look.line, look.panel)
    fill(p.x, p.y, p.w, p.h, look.low)
    fill(p.x, p.y + p.h, p.w, 1, look.line)
  end
  if g.bar then
    local b, bar = g.bar, view.bar
    if bar.warning then fill(b.x, b.y, b.w, b.h - bar.height, bar.color) end
    if bar.height > 0 then
      Draw.bar(b.x, b.y + b.h - bar.height, b.w, bar.height, bar.share, bar.color, look.track)
    end
  end
  for _, t in ipairs(view.labels) do
    Draw.text(t.x, t.y, t.text, t.font, t.color, t.flags)
    if t.bold then lcd.drawText(t.x + 1, t.y, t.text, t.flags) end
  end
end

return function(phase)
  local windows = {}
  local function boxes()
    local w, h = lcd.getWindowSize()
    local key = w .. "x" .. h
    if not windows[key] then
      local list = {}
      local g = layout(w, h, list)
      local offline = w < 400 and layout(w, h, list, true) or g
      table.insert(list, 1, {
        type = "func", col = 1, row = 1,
        -- The values are read here: a wakeup does not come behind every change.
        paint = function()
          local view = prepare(g, offline, phase)
          paint(view.geometry, view)
        end,
      })
      windows[key] = list
    end
    return windows[key]
  end
  return {layout = {cols = 1, rows = 1}, boxes = boxes}
end
