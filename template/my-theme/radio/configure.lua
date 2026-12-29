-- The theme's page under Settings > Dashboard > Settings. The suite saves what write() leaves.
local suite = ...
local options = suite.load("options.lua")
local headspeed

return {
  configure = function()
    headspeed = options.headspeed()
    local field = form.addNumberField(form.addLine("@i18n(widgets.dashboard.headspeed)@"), nil, 500, 4000,
      function() return headspeed end, function(value) headspeed = value end)
    field:suffix(" rpm")
    field:step(50)
  end,
  write = function() suite.savePreference("headspeed", headspeed) end,
}
