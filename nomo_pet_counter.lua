--========================================================--
--                    NOMO PET COUNTER
--       v3.22 SESSION + FULL PET REGISTRY
--========================================================--
-- Writes per-account state to:
--   nomo_rejoiner/<username>_state.json
--
-- v3.4:
-- - EGG CATALOG: Reads the full egg-name catalog from Grow a Garden registry
--                modules and keeps every egg key in state, including count 0.
-- - STABLE CLOUD DATA: Egg names no longer disappear from Cloudflare when an
--                      account temporarily owns zero of that egg.
-- - SAFE FALLBACK: Observed inventory egg names and Config.ExtraEggNames are
--                  merged into the catalog and never removed during runtime.
--
-- v3.3:
-- - CHANGE: Sends two edge clicks by default: the first after game.Loaded +
--           5 seconds, then one more 10 seconds later.
-- - SAFE: Alternates bottom-right and bottom-left, with no UI scan or watcher.
-- - CONFIG: LoadingClickCount can be set to 1-5; default is 2.
--
-- v3.2:
-- - PERF: Removed repeated PlayerGui/GetDescendants loading-screen scanning.
-- - CHANGE: Replaced prompt detection with a fixed delayed edge click.
--========================================================--

local Players = game:GetService("Players")
local HttpService = game:GetService("HttpService")
local ReplicatedStorage = game:GetService("ReplicatedStorage")
local TeleportService = game:GetService("TeleportService")
local GuiService = game:GetService("GuiService")
local VirtualInputManager = nil
pcall(function()
    VirtualInputManager = game:GetService("VirtualInputManager")
end)

local DataService = nil
local function getDataService()
    if DataService then
        return DataService
    end

    pcall(function()
        local modules = ReplicatedStorage:WaitForChild("Modules", 20)
        local dataServiceModule = modules and modules:WaitForChild("DataService", 10)
        if dataServiceModule then
            DataService = require(dataServiceModule)
        end
    end)

    return DataService
end

local LocalPlayer = Players.LocalPlayer or Players.PlayerAdded:Wait()

--========================================================--
-- Stop old counter loop if this is re-executed
--========================================================--

do
    local oldNew = getgenv().NOMO_PET_COUNTER
    local oldLegacy = getgenv().NOMO_GAG_COUNTER
    for _, old in ipairs({oldNew, oldLegacy}) do
        if type(old) == "table" then
            old.Enabled = false
            old.Stop = true
        end
    end
    task.wait(0.35)
end

getgenv().NOMO_PET_COUNTER = getgenv().NOMO_PET_COUNTER or {}
-- Keep the legacy name as an alias for old one-line loaders/config snippets.
getgenv().NOMO_GAG_COUNTER = getgenv().NOMO_PET_COUNTER

local Config = getgenv().NOMO_PET_COUNTER

-- ===== WEB API SETUP (same key for all of your accounts) =====
-- Paste the private key from GAG Workspace > Inventory > Web API here,
-- OR set getgenv().NOMO_WEB_API_KEY before loading this script.
-- Never publish a script containing your private key.
local NOMO_WEB_API_KEY = ""
local NOMO_WEB_API_WORKER = "https://nomo-rejoin.atmincosplay.workers.dev"
-- ===== END WEB API SETUP =====

Config.Enabled = true
Config.Stop = false
Config.Version = "v3.33-icon-catalogue"

Config.WriteFolder = Config.WriteFolder or "nomo_rejoiner"

-- Per-username state file so multiple clones can share one executor workspace
-- folder without overwriting each other's state.json.
-- Sanitize the username to a safe filename (letters/digits/_ only).
local function sanitizeName(s)
    s = tostring(s or "")
    s = string.gsub(s, "[^%w_]", "_")
    if s == "" then s = "unknown" end
    return s
end

local _safeUser = sanitizeName(LocalPlayer.Name)
Config.WriteFile = Config.WriteFile or (Config.WriteFolder .. "/" .. _safeUser .. "_state.json")

-- Scan fast, write light.
Config.ScanEvery = tonumber(Config.ScanEvery or 2) or 2
Config.WriteEvery = tonumber(Config.WriteEvery or 5) or 5

Config.Debug = Config.Debug == true
Config.Verbose = Config.Verbose == true

-- Keep false. This popup text can appear on working Roblox too.
Config.TreatGenericPopupAsDisconnect = Config.TreatGenericPopupAsDisconnect == true

-- Pet name fuzzy matching (age/kg). ON by default. Set false to count only
-- items with a real pet attribute (PetType/PET_UUID/etc) — more accurate if
-- you ever see pet over-counting from weighted fruit or similar.
if Config.FuzzyPetNameMatch == nil then
    Config.FuzzyPetNameMatch = true
end

-- Grow a Garden loading splash helper — zero-scan mode.
-- It waits for Roblox game.Loaded, sends one delayed edge click, then sends one
-- more edge click after a fixed interval. It never searches PlayerGui and never
-- watches the UI continuously.
if Config.AutoSkipLoadingScreen == nil then
    Config.AutoSkipLoadingScreen = true
end
Config.LoadingClickDelay = math.max(0, tonumber(Config.LoadingClickDelay or 5) or 5)
Config.LoadingClickInterval = math.max(1, tonumber(Config.LoadingClickInterval or 10) or 10)
Config.LoadingClickCount = math.clamp(math.floor(tonumber(Config.LoadingClickCount or 2) or 2), 1, 5)
Config.LoadingClickSide = string.lower(tostring(Config.LoadingClickSide or "right"))
if Config.LoadingClickSide ~= "left" then
    Config.LoadingClickSide = "right"
end
if Config.LoadingAlternateSides == nil then
    Config.LoadingAlternateSides = true
end

-- Edge-click ratios. Kept slightly inside the actual edge so Android gesture /
-- navigation zones do not swallow the click.
Config.LoadingRightX = tonumber(Config.LoadingRightX or 0.94) or 0.94
Config.LoadingLeftX = tonumber(Config.LoadingLeftX or 0.06) or 0.06
Config.LoadingBottomY = tonumber(Config.LoadingBottomY or 0.88) or 0.88

-- Stable egg catalog. The full registry is read occasionally, then every
-- discovered egg name is retained for the rest of the session. This means the
-- `eggs` JSON object always includes zero-count entries instead of making an
-- egg disappear when the account owns none.
if Config.IncludeZeroCountEggs == nil then
    Config.IncludeZeroCountEggs = true
end
Config.EggCatalogRefreshSeconds = math.max(60, tonumber(Config.EggCatalogRefreshSeconds or 600) or 600)
Config.EggCatalogRetrySeconds = math.max(5, tonumber(Config.EggCatalogRetrySeconds or 15) or 15)
if type(Config.ExtraEggNames) ~= "table" then
    Config.ExtraEggNames = {}
end

--========================================================--
-- File helpers
--========================================================--

local function hasFileAPI()
    return type(writefile) == "function"
end

local function safeMakeFolder(folder)
    if not hasFileAPI() then
        return false, "writefile not available"
    end

    pcall(function()
        if type(isfolder) == "function" then
            if not isfolder(folder) then
                makefolder(folder)
            end
        elseif type(makefolder) == "function" then
            makefolder(folder)
        end
    end)

    return true
end

local function safeWrite(path, text)
    if not hasFileAPI() then
        return false, "writefile not available"
    end

    -- Atomic write: write to a temp file, then rename over the target so the
    -- harness never reads a half-written (corrupt) file. This prevents the
    -- truncated state.json artifacts and false "missing state" rejoins.
    local tmp = path .. ".tmp"
    local ok, err = pcall(function()
        writefile(tmp, text)
    end)

    if not ok then
        -- Fallback to direct write if temp write failed.
        local ok2, err2 = pcall(function()
            writefile(path, text)
        end)
        if not ok2 then
            return false, tostring(err2 or err)
        end
        return true
    end

    -- Rename temp -> target. Not all executors expose a rename; fall back to
    -- read-temp + write-target + delete-temp if needed.
    local renamed = false
    if type(getgenv().nomo_renamefile) == "function" then
        renamed = pcall(function() getgenv().nomo_renamefile(tmp, path) end)
    end

    if not renamed then
        -- Manual "rename": copy temp content to target, then remove temp.
        local ok3 = pcall(function()
            local data = readfile(tmp)
            writefile(path, data)
        end)
        pcall(function()
            if type(delfile) == "function" then
                delfile(tmp)
            end
        end)
        if not ok3 then
            return false, "atomic write failed"
        end
    end

    return true
end

--========================================================--
-- Basic helpers
--========================================================--

-- Minimum plausible Unix epoch (2020-09-13). Anything below this is treated as
-- a broken/stubbed clock, NOT a real timestamp.
local MIN_VALID_EPOCH = 1600000000

-- Robust Unix-epoch clock. Some Android executors (e.g. Arceus X) stub os.time()
-- so it returns 0, which made state files carry ts=0. The harness then computed
-- age = now - 0 -> its 999999s sentinel, shown as a phantom "277h", and hard
-- kill+open looped forever. We now try several real-epoch sources and only
-- accept a value that is actually a plausible Unix timestamp.
local function unixNow()
    -- 1) os.time() — correct on most executors.
    local ok, t = pcall(os.time)
    if ok and type(t) == "number" and t >= MIN_VALID_EPOCH then
        return math.floor(t)
    end

    -- 2) DateTime.now().UnixTimestamp — real epoch, rarely stubbed.
    local ok2, t2 = pcall(function()
        return DateTime.now().UnixTimestamp
    end)
    if ok2 and type(t2) == "number" and t2 >= MIN_VALID_EPOCH then
        return math.floor(t2)
    end

    -- 3) tick() — deprecated but returns Unix epoch (float) on most executors.
    local ok3, t3 = pcall(tick)
    if ok3 and type(t3) == "number" and t3 >= MIN_VALID_EPOCH then
        return math.floor(t3)
    end

    -- 4) workspace:GetServerTimeNow() — Unix epoch from the server.
    local ok4, t4 = pcall(function()
        return workspace:GetServerTimeNow()
    end)
    if ok4 and type(t4) == "number" and t4 >= MIN_VALID_EPOCH then
        return math.floor(t4)
    end

    return nil -- no trustworthy clock available
end

-- Session anchor: captured once from the best available real clock. If every
-- epoch source is stubbed, we synthesize a moving timestamp from os.clock()
-- (monotonic seconds since start) on top of this anchor so ts still ADVANCES
-- every write. That keeps the harness's freshness/heartbeat check working even
-- on a fully broken clock, instead of freezing at a constant and looking stale.
local _epochAnchor = unixNow()
local _clockAnchor = os.clock()

local function now()
    local realNow = unixNow()
    if realNow then
        -- Keep the anchor fresh so any later fallback stays close to real time.
        _epochAnchor = realNow
        _clockAnchor = os.clock()
        return realNow
    end

    if _epochAnchor then
        -- Advance the last-known-good epoch by monotonic elapsed seconds.
        local elapsed = os.clock() - _clockAnchor
        if elapsed < 0 then elapsed = 0 end
        return math.floor(_epochAnchor + elapsed)
    end

    -- Absolute last resort: no real clock ever seen. Return a large, always
    -- ADVANCING value (still > MIN_VALID_EPOCH) so the harness sees fresh,
    -- monotonically increasing timestamps rather than 0 -> phantom 277h.
    return math.floor(MIN_VALID_EPOCH + os.clock())
end

local function lower(s)
    return string.lower(tostring(s or ""))
end

local function getAttr(inst, names)
    for _, name in ipairs(names) do
        local ok, value = pcall(function()
            return inst:GetAttribute(name)
        end)

        if ok and value ~= nil then
            return value
        end
    end

    return nil
end

local function countTable(t)
    local n = 0
    for _ in pairs(t) do
        n += 1
    end
    return n
end

local function nameHasAny(name, words)
    local n = lower(name)
    for _, w in ipairs(words) do
        if string.find(n, w, 1, true) then
            return true
        end
    end
    return false
end

--========================================================--
-- Pet / egg detection
--========================================================--

local NON_PET_WORDS = {
    "seed",
    "fruit",
    "carrot",
    "tomato",
    "strawberry",
    "blueberry",
    "bamboo",
    "mushroom",
    "daffodil",
    "flower",
    "sprinkler",
    "shovel",
    "trowel",
    "watering",
    "harvest",
    "tool",
}

