local file = assert(io.open("nomo_pet_counter.lua"))
local source = file:read("*a")
file:close()
local chunk = assert(source:match("(local resetSeconds, resetLookupAt.-)local function ascensionCount"))
local calls = 0
local env = setmetatable({
    workspace = {GetServerTimeNow = function() return 20000.5 end},
    task = {spawn = function(fn) fn() end},
    ReplicatedStorage = {FindFirstChild = function(self) return self end},
    require = function() calls = calls + 1; return {RESET_TIME = 7200} end
}, {__index = _G})
local timer = assert(load(chunk .. " return cooldownSeconds", "timer", "t", env))()
local function check(last, expected)
    assert(timer({RebirthData = {LastRebirthTime = last}}) == expected)
end
check(nil, nil)
check(19990, 7190)
check(12800, 0)
check(0, 0)
check(20001, nil)
assert(calls == 1)
env.workspace = {}
check(19990, nil)
print("Cooldown checks passed")
