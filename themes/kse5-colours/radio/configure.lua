local suite = ...
local Options = suite.load("options.lua")
local settings

local names = {
  radio = "@i18n(theme.look_radio)@",
  dark = "@i18n(theme.look_dark)@",
  light = "@i18n(theme.look_light)@",
  arctic_blue = "@i18n(theme.look_arctic_blue)@",
  midnight_violet = "@i18n(theme.look_midnight_violet)@",
  orange = "@i18n(theme.look_orange)@",
  red = "@i18n(theme.look_red)@",
  blue = "@i18n(theme.look_blue)@",
  pink = "@i18n(theme.look_pink)@",
  green = "@i18n(theme.look_green)@",
  purple = "@i18n(theme.look_purple)@",
  reef = "@i18n(theme.look_reef)@",
  royal = "@i18n(theme.look_royal)@",
  ember = "@i18n(theme.look_ember)@",
  graphite = "@i18n(theme.look_graphite)@",
  glacier = "@i18n(theme.look_glacier)@",
  sunset = "@i18n(theme.look_sunset)@",
  synthwave = "@i18n(theme.look_synthwave)@",
  gulf = "@i18n(theme.look_gulf)@",
  voltage = "@i18n(theme.look_voltage)@",
  titanium_ember = "@i18n(theme.look_titanium_ember)@",
  aurora = "@i18n(theme.look_aurora)@",
  desert_night = "@i18n(theme.look_desert_night)@",
}

local function choice(label, key, values, labels)
  local choices = {}
  for i, name in ipairs(values) do
    choices[i] = {labels[name], i}
  end
  form.addChoiceField(form.addLine(label), nil, choices,
    function()
      for i, name in ipairs(values) do
        if name == settings[key] then return i end
      end
    end,
    function(index) settings[key] = values[index] end)
end

local function configure()
  settings = Options.read()
  choice("@i18n(theme.colour_theme)@", "look", Options.looks, names)
  choice("@i18n(widgets.dashboard.voltage)@", "voltage", {"cell", "pack"}, {
    cell = "@i18n(theme.voltage_cell)@", pack = "@i18n(theme.voltage_pack)@",
  })
  local labels = {
    rpm_max = "@i18n(theme.rpm_max)@",
    current_max = "@i18n(theme.current_max)@",
    temp_max = "@i18n(theme.temp_max)@",
  }
  for _, ring in ipairs(Options.rings) do
    local field = form.addNumberField(form.addLine(labels[ring.key]), nil, ring.min, ring.max,
      function() return settings[ring.key] end,
      function(value) settings[ring.key] = value end)
    field:step(ring.step)
    field:suffix(ring.suffix)
  end
end

local function write()
  for key, value in pairs(settings) do suite.savePreference(key, value) end
end

return {configure = configure, write = write}