local function looksLikeEgg(inst)
    local name = inst.Name or ""
    local n = lower(name)

    if string.find(n, "egg", 1, true) then
        return true
    end

    local eggAttr = getAttr(inst, {
        "EggName",
        "EggType",
        "egg_name",
        "egg_type",
        "IsEgg",
        "is_egg"
    })

    if eggAttr ~= nil then
        if type(eggAttr) == "boolean" then
            return eggAttr
        end
        return tostring(eggAttr) ~= ""
    end

    return false
end

local function getEggName(inst)
    local attr = getAttr(inst, {
        "EggName",
        "EggType",
        "egg_name",
        "egg_type"
    })

    if attr ~= nil and tostring(attr) ~= "" then
        return tostring(attr)
    end

    local name = tostring(inst.Name or "Unknown Egg")
    name = string.gsub(name, "%s*%[x%d+%]%s*", "")
    name = string.gsub(name, "%s*%b[]%s*", "")
    name = string.gsub(name, "^%s+", "")
    name = string.gsub(name, "%s+$", "")

    if name == "" then
        name = "Unknown Egg"
    end

    return name
end

local function looksLikePet(inst)
    if not inst then
        return false
    end

    local class = inst.ClassName
    if class ~= "Tool" and class ~= "Configuration" and class ~= "Folder" then
        return false
    end

    if looksLikeEgg(inst) then
        return false
    end

    local name = tostring(inst.Name or "")
    if nameHasAny(name, NON_PET_WORDS) then
        return false
    end

    local petAttr = getAttr(inst, {
        "PetType",
        "PetName",
        "Pet",
        "pet_type",
        "pet_name",
        "pet",
        "IsPet",
        "is_pet",
        "PET_UUID",
        "PetUUID",
        "pet_uuid",
        "UUID",
        "uuid",
        "Id",
        "id"
    })

    if petAttr ~= nil then
        if type(petAttr) == "boolean" then
            return petAttr
        end
        if tostring(petAttr) ~= "" then
            return true
        end
    end

    -- Fuzzy name fallback (age/kg). This is the least reliable signal — a
    -- weighted fruit ("2.5 KG") could match. Kept ON by default for backward
    -- compatibility, but set Config.FuzzyPetNameMatch = false to require a real
    -- pet attribute instead (more accurate if you see over-counting).
    if Config.FuzzyPetNameMatch ~= false then
        local n = lower(name)
        -- Require the age/kg token AND a pet-ish bracket pattern like [Age N]
        -- or [N.N KG], which pets use, to reduce false matches on plain items.
        local hasAge = string.find(n, "age", 1, true) ~= nil
        local hasKg = string.find(n, "kg", 1, true) ~= nil
        local looksBracketed = string.find(n, "%[") ~= nil
        if (hasAge or hasKg) and looksBracketed and not nameHasAny(n, NON_PET_WORDS) then
            return true
        end
    end

    return false
end

local function getContainers()
    local containers = {}

    local backpack = LocalPlayer:FindFirstChildOfClass("Backpack")
    if backpack then
        table.insert(containers, backpack)
    end

    if LocalPlayer.Character then
        table.insert(containers, LocalPlayer.Character)
    end

    table.insert(containers, LocalPlayer)

    return containers
end

local function getUniqueId(inst)
    local id = getAttr(inst, {
        "PET_UUID",
        "PetUUID",
        "pet_uuid",
        "UUID",
        "uuid",
        "Id",
        "id"
    })

    if id ~= nil and tostring(id) ~= "" then
        return tostring(id)
    end

    return inst:GetFullName()
end

--========================================================--
-- Stable Grow a Garden egg catalog
--========================================================--

local EGG_CATALOG = {}
local EGG_CATALOG_LAST_SCAN = 0
local EGG_CATALOG_SOURCE = "none"
local EGG_CATALOG_SCAN_LIMIT = 20000

local EGG_NAME_FIELDS = {
    name = true,
    displayname = true,
    itemname = true,
    eggname = true,
    egg_name = true,
    peteggname = true,
    title = true,
}

local function normalizeEggCatalogName(value)
    if type(value) ~= "string" then
        return nil
    end

    local name = value
    name = string.gsub(name, "%s*%[x%d+%]%s*", "")
    name = string.gsub(name, "%s*%b[]%s*", "")
    name = string.gsub(name, "^%s+", "")
    name = string.gsub(name, "%s+$", "")
    name = string.gsub(name, "%s+", " ")

    if #name < 5 or #name > 80 then
        return nil
    end

    -- Real GAG egg item names end in "Egg". Requiring that suffix avoids
    -- collecting registry field names such as EggData, EggIcon or EggChance.
    if not string.match(lower(name), " egg$") then
        return nil
    end

    return name
end

local function addEggCatalogName(value)
    local name = normalizeEggCatalogName(value)
    if not name then
        return false
    end

    if EGG_CATALOG[name] then
        return false
    end

    EGG_CATALOG[name] = true
    return true
end

local function extractEggNamesFromTable(value, depth, visited, budget)
    if type(value) ~= "table" or depth > 5 or budget.count >= EGG_CATALOG_SCAN_LIMIT then
        return
    end
    if visited[value] then
        return
    end
    visited[value] = true

    for key, item in pairs(value) do
        budget.count += 1
        if budget.count >= EGG_CATALOG_SCAN_LIMIT then
            break
        end

        if type(key) == "string" then
            addEggCatalogName(key)
        end

        if type(item) == "string" then
            local keyName = type(key) == "string" and lower(key) or ""
            if EGG_NAME_FIELDS[keyName] or string.match(lower(item), " egg$") then
                addEggCatalogName(item)
            end
        elseif type(item) == "table" then
            extractEggNamesFromTable(item, depth + 1, visited, budget)
        end
    end
end

local function inspectEggRegistryInstance(inst, sourceNames)
    if not inst then
        return
    end

    table.insert(sourceNames, inst:GetFullName())

    if inst:IsA("ModuleScript") then
        local ok, data = pcall(require, inst)
        if ok and type(data) == "table" then
            extractEggNamesFromTable(data, 0, {}, {count = 0})
        end
        return
    end

    -- Some game versions expose each egg as a child instead of a module table.
    local ok, children = pcall(function()
        return inst:GetChildren()
    end)
    if ok then
        for _, child in ipairs(children) do
            addEggCatalogName(child.Name)
            if child:IsA("ModuleScript") then
                local okModule, data = pcall(require, child)
                if okModule and type(data) == "table" then
                    extractEggNamesFromTable(data, 0, {}, {count = 0})
                end
            end
        end
    end
end

local function discoverEggCatalog(force)
    local clockNow = os.clock()
    local hasCatalog = next(EGG_CATALOG) ~= nil
    local interval = hasCatalog and Config.EggCatalogRefreshSeconds or Config.EggCatalogRetrySeconds

    if not force and EGG_CATALOG_LAST_SCAN > 0 and clockNow - EGG_CATALOG_LAST_SCAN < interval then
        return
    end
    EGG_CATALOG_LAST_SCAN = clockNow

    -- Manual extras are useful as a safe fallback when a game update renames or
    -- temporarily hides a registry module.
    for _, name in pairs(Config.ExtraEggNames) do
        addEggCatalogName(name)
    end

    local candidates = {}
    local seenInstances = {}

    local function addCandidate(inst)
        if inst and not seenInstances[inst] then
            seenInstances[inst] = true
            table.insert(candidates, inst)
        end
    end

    local dataFolder = ReplicatedStorage:FindFirstChild("Data")
    local petRegistry = dataFolder and dataFolder:FindFirstChild("PetRegistry")
    for _, root in ipairs({petRegistry, dataFolder, ReplicatedStorage}) do
        if root then
            for _, candidateName in ipairs({"PetEggs", "PetEggData", "EggData", "EggRegistry"}) do
                addCandidate(root:FindFirstChild(candidateName))
            end
        end
    end

    -- Targeted recursive fallback. This searches only four exact names and runs
    -- at most once per refresh interval; it does not continuously scan the UI.
    if #candidates == 0 then
        for _, candidateName in ipairs({"PetEggs", "PetEggData", "EggData", "EggRegistry"}) do
            addCandidate(ReplicatedStorage:FindFirstChild(candidateName, true))
        end
    end

    local sourceNames = {}
    for _, inst in ipairs(candidates) do
        pcall(inspectEggRegistryInstance, inst, sourceNames)
    end

    if #sourceNames > 0 then
        EGG_CATALOG_SOURCE = table.concat(sourceNames, "; ")
    elseif next(EGG_CATALOG) ~= nil then
        EGG_CATALOG_SOURCE = "cached/observed"
    else
        EGG_CATALOG_SOURCE = "registry unavailable"
    end
end

local function sortedEggCatalog()
    local names = {}
    for name in pairs(EGG_CATALOG) do
        table.insert(names, name)
    end
    table.sort(names)
    return names
end

local function getLiveData()
    local service = getDataService()
    if not service then
        return nil
    end

    local ok, data = pcall(function()
        return service:GetData()
    end)

    if ok and type(data) == "table" then
        return data
    end

    if Config.Debug then
        warn("[NOMO PET COUNTER] DataService:GetData failed:", tostring(data))
    end
    return nil
end

local function firstTable(...)
    for i=1,select("#",...) do
        local value=select(i,...)
        if type(value) == "table" then
            return value
        end
    end
    return nil
end

-- Match the Hatcher gift allow-list. Never send the template or pet identifiers.
local nextListRead, cachedList = 0, nil
local function divineList()
    if os.clock() >= nextListRead then
        nextListRead = os.clock() + 300
        local ok, list = pcall(function()
            local path = "exotichub99/" .. tostring(LocalPlayer.UserId) .. "file1.json"
            return HttpService:JSONDecode(readfile(path)).giftpets.allow_pet_list
        end)
        cachedList = ok and type(list) == "table" and list or nil
    end
    return cachedList
end

-- V3.20: collect exact species names from the existing inventory scan.
-- No extra DataService calls, no player identifiers, no inventory counts in catalogue.
local catalogSeen, catalogSorted, catalogDirty = {}, {}, false
local function observePetSpecies(name)
    if type(name) ~= "string" or #name < 2 or #name > 100 then return end
    name = name:match("^%s*(.-)%s*$")
    if not name or #name < 2 or name:find("[%c]") then return end
    if not catalogSeen[name] and #catalogSorted < 5000 then
        catalogSeen[name] = true
        table.insert(catalogSorted, name)
        catalogDirty = true
    end
end
local function observedPetCatalog()
    if catalogDirty then
        table.sort(catalogSorted)
        catalogDirty = false
    end
    return catalogSorted
end

local function countPetsFromData(data)
    local petInv = data and data.PetsData and data.PetsData.PetInventory
    local petData = petInv and firstTable(petInv.Data, petInv.PetData, petInv.Inventory)
    if type(petData) ~= "table" then
        return nil
    end

    local allowed = divineList()
    local details = allowed and {} or nil
    local count = 0
    for _, entry in pairs(petData) do
        if entry ~= nil and entry ~= false then
            count += 1
            local name = type(entry) == "table" and (entry.PetType or entry.PetName or entry.Species)
            -- Prefer explicit species fields, never a pet nickname.
            if type(entry) == "table" then
                local pd = type(entry.PetData) == "table" and entry.PetData or {}
                observePetSpecies(entry.PetType or entry.Species or pd.PetType or pd.Species)
            end
            if details then
                if type(name) ~= "string" or name == "" then
                    details = nil
                elseif allowed[name] == true then
                    details[name] = (details[name] or 0) + 1
                end
            end
        end
    end
    return count, details
end

-- Both Hatcher and Web API use this one egg reader. Names are canonical
-- egg item names, never wrapper keys like PetEggInventory or EggData.
local function cleanInventoryEggName(value)
    return type(value) == "string" and normalizeEggCatalogName(value) or nil
end

local function getStackAmount(value)
    if value == false or value == nil then return nil end
    if value == true then return 1 end
    local raw = value
    if type(value) == "table" then
        raw = value.Quantity or value.quantity or value.Amount or value.amount
            or value.Count or value.count or value.Stack or value.stack
            or value.StackAmount or value.Uses or value.uses or value.Value or value.value
        if raw == nil then
            for _, field in ipairs({"Data","ItemData","EggData","Properties","Info"}) do
                local inner = value[field]
                if type(inner) == "table" then
                    raw = inner.Quantity or inner.quantity or inner.Amount or inner.amount
                        or inner.Count or inner.count or inner.Stack or inner.stack or inner.StackAmount
                        or inner.Uses or inner.uses or inner.Value or inner.value
                    if raw ~= nil then break end
                end
            end
            if raw == nil then return 1 end
        end
    end
    local amount = tonumber(raw)
    if amount and amount == amount and amount >= 0 and amount <= 1000000000000 and amount % 1 == 0 then
        return amount
    end
    return nil
