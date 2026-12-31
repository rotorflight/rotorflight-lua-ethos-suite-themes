local suite = ...

local looks = {
  dark = function() return suite.load("look_dark.lua") end,
  light = function() return suite.load("look_light.lua") end,
  arctic_blue = function() return suite.load("look_arctic_blue.lua") end,
  midnight_violet = function() return suite.load("look_midnight_violet.lua") end,
  orange = function() return suite.load("look_orange.lua") end,
  red = function() return suite.load("look_red.lua") end,
  blue = function() return suite.load("look_blue.lua") end,
  pink = function() return suite.load("look_pink.lua") end,
  green = function() return suite.load("look_green.lua") end,
  purple = function() return suite.load("look_purple.lua") end,
  reef = function() return suite.load("look_reef.lua") end,
  royal = function() return suite.load("look_royal.lua") end,
  ember = function() return suite.load("look_ember.lua") end,
  graphite = function() return suite.load("look_graphite.lua") end,
  glacier = function() return suite.load("look_glacier.lua") end,
  sunset = function() return suite.load("look_sunset.lua") end,
  synthwave = function() return suite.load("look_synthwave.lua") end,
  gulf = function() return suite.load("look_gulf.lua") end,
  voltage = function() return suite.load("look_voltage.lua") end,
  titanium_ember = function() return suite.load("look_titanium_ember.lua") end,
  aurora = function() return suite.load("look_aurora.lua") end,
  desert_night = function() return suite.load("look_desert_night.lua") end,
}

function looks.radio()
  local c = suite.themeColors()
  return {
    scheme = suite.state.scheme,
    page = c.bgcolor, head = c.bgcolor, rule = c.fillbgcolor,
    panel = c.panelbg, low = c.panelbg, line = c.fillbgcolor, track = c.fillbgcolor,
    text = c.textcolor, title = c.titlecolor, accent = c.textcolor,
    ok = c.fillcolor, okText = c.fillcolor, current = c.fillcolor, heat = c.fillcolor,
    warning = c.fillwarncolor, onWarning = lcd.getContrastingColor(c.fillwarncolor),
    error = c.fillcritcolor, onError = lcd.getContrastingColor(c.fillcritcolor),
  }
end

return function(name)
  return looks[name]()
end
