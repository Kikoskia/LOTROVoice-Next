import "Turbine"
import "Turbine.Gameplay"

local avatar = Turbine.Gameplay.LocalPlayer.GetInstance()
local function announceSelection()
    local selected = avatar:GetTarget()
    local label = ""
    if selected then
        label = selected:GetName() or ""
    end
    Turbine.Engine.ScriptLog("[LVNext]" .. string.gsub(label, "[\r\n]", " "))
end
avatar.TargetChanged = announceSelection
announceSelection()