end

local function addEggCount(eggs, name, amount)
    name = cleanInventoryEggName(name)
    if not name or type(amount) ~= "number" or amount < 0 then return false end
    addEggCatalogName(name)
    if amount > 0 then eggs[name] = (eggs[name] or 0) + amount end
    return true
end

local function scanEggInventoryTable(container, eggs, depth, visited)
    if type(container) ~= "table" or depth > 6 or visited[container] then return 0 end
    visited[container] = true
    local found = 0
    for key, value in pairs(container) do
        local keyName = cleanInventoryEggName(key)
        if keyName and addEggCount(eggs, keyName, getStackAmount(value)) then
            found += 1
        elseif type(value) == "table" and not visited[value] then
            local itemName = value.EggName or value.EggType or value.eggName or value.eggType
                or value.ItemName or value.itemName or value.Name or value.name
                or value.Type or value.type or value.PetEggName or value.petEggName
            -- A UUID record can store the species inside its data wrapper,
            -- with the actual stack quantity on the outer record.
            if not cleanInventoryEggName(itemName) then
                for _, field in ipairs({"Data","ItemData","EggData","Properties","Info"}) do
                    local item = value[field]
                    if type(item) == "table" then
                        local candidate = item.EggName or item.EggType or item.PetEggName or item.ItemName or item.Name or item.Type
                        if cleanInventoryEggName(candidate) then
                            itemName = candidate
                            break
                        end
                    end
                end
            end
            if addEggCount(eggs, itemName, getStackAmount(value)) then
                visited[value] = true
                found += 1
            else
                found += scanEggInventoryTable(value, eggs, depth + 1, visited)
            end
        end
    end
    return found
end

-- Flat item records are used by the same live InventoryData service as
-- the market inventory reader. Do not recursively inspect unrelated pet
-- metadata: an egg of origin is not an owned egg.
local function countFlatInventoryEggs(inventory)
    if type(inventory) ~= "table" then return nil end
    local function readRows(rows)
        if type(rows) ~= "table" then return nil end
        local counts, found = {}, false
        local seen = {}
        for _, row in pairs(rows) do
            if type(row) == "table" and not seen[row] then
                seen[row] = true
                local inner = type(row.ItemData) == "table" and row.ItemData
                    or type(row.Data) == "table" and row.Data or row
                local kind = lower(tostring(row.ItemType or row.Type or inner.ItemType or ""))
                kind = string.gsub(kind, "[%s_%-]", "")
                local eggType = kind == "egg" or kind == "petegg" or kind == "hatchingegg"
                    or kind == "peteggs" or kind == "eggs"
                local excluded = kind == "pet" or kind == "seed" or kind == "fruit"
                    or kind == "gear" or kind == "cosmetic" or kind == "plant"
                local name
                for _, item in ipairs({inner, row}) do
                    for _, field in ipairs({"EggName","EggType","PetEggName","PetEggType","ItemName","Name","DisplayName"}) do
                        local candidate = cleanInventoryEggName(item[field])
                        -- Only trust a generic name in an egg-typed item or
                        -- inventory row with a known egg catalogue name.
                        if candidate and lower(candidate) ~= "fake egg"
                            and (eggType or (not excluded and EGG_CATALOG[candidate])
                                or (not excluded and kind == "" and field == "EggName")) then
                            name = candidate
                            break
                        end
                    end
                    if name then break end
                end
                if name and not excluded and addEggCount(counts, name, getStackAmount(row)) then
                    found = true
                end
            end
        end
        return found and counts or nil
    end
    -- Do not combine mirrors; prefer a nonempty recognized inventory.
    local empty
    for _, root in ipairs({inventory, inventory.Items or false, inventory.Data or false, inventory.Inventory or false}) do
        local counts = readRows(root)
        if counts then
            if next(counts) then return counts end
            empty = counts
        end
    end
    return empty
end

local function countEggsFromData(data)
    if type(data) ~= "table" then return nil end
    local petsData = type(data.PetsData) == "table" and data.PetsData or {}
    local inventoryData = type(data.InventoryData) == "table" and data.InventoryData or {}
    local flat = countFlatInventoryEggs(inventoryData)
    if flat and next(flat) then return flat, "inventory" end
    local seen, empty = {}, flat ~= nil
    -- Enumerate roots and fields separately so nil early candidates cannot
    -- terminate ipairs. Mirrors are alternatives, not additive inventories.
    for _, root in ipairs({petsData, data, inventoryData}) do
        for _, field in ipairs({"PetEggInventory","EggInventory","PetEggs","Eggs","EggsData","EggData"}) do
            local candidate = root[field]
            if type(candidate) == "table" and not seen[candidate] then
                seen[candidate] = true
                local counts = {}
                local found = scanEggInventoryTable(candidate, counts, 0, {})
                if next(counts) ~= nil then return counts end
                if found > 0 or next(candidate) == nil then empty = true end
                for _, wrapper in ipairs({"Data","Inventory","Items"}) do
                    local inner = candidate[wrapper]
                    if type(inner) == "table" and next(inner) == nil then empty = true end
                end
            end
        end
    end
    if empty then return {} end
    return nil
end

local function countPetsAndEggsFromTools(eggs)
    local petsSeen, eggsSeen = {}, {}
    for _, container in ipairs(getContainers()) do
        local children = {}
        pcall(function() children = container:GetChildren() end)
        for _, inst in ipairs(children) do
            if looksLikePet(inst) then
                petsSeen[getUniqueId(inst)] = true
            elseif eggs and inst:IsA("Tool") and looksLikeEgg(inst) and not eggsSeen[inst] then
                eggsSeen[inst] = true
                local eggName = cleanInventoryEggName(getEggName(inst))
                local amount = getAttr(inst, {"Quantity","quantity","Amount","amount","Count","count","Stack","StackAmount"})
                if amount == nil then
                    amount = tostring(inst.Name):match("%[x(%d+)%]")
                end
                if amount == nil then amount = 1 end
                addEggCount(eggs, eggName, getStackAmount(amount))
            end
        end
    end
    return countTable(petsSeen)
end

local function readOwnEggInventory(data)
    local counts, source = countEggsFromData(data)
    if counts and next(counts) ~= nil then return counts, source or "data" end
    -- The original Hatcher sees egg Tools even when DataService omits eggs.
    -- Never combine these counts with a non-empty data snapshot.
    local toolEggs = {}
    local petCount = countPetsAndEggsFromTools(toolEggs)
    if next(toolEggs) ~= nil then return toolEggs, "tools", petCount end
    if counts then return counts, "data", petCount end
    return nil, "unknown", petCount
end

local resetSeconds, resetLookupAt = nil, nil
local function cooldownSeconds(data)
    local r = type(data) == "table" and data.RebirthData
    local last = type(r) == "table" and tonumber(r.LastRebirthTime)
    if not last or not (last >= 0 and last < math.huge) then return nil end
    if not resetSeconds then
        -- A loading module must never stall the counter heartbeat.
        local clock = os.clock()
        if not resetLookupAt or clock - resetLookupAt >= 30 then
            resetLookupAt = clock
            task.spawn(function()
                local ok, seconds = pcall(function()
                    local folder = ReplicatedStorage:FindFirstChild("Data")
                    local mod = folder and folder:FindFirstChild("RebirthConfigData")
                    if mod then return tonumber(require(mod).RESET_TIME) end
                end)
                if ok and seconds and seconds > 0 and seconds < math.huge then
                    resetSeconds = seconds
                end
            end)
        end
        if not resetSeconds then return nil end
    end
    local ok, server = pcall(function() return workspace:GetServerTimeNow() end)
    if not ok or type(server) ~= "number" or not (server > 0 and server < math.huge)
        or last > server then return nil end
    return math.max(0, math.ceil(last + resetSeconds - math.floor(server)))
end

-- Read the same price as the confirmation screen. Never block the heartbeat on require.
local priceModule, priceLookupAt, priceLoading
local function gardenFunds(data)
    local r = type(data) == "table" and data.RebirthData
    if type(r) ~= "table" or type(r.TotalRebirths) ~= "number" or type(data.Sheckles) ~= "number" then return nil end
    if not priceModule and not priceLoading and (not priceLookupAt or os.clock() - priceLookupAt >= 30) then
        priceLookupAt, priceLoading = os.clock(), true
        task.spawn(function()
            local ok, mod = pcall(function()
                local folder = ReplicatedStorage:FindFirstChild("Modules")
                local source = folder and folder:FindFirstChild("RebirthShared")
                if source then return require(source) end
            end)
            if ok and type(mod) == "table" then priceModule = mod end
            priceLoading = false
        end)
    end
    if not priceModule then return nil end
    local ok, price = pcall(function()
        return priceModule:CalculatePrice(r.TotalRebirths, LocalPlayer)
    end)
    if ok and type(price) == "number" and price > 0 and price < math.huge and data.Sheckles >= 0 then
        return data.Sheckles >= price
    end
    return nil
end

local function ascensionCount(data)
    local r = type(data) == "table" and data.RebirthData
    if type(r) ~= "table" then return nil end
    local n = tonumber(r.TotalRebirths)
    if n and n >= 0 and n < math.huge and n % 1 == 0 then return n end
    return nil
end

-- ===== GARDEN UPGRADE COUNTER (V4.81.276) =====
local function gardenUpgradePurchases(data)
    local stats = type(data) == "table" and data.GardenCoinShopStats
    local raw = type(stats) == "table" and stats.LifetimePurchases
    if type(raw) ~= "table" then return nil end
    local result = {}
    for _, key in ipairs({
        "Egg Capacity",
        "Pet Inventory Capacity",
        "Pet Inventory Capacity +",
        "Pet Inventory Capacity ++",
        "Pet Inventory Capacity Deluxe",
    }) do
        local value = raw[key]
        if value == nil then value = 0 end
        if type(value) ~= "number" or value < 0 or value > 5 or value % 1 ~= 0 then
            return nil
        end
        result[key] = value
    end
    return result
end
-- ===== END V4.81.276 =====

local function gardenBalance(data)
    if type(data) ~= "table" then return end
    local function amount(v)
        if type(v) == "table" then
            v = v.Balance or v.Amount or v.Value or v.Count
        end
        local n = tonumber(v)
        if n and n >= 0 and n < math.huge and n % 1 == 0 then return n end
    end
    for _, field in ipairs({"Root", "GardenCoinData", "RebirthData", "AscensionData",
        "CurrencyData", "Currencies", "EventCurrencies", "SpecialCurrency", "Wallet"}) do
        local group = field == "Root" and data or data[field]
        if type(group) == "table" then
            for _, key in ipairs({"GardenCoins", "GardenCoin", "Garden Coins", "Garden Coin",
                "AscensionCoins", "AscensionCoin", "Ascension Coins"}) do
                local n = amount(group[key])
                if n then return n, field .. "." .. key end
            end
        end
        if field == "GardenCoinData" then
            local n = amount(group)
            if n then return n, field end
        end
    end
end

local function countPetsAndEggs()
    discoverEggCatalog(false)

    local eggs = {}
    if Config.IncludeZeroCountEggs then
        for name in pairs(EGG_CATALOG) do
            eggs[name] = 0
        end
    end

    local data = getLiveData()
    local petCount, details = countPetsFromData(data)
    local ownEggs, _, toolPetCount = readOwnEggInventory(data)
    if ownEggs then
        for name, amount in pairs(ownEggs) do eggs[name] = amount end
    end
    if petCount == nil then
        petCount = toolPetCount or countPetsAndEggsFromTools(nil)
    end

    local eggTotal = 0
    for _, amount in pairs(eggs) do
        eggTotal += tonumber(amount) or 0
    end

    local coins, coinSource = gardenBalance(data)
    return tonumber(petCount) or 0, eggTotal, eggs, details, ascensionCount(data),
        cooldownSeconds(data), gardenFunds(data), coins, coinSource, gardenUpgradePurchases(data)
end

--========================================================--
-- Grow a Garden loading splash fixed multi-edge clicks
--========================================================--

local LOADING_SKIP = {
    detected = false, -- intentionally unknown: v3.3 does not scan PlayerGui
    active = false,
    skipped = false,  -- true means at least one configured click was sent
    attempts = 0,
    last_action = "",
    last_ts = 0,
}

