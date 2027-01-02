local suite = ...
local options = suite.load("options.lua")
local values

local function choice(panel, key, title, list)
  local items, selected = {}, 1
  for i, entry in ipairs(list) do
    items[i] = { entry[2], i }
    if entry[1] == values[key] then selected = i end
  end
  form.addChoiceField(panel:addLine(title), nil, items,
    function() return selected end,
    function(index)
      selected = index
      values[key] = list[index][1]
    end)
end

local function level(panel, key, title, fallback)
  local list = { { "suite", "@i18n(theme.as_in_suite)@ (" .. fallback .. "%)" } }
  for i = 0, 100 do list[i + 2] = { i, i .. "%" } end
  choice(panel, key, title, list)
end

local function configure()
  values = options.read()
  local look = form.addExpansionPanel("@i18n(theme.page_look)@")
  choice(look, "scheme", "@i18n(theme.scheme)@", options.choices.scheme)
  choice(look, "arm_colors", "@i18n(theme.arm_colors)@", options.choices.arm_colors)
  choice(look, "temp_colors", "@i18n(theme.temp_colors)@", options.choices.temp_colors)
  local levels = suite.state.fuelLevels
  level(look, "fuel_low", "@i18n(theme.fuel_low)@", levels.low)
  level(look, "fuel_crit", "@i18n(theme.fuel_crit)@", levels.critical)

  local rows = form.addExpansionPanel("@i18n(theme.page_rows)@")
  rows:open(false)
  for i = 1, 5 do
    choice(rows, "row" .. i, "@i18n(theme.row)@ " .. i, options.rows)
  end
  choice(rows, "units", "@i18n(theme.units)@", options.choices.units)

  local top = form.addExpansionPanel("@i18n(theme.page_topbar)@")
  top:open(false)
  choice(top, "clock", "@i18n(theme.clock)@", options.choices.clock)
end

local function write()
  -- Red never stands above yellow.
  if values.fuel_low ~= "suite" and values.fuel_crit ~= "suite" then
    values.fuel_crit = math.min(values.fuel_crit, values.fuel_low)
  end
  for key, value in pairs(values) do suite.savePreference(key, value) end
end

return { configure = configure, write = write }