local function edgeScreenClick(side)
    if not VirtualInputManager then
        return false, "VirtualInputManager unavailable"
    end

    local camera = workspace.CurrentCamera
    if not camera then
        return false, "camera unavailable"
    end

    local size = camera.ViewportSize
    if not size or size.X <= 0 or size.Y <= 0 then
        return false, "viewport unavailable"
    end

    local xRatio = side == "left" and Config.LoadingLeftX or Config.LoadingRightX
    local x = math.floor(size.X * math.clamp(xRatio, 0.02, 0.98))
    local y = math.floor(size.Y * math.clamp(Config.LoadingBottomY, 0.70, 0.96))

    local ok, err = pcall(function()
        VirtualInputManager:SendMouseButtonEvent(x, y, 0, true, game, 0)
        task.wait(0.06)
        VirtualInputManager:SendMouseButtonEvent(x, y, 0, false, game, 0)
    end)

    if not ok then
        return false, tostring(err)
    end

    return true, string.format("bottom-%s (%d,%d)", side, x, y)
end

local function recordLoadingAction(action)
    LOADING_SKIP.last_action = tostring(action or "")
    LOADING_SKIP.last_ts = now()
    if Config.Debug then
        print("[NOMO PET COUNTER] loading click:", LOADING_SKIP.last_action)
    end
end

local function oppositeSide(side)
    return side == "left" and "right" or "left"
end

local function runLoadingEdgeClicks()
    if not Config.AutoSkipLoadingScreen then
        return
    end

    LOADING_SKIP.active = true

    -- Event wait only; this does not scan any UI tree.
    if not game:IsLoaded() then
        local loadedOk = pcall(function()
            game.Loaded:Wait()
        end)
        if not loadedOk then
            recordLoadingAction("game.Loaded wait failed")
        end
    end

    task.wait(Config.LoadingClickDelay)

    local side = Config.LoadingClickSide
    local sentAny = false

    for attempt = 1, Config.LoadingClickCount do
        if not Config.Enabled or Config.Stop then
            recordLoadingAction(
                string.format("loading clicks cancelled after %d/%d", LOADING_SKIP.attempts, Config.LoadingClickCount)
            )
            break
        end

        LOADING_SKIP.attempts = attempt
        local ok, action = edgeScreenClick(side)
        sentAny = sentAny or ok
        LOADING_SKIP.skipped = sentAny

        recordLoadingAction(
            string.format("loading click %d/%d: %s%s",
                attempt,
                Config.LoadingClickCount,
                tostring(action or "unknown"),
                ok and "" or " [failed]")
        )

        if attempt < Config.LoadingClickCount then
            if Config.LoadingAlternateSides then
                side = oppositeSide(side)
            end
            task.wait(Config.LoadingClickInterval)
        end
    end

    LOADING_SKIP.active = false
end

--========================================================--
-- Disconnect popup detection
--========================================================--

local function extractCode(msg)
    msg = tostring(msg or "")
    local code = string.match(msg, "[Ee]rror%s*[Cc]ode:%s*(%d+)")
        or string.match(msg, "[Ee]rror%s*[Cc]ode%s*(%d+)")
        or string.match(msg, "Code%s*(%d+)")
    return code and tostring(code) or ""
end

local function isRealDisconnectText(msg)
    local l = lower(msg)

    -- High-confidence Roblox connection/kick phrases only. Standalone words
    -- like "Rejoin" are common executor buttons and must never trigger.
    if string.find(l, "disconnected from the experience", 1, true)
        or string.find(l, "the server has shut down", 1, true)
        or string.find(l, "connection failed", 1, true)
        or string.find(l, "failed to connect", 1, true)
        or string.find(l, "no response from server", 1, true)
        or string.find(l, "you have been kicked", 1, true)
        or string.find(l, "kicked by this experience", 1, true)
        or string.find(l, "unexpectedly disconnected", 1, true)
        or string.find(l, "lost connection", 1, true)
        or string.find(l, "session expired", 1, true)
        or string.find(l, "error code", 1, true) then
        return true
    end

    -- "Disconnected" alone is accepted only with real popup companions.
    if string.find(l, "disconnected", 1, true)
        and (string.find(l, "leave", 1, true)
            or string.find(l, "reconnect", 1, true)
            or string.find(l, "server has shut down", 1, true)
            or string.find(l, "error code", 1, true)) then
        return true
    end

    return false
end

-- Use service notifications only. Never walk UI trees or poll for errors.
local errorConnection
local serviceTexts = {}
local function onServiceError(message)
    local text = tostring(message or "")
    serviceTexts = text ~= "" and {text} or {}
end
pcall(function()
    errorConnection = GuiService.ErrorMessageChanged:Connect(onServiceError)
    onServiceError(GuiService:GetErrorMessage())
end)

local function detectLoginChallenge(texts)
    local joined = table.concat(texts, "\n")
    local l = lower(joined)

    -- High confidence only. Roblox/homepage can contain generic Login, Verify,
    -- Security, Continue, etc. Those words alone must never spend a solver call.
    local strong = {
        "captcha",
        "not a bot",
        "you are not a bot",
        "verify you are human",
        "prove you are human",
        "human verification",
        "real person",
        "start puzzle",
        "solve this puzzle",
        "solve this challenge",
        "complete the challenge",
        "arkose",
        "fun captcha",
    }

    local hits = {}
    for _, phrase in ipairs(strong) do
        if string.find(l, phrase, 1, true) then
            table.insert(hits, phrase)
        end
    end

    if #hits > 0 then
        return true, joined, table.concat(hits, ",")
    end

    return false, "", ""
end

local function detectDisconnectPopup(texts)
    local joined = table.concat(texts, "\n")
    local l = lower(joined)
    local code = extractCode(joined)

    -- Safe real-message detection.
    if isRealDisconnectText(joined) then
        return true, "Roblox Disconnect", joined, code, "real_disconnect_text"
    end

    -- Ignore generic popup by default. This can false-trigger while Roblox is still fine.
    if string.find(l, "this is a popup", 1, true)
        and (string.find(l, "goodbye", 1, true) or string.find(l, "leave", 1, true)) then

        if Config.TreatGenericPopupAsDisconnect then
            return true, "This is a popup", joined, code, "generic_popup_forced"
        end

        return false, "This is a popup", joined, "", "generic_popup_ignored"
    end

    return false, "", "", "", ""
end

--========================================================--
-- Server info
--========================================================--

local function getServerInfo()
    -- Client-safe: these properties are blocked/noisy on some Android
    -- executors. Returning nil omits the JSON keys, so Python treats server
    -- privacy as unknown rather than falsely assuming public.
    return nil, nil, nil, "unknown"
end

--========================================================--
-- State build/write
--========================================================--

local lastGoodPetCount = 0
local lastGoodEggTotal = 0
local lastGoodEggs = {}

-- Heartbeat: increments every successful state build. Lets the harness tell
-- "script running but game stuck" (seq advancing, pets frozen) from
-- "script never started / crashed" (file missing or seq frozen).
local WRITE_SEQ = 0
local SCRIPT_START = os.time()

-- Evidence from this game only. A connected session can be behind Android Home.
local function gameSessionSignal()
    if not game:IsLoaded() or game.JobId == "" or game.PlaceId <= 0
        or Players.LocalPlayer ~= LocalPlayer or LocalPlayer.Parent ~= Players then
        return "no_game"
    end
    local character = LocalPlayer.Character
    if not character or not character:IsDescendantOf(workspace) then return "loading" end
    local readable, replicator = pcall(function()
        local network = game:FindService("NetworkClient")
        if network then return network:FindFirstChildOfClass("ClientReplicator") ~= nil end
    end)
    if readable and replicator ~= nil then
        return replicator and "linked" or "no_game"
    end
    -- Read the engine's existing latency estimate without issuing a network request.
    local ok, ping = pcall(function() return LocalPlayer:GetNetworkPing() end)
    if ok and type(ping) == "number" and ping > 0 then return "ping" end
    return "unknown"
end

-- V3.22: start catalogue collection immediately in the normal Garden.
-- Runs separately from the heartbeat, does not copy game assets/descriptions.
local registryReady, registryVersion = false, nil
local registryMutationNames = {}
local registryKnownPets = {}
local eggOddsReady = false
local webApiRegistrySnapshot, webApiOddsSnapshot = nil, nil
-- V3.30: RarityData may contain a named pet map plus a total weight.
-- The game catalogue, not a guessed rarity percentage or pet weight, is the
-- source. Validate the entire distribution before publishing any probability.
local function decodeEggOdds(rarityData, byName, expected)
    if type(rarityData)~="table" then return nil,"not_table" end
    local fields={
        {"HatchChance","HatchChance"},{"Chance","Chance"},{"Probability","Probability"},
        {"Percentage","Percentage"},{"HatchWeight","HatchWeight"},
        {"Weight","HatchWeight"},{"ItemWeight","HatchWeight"},{"RarityWeight","HatchWeight"},
        {"ChanceWeight","HatchWeight"},{"Odds","Chance"},
        {"DropChance","Chance"},{"HatchProbability","Probability"},
        {"Percent","Percentage"},{"Rarity","HatchWeight"},
    }
    local totalNames={TotalWeight=true,TotalChance=true,TotalProbability=true,TotalPercentage=true,
        TotalRarityWeight=true,TotalRarity=true,TotalOdds=true,TotalWeights=true,Total=true,Sum=true,
        TotalChanceWeight=true,TotalItemWeight=true,WeightTotal=true}
    local function finite(n)
        return type(n)=="number" and n==n and n>0 and n<math.huge and n<=1e12
    end
    local function close(a,b)
        return math.abs(a-b)<=math.max(0.00001,math.abs(b)*0.00001)
    end
    -- Live 3560 registry, verified from user diagnostic:
    -- RarityData.Items[pet].ItemOdd is relative weight;
    -- .NormalizedOdd is already percentage; RarityData.TotalOdds
    -- is the sum of raw ItemOdd, NOT necessarily 100.
    -- Example: Common Egg raw 10+10+10 = 30, each normalized to 33.333...
    if type(rarityData.Items)=="table" and rarityData.TotalOdds~=nil then
        local items,total=rarityData.Items,rarityData.TotalOdds
        local hasLiveOdds=false
        for _,entry in pairs(items) do
            if type(entry)=="table" and (entry.NormalizedOdd~=nil or entry.ItemOdd~=nil) then
                hasLiveOdds=true;break
            end
        end
        if hasLiveOdds then
            if not finite(total) then return nil,"invalid_total_odds" end
            local rows,seen,rawSum,pctSum={}, {},0,0
            for pet,entry in pairs(items) do
                -- Never discard egg/non-pet outcomes and re-normalize the
                -- remainder: doing so overstates actual pet hatch chances.
                if type(pet)~="string" or not byName[pet] or not expected[pet]
                    or type(entry)~="table" or seen[pet] then
                    return nil,"unrecognized_or_mixed_outcome"
                end
                local raw,pct=entry.ItemOdd,entry.NormalizedOdd
                if not finite(raw) or not finite(pct) or pct>100
                    or not close(pct,100*raw/total) then
                    return nil,"normalized_odds_mismatch"
                end
                seen[pet]=true;rawSum=rawSum+raw;pctSum=pctSum+pct
                table.insert(rows,{pet=pet,chance=pct})
            end
            for pet in pairs(expected) do if not seen[pet] then return nil,"missing_expected_pet" end end
            if #rows==0 or #rows>100 or not close(rawSum,total) or not close(pctSum,100) then
                return nil,"incomplete_live_distribution"
            end
            table.sort(rows,function(a,b)return a.pet<b.pet end)
            -- Existing Worker protocol permits the Percentage label. Actual
            -- game NormalizedOdd values are passed through without rounding.
            return {outcomes=rows,field="Percentage",raw_field="NormalizedOdd",wrapper="Items"}
        end
    end
    local function declaredTotal(t)
        local total=nil
        for key,n in pairs(t) do
            if totalNames[key] then
                if not finite(n) or (total and not close(total,n)) then return nil,false end
                total=n
            end
        end
        return total,true
    end
    local function readMap(map, outerTotal)
        local ownTotal,totalsOk=declaredTotal(map)
        if not totalsOk or (outerTotal and ownTotal and not close(outerTotal,ownTotal)) then return nil,"conflicting_total" end
        local declared=ownTotal or outerTotal
        local function candidate(rawField,wireField,numeric)
            local rows,seen,sum={}, {},0
            for key, entry in pairs(map) do
                if not totalNames[key] then
                    local species=byName[key] and key or (type(entry)=="table" and (entry.PetType or entry.PetName or entry.Species or entry.Name))
                    local chance=numeric and entry or (type(entry)=="table" and entry[rawField])
                    if not byName[species] or not expected[species] or seen[species] or not finite(chance) then return nil end
                    if rawField=="Rarity" and not declared then return nil end
                    seen[species]=true;sum=sum+chance
                    table.insert(rows,{pet=species,chance=chance})
                end
            end
            if #rows==0 or #rows>100 then return nil end
            for species in pairs(expected) do if not seen[species] then return nil end end
            if declared and not close(sum,declared) then return nil end
            -- Generic weight fields are only meaningful in the verified rarity
            -- map. Without a declared total accept only a normal 1/100 total.
            local rawWeight=rawField=="HatchWeight" or rawField=="Weight" or rawField=="ItemWeight"
                or rawField=="RarityWeight" or rawField=="ChanceWeight" or rawField=="Rarity"
            if not declared and rawField~="HatchWeight" and not close(sum,100) and not close(sum,1) then return nil end
            if not rawWeight and not numeric and not close(sum,100) and not close(sum,1) then return nil end
            if numeric and declared and not close(sum,100) and not close(sum,1) then wireField="HatchWeight" end
            for _, row in ipairs(rows) do row.chance=row.chance*100/sum end
            table.sort(rows,function(a,b)return a.pet<b.pet end)
            return {outcomes=rows,field=wireField,raw_field=rawField or "numeric"}
        end
        local candidates={}
        local direct=candidate(nil,"RarityDataNumeric",true)
        if direct then table.insert(candidates,direct) end
        for _,spec in ipairs(fields) do
            local c=candidate(spec[1],spec[2],false)
            if c then table.insert(candidates,c) end
        end
        if #candidates==0 then return nil,"no_complete_probability_field" end
        -- Multiple explicit representations are allowed only when they
        -- describe the same distribution (e.g. Weight and Chance).
        local first=candidates[1]
        for i=2,#candidates do
            local other=candidates[i]
            for j,row in ipairs(first.outcomes) do
                if row.pet~=other.outcomes[j].pet or not close(row.chance,other.outcomes[j].chance) then
                    return nil,"ambiguous_probability_fields"
                end
            end
        end
        return first
    end
    local direct,reason=readMap(rarityData,nil)
    if direct then return direct end
    -- Screenshot-confirmed shape: one nested map of pet records and one
    -- numeric metadata field. Also accept the old Pets/Outcomes wrapper.
    -- Do not guess tiered distributions or ignore extra outcome maps.
    local wrapper,wrapperName,tableCount= nil,nil,0
    for k,v in pairs(rarityData) do
        if type(v)=="table" then
            wrapper=v;wrapperName=k;tableCount=tableCount+1
        elseif not totalNames[k] then
            return nil,"unrecognized_wrapper_metadata"
        end
    end
    if tableCount~=1 or type(wrapperName)~="string" or byName[wrapperName] then return nil,reason end
    local declared,ok=declaredTotal(rarityData)
    if not ok then return nil,"invalid_wrapper_total" end
    local decoded,why=readMap(wrapper,declared)
    if decoded then decoded.wrapper=wrapperName end
    return decoded,why
end

-- V3.32 image_registry_probe: metadata only; no image downloads or uploads.
local imageProbeWritten=false
local function imageRegistryProbe(list,eggs,data,registry)
    if imageProbeWritten then return end
    local function cleanName(n)
        return type(n)=="string" and #n>0 and #n<=100 and not n:find("[%c]")
    end
    local function wanted(k)
        local n=k:lower():gsub("[^a-z]","")
        return n:find("image",1,true) or n:find("icon",1,true) or n:find("thumbnail",1,true)
            or n:find("texture",1,true) or n:find("sprite",1,true) or n:find("asset",1,true)
            or n:find("render",1,true) or n:find("decal",1,true)
    end
    local function candidate(v)
        if type(v)=="number" and v==v and v>=1 and v<=1e16 and v%1==0 then
            return string.format("%.0f",v)
        end
        if type(v)~="string" or #v>250 then return nil end
        if v:match("^%d+$") or v:match("^rbxassetid://%d+$")
            or v:match("^rbxthumb://type=[%w]+&id=%d+&w=%d+&h=%d+$")
            or v:match("^rbxasset://[%w%._/%-]+$")
            or v:match("^https?://www%.roblox%.com/asset/%?id=%d+$")
            or v:match("^https?://assetdelivery%.roblox%.com/v1/asset/%?id=%d+$") then return v end
        return nil
    end
    local function inspectEntries(entries,priority)
        local names={}
        for name,entry in pairs(entries) do
            if cleanName(name) and type(entry)=="table" then table.insert(names,name) end
        end
        table.sort(names,function(a,b)
            local x,y=priority[a] or 100,priority[b] or 100
            if x~=y then return x<y end
            return a<b
        end)
        local result={entry_count=#names,inspected=0,entries_with_candidates=0,fields={},samples={}}
        for i=1,math.min(#names,1000) do
            local name=names[i]
            local fields,found,visited,seen={}, {}, {},0
            local function walk(t,prefix,depth,parentWanted)
                if depth>2 or visited[t] or seen>=160 then return end
                visited[t]=true
                local keys={}
                for k in pairs(t) do
                    if cleanName(k) then table.insert(keys,k) end
                end
                table.sort(keys)
                for _,k in ipairs(keys) do
                    if seen>=160 then break end
                    seen=seen+1
                    local v=t[k]
                    local path=prefix=="" and k or prefix.."."..k
                    local fieldWanted=wanted(k) or parentWanted
                    if i<=12 then table.insert(fields,{path=path,value_type=type(v)}) end
                    if fieldWanted then
                        local asset=candidate(v)
                        if asset and #found<16 then table.insert(found,{path=path,candidate=asset}) end
                    end
                    -- Avoid walking large ability/drop tables. Image-related tables
                    -- and small display metadata are sufficient for this probe.
                    if type(v)=="table" and depth<2 and (fieldWanted or k:lower():find("display",1,true) or k:lower():find("visual",1,true)) then
                        walk(v,path,depth+1,fieldWanted)
                    end
                end
            end
            walk(entries[name],"",0,false)
            result.inspected=result.inspected+1
            if #found>0 then
                result.entries_with_candidates=result.entries_with_candidates+1
                for _,f in ipairs(found) do
                    result.fields[f.path]=(result.fields[f.path] or 0)+1
                end
            end
            if i<=12 then table.insert(result.samples,{name=name,fields=fields,candidates=found}) end
        end
        return result
    end
    local function modules(root,label)
        local out={}
        if not root then return out end
        for _,child in ipairs(root:GetChildren()) do
            if #out>=60 then break end
            local n=child.Name
            if cleanName(n) and (label=="PetRegistry" or n:lower():find("gear",1,true) or n:lower():find("item",1,true) or n:lower():find("egg",1,true) or n:lower():find("icon",1,true) or n:lower():find("image",1,true)) then
                table.insert(out,{name=n,class=child.ClassName})
            end
        end
        return out
    end
    local report={version=1,game_version=tonumber(game.PlaceVersion) or 0,
        note="Candidate metadata only; numeric values are not verified thumbnails.",
        pets=inspectEntries(list,{["Bald Eagle"]=1,["Glacier Turtle"]=2,["Christmas Kitsune"]=3,["Peryton"]=4,["Seal"]=5,["Dog"]=6,["Mimic Octopus"]=7}),
        eggs=inspectEntries(eggs,{["Common Egg"]=1,["Anti Bee Egg"]=2,["Bug Egg"]=3,["Legendary Egg"]=4}),
        pet_registry_children=modules(registry,"PetRegistry"),data_module_candidates=modules(data,"Data")}
    safeMakeFolder(Config.WriteFolder)
    imageProbeWritten=safeWrite(Config.WriteFile..".image_catalog_schema.json",HttpService:JSONEncode(report))==true
end

local function collectRegistry()
    if tonumber(game.PlaceId) ~= 126884695634066 then return false end
    local data = ReplicatedStorage:FindFirstChild("Data")
    local registry = data and data:FindFirstChild("PetRegistry")
    if not registry then return false end
    local function readModule(name)
        local module = registry:FindFirstChild(name)
        if not module or not module:IsA("ModuleScript") then return nil end
        local ok, value = pcall(require, module)
        return ok and type(value) == "table" and value or nil
    end
    local list = readModule("PetList")
    local eggs = readModule("PetEggs")
    local mutations = readModule("PetMutationRegistry")
    if not list or not eggs or not mutations or type(mutations.PetMutationToEnum) ~= "table" then return false end
    -- Isolate diagnostic failures from the working odds and inventory readers.
    pcall(imageRegistryProbe,list,eggs,data,registry)
    local allowed = {Common=true, Uncommon=true, Rare=true, Legendary=true, Mythical=true, Divine=true, Prismatic=true}
    local pets, byName, eggNames, mutationNames = {}, {}, {}, {}
    -- V3.33 icon_catalogue_sync: use the screenshot-confirmed Icon field only.
    local icons, iconCount = {pets={},eggs={}}, 0
    local function captureIcon(target,name,value)
        if type(value)~="string" then return end
        local id=value:match("^rbxassetid://(%d+)$")
        if id and #id<=15 and id:match("^[1-9]") then target[name]=id;iconCount=iconCount+1 end
    end
    local total, mapped = 0, 0
    local function valid(name)
        return type(name) == "string" and #name >= 2 and #name <= 100 and not name:find("[%c]")
    end
    for name, entry in pairs(list) do
        total += 1
        if valid(name) and type(entry) == "table" and allowed[entry.Rarity] then
            local row = {name=name, rarity=entry.Rarity, eggs={}}
            captureIcon(icons.pets,name,entry.Icon)
            table.insert(pets, row)
            byName[name] = row
            registryKnownPets[name]=true
        end
    end
    -- Only use exact known pet names present inside the confirmed egg RarityData.
    -- Do not infer percentages, unavailable eggs, or unconfirmed relationships.
    for eggName, egg in pairs(eggs) do
        if valid(eggName) and type(egg) == "table" and type(egg.RarityData) == "table" then
            table.insert(eggNames, eggName)
            captureIcon(icons.eggs,eggName,egg.Icon)
            local found, visited, nodes = {}, {}, 0
            local function walk(item, depth)
                if depth > 6 or nodes >= 3000 then return end
                if type(item) == "string" then
                    if byName[item] then found[item] = true end
                elseif type(item) == "table" and not visited[item] then
                    visited[item] = true
                    for key, value in pairs(item) do
                        nodes += 1
                        if nodes > 3000 then break end
                        if byName[key] then found[key] = true end
                        walk(value, depth + 1)
                    end
                end
            end
            walk(egg.RarityData, 0)
            for name in pairs(found) do table.insert(byName[name].eggs, eggName) end
        end
    end

    -- Decode only complete distributions. An invalid egg cannot block other eggs.
    local odds, missing, schema = {}, {}, {}
    local priority={["Anti Bee Egg"]=1,["Common Egg"]=2,["Rare Egg"]=3,["Legendary Egg"]=4,["Bug Egg"]=5}
    table.sort(eggNames,function(a,b)
        local x,y=priority[a] or 100,priority[b] or 100
        if x~=y then return x<y end
        return a<b
    end)
    local function diagnosticShape(t,depth,budget,visited)
        local out={}
        if type(t)~="table" or depth>3 or visited[t] then return out end
        visited[t]=true
        local keys={}
        for k in pairs(t) do
            if type(k)=="string" and #k<=100 and not k:find("[%c]") then table.insert(keys,k)
            elseif type(k)=="number" and k>=1 and k<=100 and k%1==0 then table.insert(keys,k) end
        end
        table.sort(keys,function(a,b)return tostring(a)<tostring(b) end)
        for _,k in ipairs(keys) do
            if budget.n>=300 then break end
            budget.n=budget.n+1
            local v=t[k]
            local row={key=tostring(k),value_type=type(v)}
            -- These are static game-registry fields only: record finite
            -- numeric metadata and known pet key names, never account state.
            if type(v)=="number" and v==v and math.abs(v)<=1e12 then row.number=v
            elseif type(v)=="table" and depth<3 then row.fields=diagnosticShape(v,depth+1,budget,visited) end
            table.insert(out,row)
        end
        return out
    end
    for _, eggName in ipairs(eggNames) do
        if eggName ~= "Fake Egg" then
            local rarityData=eggs[eggName].RarityData
            local expected={}
            for _,pet in ipairs(pets) do
                for _,source in ipairs(pet.eggs) do if source==eggName then expected[pet.name]=true;break end end
            end
            local decoded,why=decodeEggOdds(rarityData,byName,expected)
            if decoded then
                table.insert(odds,{egg=eggName,outcomes=decoded.outcomes,field=decoded.field})
            else
                table.insert(missing,eggName)
                if #schema<30 then
                    table.insert(schema,{egg=eggName,reason=why or "unknown",fields=diagnosticShape(rarityData,0,{n=0},{})})
                end
            end
        end
    end
    table.sort(odds,function(a,b)return a.egg<b.egg end)
    table.sort(missing)
    local oddsSnapshot={version=1,game_version=tonumber(game.PlaceVersion) or 0,eggs=odds,unavailable=missing}
    local oddsOk=safeWrite(Config.WriteFile..".egg_odds.json",HttpService:JSONEncode(oddsSnapshot))
    eggOddsReady=oddsOk and #odds>0
    -- An empty report is not ready and should not replace a useful catalogue.
    webApiOddsSnapshot=#odds>0 and oddsSnapshot or nil
    safeWrite(Config.WriteFile..".egg_odds_schema.json",HttpService:JSONEncode({version=2,game_version=tonumber(game.PlaceVersion) or 0,decoded_count=#odds,unavailable_count=#missing,unavailable=schema}))
    for name, code in pairs(mutations.PetMutationToEnum) do
        if valid(name) and type(code) == "string" then table.insert(mutationNames, name);registryMutationNames[code]=name end
    end
    if #pets < 100 or #eggNames == 0 or #mutationNames == 0 then return false end
    for _, row in ipairs(pets) do
        table.sort(row.eggs)
        if #row.eggs > 0 then mapped += 1 end
    end
    table.sort(pets, function(a,b) return a.name < b.name end)
    table.sort(eggNames)
    table.sort(mutationNames)
    local version = tonumber(game.PlaceVersion) or 0
    local snapshot = {version=2, game_version=version, pets=pets, eggs=eggNames,
        mutations=mutationNames, total_pet_entries=total, mapped_pets=mapped,icons=icons,icon_count=iconCount}
    webApiRegistrySnapshot=snapshot
    safeMakeFolder(Config.WriteFolder)
    local ok = safeWrite(Config.WriteFile .. ".pet_registry.json", HttpService:JSONEncode(snapshot))
    if ok then registryReady, registryVersion = true, version end
    return ok or webApiRegistrySnapshot~=nil
end


-- ===== INVENTORY SNAPSHOT V3.23 =====
-- Own local account only. No raw data, IDs of individual pets, secrets or configs.
local inventorySnapshotTs = 0
local inventoryCollectStatus = "starting"
local function invName(v)
    if type(v) ~= "string" or #v < 1 or #v > 100 or v:find("[%c]") then return nil end
    return v
end
local function invNum(v, max, integer)
    if type(v) ~= "number" or v ~= v or v < 0 or v > max or (integer and v % 1 ~= 0) then return nil end
    return v
end
local function invTable(...)
    for i=1,select("#",...) do
        local v=select(i,...)
        if type(v)=="table" then return v end
    end
end
local function invField(entry, fields)
    if type(entry)~="table" then return nil end
    for _, field in ipairs(fields) do
        if entry[field]~=nil then return entry[field] end
        for _, container in ipairs({"PetData","Data","Properties","Info"}) do
            if type(entry[container])=="table" and entry[container][field]~=nil then
                return entry[container][field]
            end
        end
    end
end
local function invUnwrap(t)
    if type(t)~="table" then return nil end
    return invTable(t.Data,t.Inventory,t.Items,t)
end
local function invOwnPets(data)
    local pd=type(data.PetsData)=="table" and data.PetsData or {}
    local petInv=type(pd.PetInventory)=="table" and pd.PetInventory or {}
    local raw=invTable(petInv.Data,petInv.PetData,petInv.Inventory)
    if not raw then return nil end
    local rows={}
    local active=invTable(pd.EquippedPets,pd.ActivePets)
    local activeIDs,activeRecognized={},false
    if active then
        activeRecognized=true
        for k,v in pairs(active) do
            local id
            if type(k)=="string" and raw[k]~=nil and v==true then id=k
            elseif type(v)=="string" and raw[v]~=nil then id=v
            elseif type(v)=="table" then
                local u=v.UUID or v.PetUUID or v.Uuid
                if type(u)=="string" and raw[u]~=nil then id=u end
            end
            if not id then activeRecognized=false;break end
            activeIDs[id]=true
        end
    end
    for id, entry in pairs(raw) do
        if entry~=false then
            if #rows>=5000 or type(entry)~="table" then return nil end
            local species=invName(invField(entry,{"PetType","Species"}))
            local fallback=invName(invField(entry,{"PetName","Name","Type"}))
            if not species and fallback and registryKnownPets[fallback] then species=fallback end
            if not species then return nil end
            local rawWeight=invNum(invField(entry,{"BaseWeight","BaseWeightKg","BaseWeightKG","BaseWeight_kg","BaseWeightInKg"}),1000000,false)
            local mutation=invName(invField(entry,{"MutationType","Mutation"}))
            -- Some editions use an enum; only map it through the registry when known.
            if mutation and registryMutationNames and registryMutationNames[mutation] then mutation=registryMutationNames[mutation] end
            local equipped=invField(entry,{"IsEquipped","Equipped","IsActive"})
            local favorite=invField(entry,{"IsFavorite","Favorite","Favorited"})
            local row={pet=species,age=invNum(invField(entry,{"Level","Age","PetAge"}),100000,true),
                kg=rawWeight and math.floor(rawWeight*110+1e-7)/100 or nil,mutation=mutation,
                source_egg=invName(invField(entry,{"HatchedFrom","EggType","SourceEgg"}))}
            if type(equipped)=="boolean" then row.equipped=equipped elseif activeRecognized then row.equipped=activeIDs[id]==true end
            if type(favorite)=="boolean" then row.favorite=favorite end
            table.insert(rows,row)
        end
    end
    return rows
end
local function invQuantity(v)
    if type(v)=="number" then return invNum(v,1000000000000,true) end
    if type(v)~="table" then return nil end
    return invNum(tonumber(v.Quantity or v.quantity or v.Amount or v.amount or v.Count or v.count or v.Stack or v.Uses or v.StackAmount),1000000000000,true)
end
local function invStacks(raw,kind)
    if type(raw)~="table" then return nil end
    local out={}
    for key,value in pairs(raw) do
        local name,amount
        if type(value)=="table" then
            if kind=="eggs" then name=normalizeEggCatalogName(value.EggName or value.EggType or value.PetEggName or value.ItemName or value.Name or value.Type or value.eggName or value.eggType or value.name)
            else name=invName(value.GearName or value.GearType or value.ItemName or value.Name or value.gearName or value.name) end
            amount=invQuantity(value)
            if name and amount==nil then amount=1 end
        end
        if not name and type(key)=="string" then
            if kind=="eggs" then name=normalizeEggCatalogName(key)
            elseif type(value)=="number" or (type(value)=="table" and invQuantity(value)~=nil) then name=invName(key) end
            amount=invQuantity(value)
        end
        if not name or amount==nil then return nil end
        if kind=="eggs" and not normalizeEggCatalogName(name) then return nil end
        if amount>0 then out[name]=(out[name] or 0)+amount end
    end
    return out
end
local function invCurrency(data)
    local out={}
    local function add(key,v)
        if type(key)~="string" or not key:match("^[%a][%w _-]*$") or #key>80 then return end
        local low=lower(key)
        if not (low=="sheckles" or low=="tokens" or low=="chi" or low=="fairypoints" or low:find("coin",1,true) or low:find("token",1,true) or low:find("currency",1,true) or low:find("points",1,true)) then return end
        if type(v)=="table" then v=v.Balance or v.Amount or v.Value or v.Count end
        local n=invNum(v,1e100,false)
        if n~=nil and out[key]==nil then out[key]=n end
    end
    for _,key in ipairs({"Sheckles","Tokens","Chi","FairyPoints","GardenCoins"}) do add(key,data[key]) end
    for _,root in ipairs({"CurrencyData","Currencies","EventCurrencies","SpecialCurrency","Wallet","GardenCoinData"}) do
        local t=data[root]
        if type(t)=="table" then for k,v in pairs(t) do add(k,v) end end
    end
    for k,v in pairs(data) do if type(v)=="number" then add(k,v) end end
    if next(out)==nil then return nil end
    return out
end
-- ===== NOMO WEB API V3.24 =====
-- Restricted uploader; only an account-specific upload token is accepted.
local webApiAckStamp, webApiOrigin, webApiRegistryVersion, webApiOddsVersion = 0, "", nil, nil
local webApiStatus, webApiNextTry, webApiFailures = "not_configured", 0, 0
local webApiLastSig, webApiPreviousTs, webApiIdentity = nil, nil, nil
local webApiCatalogueChecked, webApiCatalogueCheckAt = nil, 0
local webApiAutoSession, webApiAutoIdentity, webApiAutoNext, webApiAutoGardenChecked = nil, nil, 0, false
local function webApiReadConfig(filename)
    if type(readfile)~="function" then return nil end
    local ok,raw=pcall(readfile,Config.WriteFolder.."/"..filename)
    if not ok or type(raw)~="string" or #raw>8192 then return nil end
    local decoded,value=pcall(function()return HttpService:JSONDecode(raw)end)
    return decoded and type(value)=="table" and value or nil
end
local function webApiHostValid(host)
    return type(host)=="string" and #host<=200 and host:match("^https://[%w%.%-]+$") and host:find("%.")
end
local function webApiManualConfig(cfg)
    local uid=tostring(LocalPlayer.UserId)
    if type(cfg)~="table" or cfg.enabled==false or cfg.version~=1 or tostring(cfg.uid)~=uid then return nil end
    if not webApiHostValid(cfg.origin) or type(cfg.key)~="string" or #cfg.key~=72 or not cfg.key:match("^nomo_up_[0-9a-f]+$") then return nil end
    return {origin=cfg.origin,key=cfg.key,uid=uid,catalogue=cfg.catalogue==true,automatic=cfg.automatic==true}
end
local function webApiRequest(cfg,route,body)
    local http
    if type(request)=="function" then http=request
    elseif type(http_request)=="function" then http=http_request
    elseif type(syn)=="table" and type(syn.request)=="function" then http=syn.request
    end
    -- Use namespaced executor adapters without making the upload key a query parameter.
    if not http then
        local env=getgenv()
        if type(env.http)=="table" and type(env.http.request)=="function" then http=env.http.request
        elseif type(env.fluxus)=="table" and type(env.fluxus.request)=="function" then http=env.fluxus.request end
    end
    if not http then return nil,"request_unavailable" end
    local encoded=HttpService:JSONEncode(body)
    if #encoded>1000000 then return nil,"payload_too_large" end
    local ok,result=pcall(http,{Url=cfg.origin..route,Method="POST",Headers={
        ["Content-Type"]="application/json",[route=="/web-api/enroll" and "X-Nomo-Enroll-Key" or "X-Nomo-Upload-Key"]=cfg.key},Body=encoded,Redirect=false})
    if not ok or type(result)~="table" then return nil,"network_error" end
    local code=tonumber(result.StatusCode or result.Status) or 0
    local raw=result.Body or result.body
    if type(raw)~="string" or #raw>100000 then return nil,"http_"..tostring(code) end
    local parsed,value=pcall(function()return HttpService:JSONDecode(raw)end)
    if not parsed or type(value)~="table" then return nil,"http_"..tostring(code) end
    if code<200 or code>=300 or value.ok~=true then
        local err=type(value.error)=="string" and value.error:match("^[%w_%-]+$") and value.error or "http_"..tostring(code)
        return nil,err,tonumber(value.retry_after)
    end
    return value
end
local function webApiConfig()
    local uid=tostring(LocalPlayer.UserId)
    -- Paste-only setup: private global override or the key at the top of this file.
    -- All accounts use the same enrollment key; the Worker issues scoped tokens silently.
    local pasted=getgenv().NOMO_WEB_API_KEY
    if type(pasted)~="string" or pasted=="" then pasted=NOMO_WEB_API_KEY end
    local cfg
    if type(pasted)=="string" and pasted~="" then
        cfg={version=2,enabled=true,origin=getgenv().NOMO_WEB_API_WORKER or NOMO_WEB_API_WORKER,enrollment_key=pasted}
    else
        -- Backward compatibility only; no JSON setup is required in paste mode.
        if type(Config.WebAPI)=="table" then return webApiManualConfig(Config.WebAPI),"invalid_manual_config" end
        local manual=webApiReadConfig("web_api_"..uid..".json")
        if manual then return webApiManualConfig(manual),"invalid_manual_config" end
        cfg=Config.WebAPIAuto
        if type(cfg)~="table" then cfg=webApiReadConfig("web_api_auto.json") end
    end
    if not cfg then return nil,"not_configured" end
    if cfg.enabled==false or cfg.version~=2 or not webApiHostValid(cfg.origin)
        or type(cfg.enrollment_key)~="string" or #cfg.enrollment_key~=76
        or not cfg.enrollment_key:match("^nomo_enroll_[0-9a-f]+$") then return nil,"invalid_auto_config" end
    local identity=cfg.origin.."|"..cfg.enrollment_key
    if identity~=webApiAutoIdentity then
        webApiAutoIdentity=identity;webApiAutoSession=nil;webApiAutoNext=0;webApiAutoGardenChecked=false
    end
    if not webApiAutoSession then
        local cached=webApiManualConfig(webApiReadConfig("web_api_auto_"..uid..".json"))
        if cached and cached.origin==cfg.origin and cached.automatic then webApiAutoSession=cached end
    end
    -- A Trade World enrolment may later enter Garden and become the publisher.
    -- One check per Garden session; cache the account token for all normal reports.
    local gardenCheck=game.PlaceId==126884695634066 and not webApiAutoGardenChecked
    if webApiAutoSession and (not gardenCheck or os.time()<webApiAutoNext) then return webApiAutoSession end
    if os.time()<webApiAutoNext then return nil,webApiStatus end
    local res,err,retry=webApiRequest({origin=cfg.origin,key=cfg.enrollment_key},"/web-api/enroll",{
        version=1,uid=uid,username=LocalPlayer.Name,place_id=tostring(game.PlaceId)})
    if not res then
        webApiAutoNext=os.time()+math.max(300,math.min(3600,tonumber(retry) or 900))
        -- A previously enrolled credential can continue reporting. A revoked key
        -- remains rejected by the report endpoint; enrollment cannot resurrect it.
        if webApiAutoSession then return webApiAutoSession end
        return nil,err or "enroll_failed"
    end
    local raw={version=1,enabled=true,uid=uid,origin=cfg.origin,key=res.key,catalogue=res.catalogue==true,automatic=true}
    local linked=webApiManualConfig(raw)
    if res.uid~=uid or not linked then return nil,"invalid_enroll_ack" end
    webApiAutoSession=linked;webApiAutoGardenChecked=game.PlaceId==126884695634066;webApiAutoNext=0
    safeMakeFolder(Config.WriteFolder)
    safeWrite(Config.WriteFolder.."/web_api_auto_"..uid..".json",HttpService:JSONEncode(raw))
    return linked
end
local function webApiCanonical(v)
    if type(v)~="table" then return HttpService:JSONEncode(v) end
    local keys={}
    for k in pairs(v) do table.insert(keys,k) end
    table.sort(keys,function(a,b)return tostring(a)<tostring(b) end)
    local out={}
    for _,k in ipairs(keys) do table.insert(out,HttpService:JSONEncode(tostring(k))..":"..webApiCanonical(v[k])) end
    return "{"..table.concat(out,",").."}"
end
local function webApiSignature(snapshot)
    local rows={}
    if type(snapshot.pets)=="table" then
        for _,r in ipairs(snapshot.pets) do table.insert(rows,webApiCanonical(r)) end
        table.sort(rows)
    end
    return webApiCanonical({username=snapshot.username,place_id=snapshot.place_id,pets_known=snapshot.pets~=nil,
        pets=rows,eggs=snapshot.eggs,gear=snapshot.gear,currency=snapshot.currency})
end
local function webApiMeta()
    local r,o=webApiRegistrySnapshot,webApiOddsSnapshot
    if not r then return nil end
    return {game_version=r.game_version,pet_count=#r.pets,mapped_count=r.mapped_pets,egg_count=#r.eggs,
        mutation_count=#r.mutations,icon_count=r.icon_count or 0,odds_count=o and o.game_version==r.game_version and #o.eggs or nil}
end
local function webApiUpload(snapshot)
    local cfg,configError=webApiConfig()
    if not cfg then webApiStatus=configError or "not_configured";webApiOrigin="";return end
    local identity=cfg.origin.."|"..cfg.key
    if identity~=webApiIdentity then
        webApiIdentity=identity;webApiLastSig=nil;webApiPreviousTs=nil;webApiNextTry=0;webApiFailures=0
        webApiCatalogueChecked=nil;webApiCatalogueCheckAt=0;webApiAckStamp=0;webApiRegistryVersion=nil;webApiOddsVersion=nil
    end
    webApiOrigin=cfg.origin
    if os.time()<webApiNextTry then return end
    local sig=webApiSignature(snapshot)
    local body={version=1,uid=cfg.uid}
    if sig==webApiLastSig and webApiPreviousTs then body.previous_ts=webApiPreviousTs else body.inventory=snapshot end
    local meta=(cfg.catalogue or cfg.automatic) and webApiMeta() or nil
    local metaKey=meta and webApiCanonical(meta) or nil
    if meta and (metaKey~=webApiCatalogueChecked or os.time()-webApiCatalogueCheckAt>=21600) then body.catalogue_meta=meta end
    local result,err,retry=webApiRequest(cfg,"/web-api/report",body)
    if not result then
        if err=="need_snapshot" then webApiLastSig=nil;webApiPreviousTs=nil end
        webApiFailures=math.min(webApiFailures+1,5)
        webApiNextTry=os.time()+math.max(math.min(tonumber(retry) or 0,3600),math.min(300*2^(webApiFailures-1),3600))
        if err=="unauthorized" or err=="account_mismatch" then webApiNextTry=os.time()+3600 end
        webApiStatus=err or "report_failed";return
    end
    if type(result.accepted_ts)~="number" then webApiStatus="invalid_ack";return end
    webApiAckStamp=snapshot.ts;webApiPreviousTs=result.accepted_ts;webApiLastSig=sig
    webApiFailures=0;webApiNextTry=0;webApiStatus="synced"
    local needs=result.catalogue_needed
    if cfg.automatic and type(result.catalogue_scope)=="boolean" then
        cfg.catalogue=result.catalogue_scope
        if meta and not cfg.catalogue then webApiCatalogueChecked=metaKey;webApiCatalogueCheckAt=os.time()
        elseif cfg.catalogue and type(needs)~="table" then webApiCatalogueChecked=nil end
    end
    if meta and type(needs)=="table" then
        local publish={version=1,uid=cfg.uid}
        if needs.registry then publish.registry=webApiRegistrySnapshot else webApiRegistryVersion=meta.game_version end
        if needs.odds then publish.odds=webApiOddsSnapshot elseif meta.odds_count~=nil then webApiOddsVersion=meta.game_version end
        if publish.registry or publish.odds then
            local ack,why=webApiRequest(cfg,"/web-api/catalogue",publish)
            if ack then
                if ack.registry then webApiRegistryVersion=meta.game_version end
                if ack.odds then webApiOddsVersion=meta.game_version end
                webApiCatalogueChecked=metaKey;webApiCatalogueCheckAt=os.time()
            else webApiStatus="catalogue_"..tostring(why or "failed") end
        else webApiCatalogueChecked=metaKey;webApiCatalogueCheckAt=os.time() end
    end
end
getgenv().NOMO_WEB_API_LINK=function(key,origin)
    if type(key)~="string" or #key~=76 or not key:match("^nomo_enroll_[0-9a-f]+$") then return false,"invalid_api_key" end
    if origin~=nil and not webApiHostValid(origin) then return false,"invalid_worker_origin" end
    getgenv().NOMO_WEB_API_KEY=key
    if origin then getgenv().NOMO_WEB_API_WORKER=origin end
    webApiStatus="link_pending"
    -- Next regular inventory scan links automatically; no parallel uploads.
    return true,"Will link on the next inventory scan"
end
getgenv().NOMO_WEB_API_STATUS=function()
    local status={status=webApiStatus,origin=webApiOrigin,uid=tostring(LocalPlayer.UserId),
        last_ack_ts=webApiAckStamp,next_retry_ts=webApiNextTry,registry_version=webApiRegistryVersion,odds_version=webApiOddsVersion}
    print("[NOMO WEB API] "..HttpService:JSONEncode(status))
    return status
end
-- ===== END NOMO WEB API =====

-- Local-only, bounded schema diagnostic; no item IDs, player data values,
-- request headers or credentials. No additional Worker requests.
Config.EggSchemaLastWrite = nil
local function writeEggInventorySchema(data)
    if Config.EggSchemaLastWrite and os.clock()-Config.EggSchemaLastWrite < 300 then return end
    Config.EggSchemaLastWrite = os.clock()
    local function fields(t)
        local out = {}
        if type(t) ~= "table" then return out end
        local n = 0
        for k,v in pairs(t) do
            if type(k) == "string" and #k <= 48 and k:match("^[A-Za-z][A-Za-z_]*$")
                and not nameHasAny(k, {"secret","cookie","password","token","key","auth","session","user","email"}) then
                out[k] = type(v)
                n = n+1
                if n >= 80 then break end
            end
        end
        return out
    end
    local function describe(t)
        local result = {kind=type(t), fields=fields(t), samples={}, rows=0}
        local seen = {}
        if type(t) ~= "table" then return result end
        for _,row in pairs(t) do
            result.rows = result.rows+1
            if type(row) == "table" then
                local kind = tostring(row.ItemType or row.Type or "")
                -- Only game category labels, not raw item contents.
                local safeKind = kind:match("^[A-Za-z_]+$") and #kind<=24 and kind or "other"
                if safeKind == "" then safeKind = "untyped" end
                local rowFields=fields(row)
                local itemFields=fields(row.ItemData)
                local parts={}
                for key in pairs(rowFields) do table.insert(parts,key) end
                for key in pairs(itemFields) do table.insert(parts,"ItemData."..key) end
                table.sort(parts)
                local signature=safeKind..":"..table.concat(parts,",")
                if not seen[signature] and #result.samples < 16 then
                    seen[signature]=true
                    table.insert(result.samples,{item_type=safeKind,fields=rowFields,item_data=itemFields,data=fields(row.Data)})
                end
            end
        end
        return result
    end
    local inv=type(data.InventoryData)=="table" and data.InventoryData or {}
    local pd=type(data.PetsData)=="table" and data.PetsData or {}
    local report={counter=Config.Version,place_id=tostring(game.PlaceId),root_fields=fields(data),pets_data_fields=fields(pd),
        inventory=describe(data.InventoryData),inventory_items=describe(inv.Items),inventory_data=describe(inv.Data),
        egg_roots={}}
    for _,field in ipairs({"PetEggInventory","EggInventory","PetEggs","Eggs","EggsData","EggData"}) do
        for index,root in ipairs({data,pd,inv}) do
            if root[field]~=nil then report.egg_roots[tostring(index).."."..field]=describe(root[field]) end
        end
    end
    safeWrite(Config.WriteFile..".egg_inventory_schema.json",HttpService:JSONEncode(report))
end

local function collectOwnInventory()
    if game.PlaceId~=126884695634066 and game.PlaceId~=129954712878723 then inventoryCollectStatus="wrong_place";return false end
    local signal=gameSessionSignal()
    -- Current connection/session evidence is authoritative. A service message may
    -- be left over from an earlier event and must not suppress all inventory.
    if signal=="no_game" or signal=="loading" then inventoryCollectStatus=signal;return false end
    local data=getLiveData()
    if type(data)~="table" then inventoryCollectStatus="data_unavailable";return false end
    local pd=type(data.PetsData)=="table" and data.PetsData or {}
    -- Each category is independent: a changed gear schema cannot block pets,
    -- egg odds, or any other readable category.
    local function readCategory(fn)
        local ok,value=pcall(fn)
        return ok and type(value)=="table" and value or nil
    end
    local pets=readCategory(function()return invOwnPets(data)end)
    local eggSource = "unknown"
    local eggs=readCategory(function()
        local counts, source = readOwnEggInventory(data)
        eggSource = source or "unknown"
        return counts
    end)
    if eggs==nil then pcall(writeEggInventorySchema,data) end
    local gear=readCategory(function()return invStacks(invUnwrap(invTable(data.GearInventory,type(data.GearData)=="table" and data.GearData.GearInventory or nil,type(data.InventoryData)=="table" and data.InventoryData.GearInventory or nil)),"gear")end)
    local currency=readCategory(function()return invCurrency(data)end)
    inventoryCollectStatus=("pets:%s eggs:%s gear:%s currency:%s"):format(pets and "ok" or "unknown",eggs and eggSource or "unknown",gear and "ok" or "unknown",currency and "ok" or "unknown")
    if pets==nil and eggs==nil and gear==nil and currency==nil then return false end
    local stamp=os.time()
    local snapshot={version=1,uid=tostring(LocalPlayer.UserId),username=LocalPlayer.Name,ts=stamp,place_id=tostring(game.PlaceId),
        weight_mode="age1_base",pets=pets,eggs=eggs,gear=gear,currency=currency}
    local ok=safeWrite(Config.WriteFile..".inventory.json",HttpService:JSONEncode(snapshot))
    if ok then inventorySnapshotTs=stamp else inventoryCollectStatus=inventoryCollectStatus.." file_error" end
    local sent=pcall(webApiUpload,snapshot)
    if not sent then webApiStatus="client_error" end
    return ok or webApiAckStamp==stamp
end
-- ===== END INVENTORY SNAPSHOT =====

local function buildState()
    local petCount, eggTotal, eggs = 0, 0, {}

    local okCount, a, b, c, details, ascensions, cooldown, funded, coins, coinSource, upgrades = pcall(function()
        return countPetsAndEggs()
    end)

    if okCount then
        petCount = tonumber(a) or 0
        eggTotal = tonumber(b) or 0
        eggs = type(c) == "table" and c or {}
        lastGoodPetCount = petCount
        lastGoodEggTotal = eggTotal
        lastGoodEggs = eggs
    else
        petCount = lastGoodPetCount
        eggTotal = lastGoodEggTotal
        eggs = lastGoodEggs
        if Config.Debug then
            warn("[NOMO PET COUNTER] countPetsAndEggs error:", tostring(a))
        end
    end

    local privateServerId, privateServerOwnerId, isPrivate, serverType = getServerInfo()

    local disconnected, disconnectTitle, disconnectText, disconnectCode, disconnectReason = false, "", "", "", ""
    local signalOk, signal = pcall(gameSessionSignal)
    local promptTexts = serviceTexts
    local okDetect, d, title, text, code, reason = pcall(function()
        if #promptTexts == 0 then return false end
        return detectDisconnectPopup(promptTexts)
    end)

    if okDetect then
        disconnected = d == true
        disconnectTitle = title or ""
        disconnectText = text or ""
        disconnectCode = code or ""
        disconnectReason = reason or ""
    else
        disconnectReason = "detect_error"
        if Config.Debug then
            warn("[NOMO PET COUNTER] detectDisconnectPopup error:", tostring(d))
        end
    end

    local loginChallenge, loginChallengeText, loginChallengeReason = false, "", ""
    local okChallenge, cActive, cText, cReason = pcall(function()
        if #promptTexts == 0 then return false end
        return detectLoginChallenge(promptTexts)
    end)
    if okChallenge then
        loginChallenge = cActive == true
        loginChallengeText = cText or ""
        loginChallengeReason = cReason or ""
    elseif Config.Debug then
        warn("[NOMO PET COUNTER] detectLoginChallenge error:", tostring(cActive))
    end

    WRITE_SEQ = WRITE_SEQ + 1

    return {
        counter_version = Config.Version,
        session_signal = signalOk and signal or "unknown",

        username = LocalPlayer.Name,
        user_id = tostring(LocalPlayer.UserId),
        display_name = LocalPlayer.DisplayName,

        pet_count = petCount,
        inventory_snapshot_ts = inventorySnapshotTs,
        inventory_collect_status = inventoryCollectStatus,
        inventory_shared_egg_reader = true,
        inventory_flat_egg_reader = true,
        nested_egg_odds_reader = true,
        normalized_egg_odds_reader = true,
        web_api_auto_link = true,
        web_api_paste_key = true,
        web_api_ack_ts = webApiAckStamp,
        web_api_origin = webApiOrigin,
        web_api_registry_version = webApiRegistryVersion,
        web_api_odds_version = webApiOddsVersion,
        web_api_status = webApiStatus,
        egg_odds_ready = eggOddsReady,
        egg_odds_count = webApiOddsSnapshot and #webApiOddsSnapshot.eggs or 0,
        egg_odds_game_version = webApiOddsSnapshot and webApiOddsSnapshot.game_version or nil,
        pet_registry_fast_start = true, -- V4.81.280 loader capability
        pet_registry_ready = registryReady,
        pet_registry_game_version = registryVersion,
        pet_catalog_schema = 1,
        pet_catalog = observedPetCatalog(), -- species observed in this session; not a full registry
        divine_counts = details,
        garden_coins = coins,
        garden_coin_source = coinSource,
        garden_upgrade_purchases = upgrades, -- V4.81.276
        total_rebirths = ascensions,
        ascension_cooldown = cooldown,
        garden_funded = funded,
        divine_known = details ~= nil,
        egg_total = eggTotal,
        eggs = eggs,
        egg_catalog = sortedEggCatalog(),
        egg_catalog_count = countTable(EGG_CATALOG),
        egg_catalog_source = EGG_CATALOG_SOURCE,
        egg_counts_include_zero = Config.IncludeZeroCountEggs == true,

        ts = now(),
        write_seq = WRITE_SEQ,
        script_uptime = os.time() - SCRIPT_START,
        counter_alive = true,
        place_id = tostring(game.PlaceId or ""),
        job_id = tostring(game.JobId or ""),

        private_server_id = privateServerId,
        private_server_owner_id = privateServerOwnerId,
        is_private_server = isPrivate,
        server_type = serverType,

        loading_screen_detected = LOADING_SKIP.detected,
        loading_screen_active = LOADING_SKIP.active,
        loading_screen_skipped = LOADING_SKIP.skipped,
        loading_screen_skip_attempts = LOADING_SKIP.attempts,
        loading_screen_last_action = LOADING_SKIP.last_action,
        loading_screen_last_action_ts = LOADING_SKIP.last_ts,

        disconnected = disconnected,
        disconnect_observed_ts = disconnected and now() or 0,
        disconnect_title = disconnectTitle,
        disconnect_text = disconnectText,
        disconnect_code = disconnectCode,
        disconnect_reason = disconnectReason,

        login_challenge = loginChallenge,
        login_challenge_text = loginChallengeText,
        login_challenge_reason = loginChallengeReason,
    }
end

local function writeStateTable(state)
    safeMakeFolder(Config.WriteFolder)

    local okEncode, encoded = pcall(function()
        return HttpService:JSONEncode(state)
    end)

    if not okEncode then
        return false, tostring(encoded)
    end

    local ok, err = safeWrite(Config.WriteFile, encoded)

    if Config.Verbose then
        if ok then
            print("[NOMO PET COUNTER] pets=" .. tostring(state.pet_count)
                .. " eggs=" .. tostring(state.egg_total)
                .. " disconnected=" .. tostring(state.disconnected)
                .. " reason=" .. tostring(state.disconnect_reason))
        else
            warn("[NOMO PET COUNTER] write failed:", err)
        end
    end

    return ok, err
end

local function writeState()
    local state = buildState()
    local ok, err = writeStateTable(state)
    return ok, err, state
end

getgenv().NOMO_COUNTER_STOP = function()
    Config.Enabled = false
    Config.Stop = true
    print("[NOMO PET COUNTER] stop requested")
end

getgenv().NOMO_COUNTER_FORCE_GENERIC_POPUP = function(enabled)
    Config.TreatGenericPopupAsDisconnect = enabled == true
    print("[NOMO PET COUNTER] TreatGenericPopupAsDisconnect =", Config.TreatGenericPopupAsDisconnect)
end

getgenv().NOMO_LOADING_SKIP_STATUS = function()
    local copy = {}
    for key, value in pairs(LOADING_SKIP) do
        copy[key] = value
    end
    print("[NOMO PET COUNTER] loading skip:", HttpService:JSONEncode(copy))
    return copy
end

--========================================================--
-- Main loop
--========================================================--

local lastWrite = 0
local lastDisconnected = nil
local lastLoginChallenge = nil
local lastPetCount = nil
local lastEggTotal = nil
local lastLoadingSignature = nil
local lastRegistryReady = nil

local function rejoinServer()
    pcall(writeState)

    task.spawn(function()
        local ok, err = pcall(function()
            if tostring(game.JobId or "") ~= "" then
                TeleportService:TeleportToPlaceInstance(game.PlaceId, game.JobId, LocalPlayer)
            else
                TeleportService:Teleport(game.PlaceId, LocalPlayer)
            end
        end)

        if not ok then
            warn("[NOMO PET COUNTER] rejoin failed:", tostring(err))
        end
    end)
end

getgenv().NOMO_COUNTER_REJOIN = rejoinServer

print("========================================")
print("[NOMO PET COUNTER] " .. tostring(Config.Version) .. "  (for NOMO REJOIN V4.04+)")
print("[NOMO PET COUNTER] account = " .. tostring(LocalPlayer.Name))
print("[NOMO PET COUNTER] writing -> " .. tostring(Config.WriteFile))
print("[NOMO PET COUNTER] ^ the harness must look for this SAME filename.")
print("[NOMO PET COUNTER] loading edge clicks = " .. tostring(Config.AutoSkipLoadingScreen)
    .. ", count=" .. tostring(Config.LoadingClickCount)
    .. ", first-after=" .. tostring(Config.LoadingClickDelay) .. "s"
    .. ", interval=" .. tostring(Config.LoadingClickInterval) .. "s"
    .. ", start-side=" .. tostring(Config.LoadingClickSide))
print("========================================")


-- Send fixed delayed edge clicks independently so state writing never waits for them.
task.spawn(runLoadingEdgeClicks)

-- Read catalogue once per Garden session, with bounded retries if still loading.
task.spawn(function()
    if tonumber(game.PlaceId) ~= 126884695634066 then return end
    -- Try immediately, then retry while the replicated modules are arriving.
    -- Never wait in the heartbeat or extend a rotation visit.
    for _, delay in ipairs({0, 2, 5, 15, 60, 60}) do
        if delay > 0 then task.wait(delay) end
        if not Config.Enabled or Config.Stop then return end
        local ok, ready = pcall(collectRegistry)
        if ok and ready then return end
    end
end)

-- Inventory runs outside the two-second heartbeat; retry only when data is missing.
task.spawn(function()
    task.wait(math.random(1,12))
    while Config.Enabled and not Config.Stop do
        local ok, ready=pcall(collectOwnInventory)
        if not ok then inventoryCollectStatus="collection_error" end
        task.wait(ok and ready and 300 or 30)
    end
end)

-- Write immediately once so age starts refreshing.
pcall(writeState)

task.spawn(function()
    while Config.Enabled and not Config.Stop do
        local loopOk, loopErr = pcall(function()
            local nowTime = now()
            local state = buildState()

            local shouldWrite = false

            -- Immediately advertise a completed catalogue on the next scan.
            if state.pet_registry_ready ~= lastRegistryReady then
                shouldWrite = true
                lastRegistryReady = state.pet_registry_ready
            end

            -- Write on disconnect state change (fast kick detection).
            if state.disconnected ~= lastDisconnected then
                shouldWrite = true
                lastDisconnected = state.disconnected
            end

            -- Write immediately when a high-confidence CAPTCHA signal changes.
            if state.login_challenge ~= lastLoginChallenge then
                shouldWrite = true
                lastLoginChallenge = state.login_challenge
            end

            -- Write immediately when loading-screen detection/skip status changes.
            local loadingSignature = table.concat({
                tostring(state.loading_screen_detected),
                tostring(state.loading_screen_active),
                tostring(state.loading_screen_skipped),
                tostring(state.loading_screen_skip_attempts),
                tostring(state.loading_screen_last_action),
            }, "|")
            if loadingSignature ~= lastLoadingSignature then
                shouldWrite = true
                lastLoadingSignature = loadingSignature
            end

            -- Write on pet/egg change (fast restock/market reaction).
            if state.pet_count ~= lastPetCount or state.egg_total ~= lastEggTotal then
                shouldWrite = true
                lastPetCount = state.pet_count
                lastEggTotal = state.egg_total
            end

            -- Heartbeat: always write at least every WriteEvery seconds so age
            -- keeps refreshing even when nothing changes.
            if nowTime - lastWrite >= Config.WriteEvery then
                shouldWrite = true
            end

            if shouldWrite then
                lastWrite = nowTime
                writeStateTable(state)
            end
        end)

        if not loopOk then
            warn("[NOMO PET COUNTER] main loop error:", tostring(loopErr))
        end

        task.wait(Config.ScanEvery)
    end

    Config.Enabled = false
    Config.Stop = true
    if errorConnection then errorConnection:Disconnect() end
    print("[NOMO PET COUNTER] stopped")
end)
