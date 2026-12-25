--!strict
-- MedusaFX (ModuleScript, istemcide kullanılır)
-- Her Medusa animasyonunu kendi özel efektiyle birlikte oynatır.
--
-- LocalScript'ten kullanım:
--   local MedusaFX = require(game.ReplicatedStorage.MedusaFX)
--   local medusa = MedusaFX.new(workspace.Medusa)
--   medusa:Play("Idle")
--   medusa:Play("PetrifyGaze", { target = dusmanModeli })  -- hedef geçici olarak taşa döner (görsel)
--   medusa:Play("Reveal")                                  -- roll sonucu
-- Tek seferlik animasyonlar bitince kendiliğinden Idle'a döner.

local Debris = game:GetService("Debris")
local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")

-- Animasyonları yayınladıktan sonra ID'leri buraya yaz
local ANIMATION_IDS: { [string]: string } = {
	Idle = "rbxassetid://0",
	Slither = "rbxassetid://0",
	PetrifyGaze = "rbxassetid://0",
	SnakeStrike = "rbxassetid://0",
	Reveal = "rbxassetid://0",
}
-- Animasyon süreleri (saniye); efekt zamanlaması bunlara göredir
local LENGTH: { [string]: number } = { Idle = 6, Slither = 4 / 3, PetrifyGaze = 106 / 30, SnakeStrike = 3, Reveal = 4 }
local LOOPED: { [string]: boolean } = { Idle = true, Slither = true }

local GREEN = Color3.fromRGB(125, 255, 60)
local YELLOW = Color3.fromRGB(235, 255, 90)
local PINK = Color3.fromRGB(255, 106, 230)
local GOLD = Color3.fromRGB(255, 212, 90)
local VIOLET = Color3.fromRGB(155, 107, 255)

local MedusaFX = {}
MedusaFX.__index = MedusaFX

local function snakeOrder(i: number): number
	return ((i - 1) * 5) % 14
end

function MedusaFX.new(model: Model)
	local self = setmetatable({}, MedusaFX)
	self.model = model
	self.root = (model.PrimaryPart or model:FindFirstChildWhichIsA("BasePart", true)) :: BasePart
	self.bones = {} :: { [string]: Bone }
	for _, item in model:GetDescendants() do
		if item:IsA("Bone") then
			self.bones[item.Name] = item
		end
	end
	local controller: any = model:FindFirstChildWhichIsA("AnimationController", true) or model:FindFirstChildWhichIsA("Humanoid", true)
	if not controller then
		controller = Instance.new("AnimationController")
		controller.Parent = model
	end
	local animator = controller:FindFirstChildOfClass("Animator") or Instance.new("Animator")
	animator.Parent = controller
	self.tracks = {} :: { [string]: AnimationTrack }
	for name, id in ANIMATION_IDS do
		if id ~= "rbxassetid://0" then
			local animation = Instance.new("Animation")
			animation.AnimationId = id
			local track = animator:LoadAnimation(animation)
			track.Looped = LOOPED[name] == true
			self.tracks[name] = track
		end
	end
	self.token = 0
	self.cleanup = {} :: { () -> () }
	self.current = ""
	return self
end

function MedusaFX._scale(self: any): number
	return self.model:GetScale()
end

function MedusaFX._position(self: any, boneName: string): Vector3
	local bone = self.bones[boneName]
	return if bone then bone.TransformedWorldCFrame.Position else self.root.Position
end

-- Kısa ömürlü görünmez parça üstünde parçacık patlaması
function MedusaFX._burst(self: any, position: Vector3, color: Color3, count: number, speed: number, life: number, gravity: number?)
	local s = self:_scale()
	local holder = Instance.new("Part")
	holder.Anchored, holder.CanCollide, holder.CanQuery, holder.CanTouch = true, false, false, false
	holder.Transparency, holder.Size, holder.Position = 1, Vector3.one * 0.2, position
	local emitter = Instance.new("ParticleEmitter")
	emitter.Texture = "rbxasset://textures/particles/sparkles_main.dds"
	emitter.Color = ColorSequence.new(color)
	emitter.LightEmission, emitter.Enabled = 1, false
	emitter.Lifetime = NumberRange.new(life * 0.6, life)
	emitter.Speed = NumberRange.new(speed * 0.4 * s, speed * s)
	emitter.SpreadAngle = Vector2.new(180, 180)
	emitter.Acceleration = Vector3.new(0, -(gravity or 0) * s, 0)
	emitter.Size = NumberSequence.new({ NumberSequenceKeypoint.new(0, 0.3 * s), NumberSequenceKeypoint.new(1, 0) })
	emitter.Parent = holder
	holder.Parent = workspace
	emitter:Emit(count)
	Debris:AddItem(holder, life + 0.5)
end

local function neon(shape: Enum.PartType, size: Vector3, color: Color3): Part
	local part = Instance.new("Part")
	part.Anchored, part.CanCollide, part.CanQuery, part.CanTouch, part.CastShadow = true, false, false, false, false
	part.Material, part.Shape, part.Size, part.Color = Enum.Material.Neon, shape, size, color
	return part
end

-- Yerde genişleyip kaybolan şok dalgası
function MedusaFX._ring(self: any, color: Color3, radius: number, duration: number)
	local s = self:_scale()
	local cf, size = self.model:GetBoundingBox()
	local ring = neon(Enum.PartType.Cylinder, Vector3.new(0.12 * s, 0.6 * s, 0.6 * s), color)
	ring.Transparency = 0.35
	ring.CFrame = CFrame.new(cf.Position - Vector3.new(0, size.Y / 2 - 0.1 * s, 0)) * CFrame.Angles(0, 0, math.pi / 2)
	ring.Parent = workspace
	TweenService:Create(ring, TweenInfo.new(duration, Enum.EasingStyle.Cubic, Enum.EasingDirection.Out), {
		Size = Vector3.new(0.05 * s, radius * 2 * s, radius * 2 * s),
		Transparency = 1,
	}):Play()
	Debris:AddItem(ring, duration + 0.1)
end

-- Her karede çalışan efekt; animasyon değişince kendiliğinden durur
function MedusaFX._loop(self: any, step: (dt: number) -> ())
	local connection = RunService.Heartbeat:Connect(step)
	table.insert(self.cleanup, function()
		connection:Disconnect()
	end)
end

function MedusaFX._at(self: any, token: number, delayTime: number, action: () -> ())
	task.delay(delayTime, function()
		if self.token == token and self.model.Parent then
			action()
		end
	end)
end

function MedusaFX._light(self: any, color: Color3, brightness: number, fadeTime: number)
	local bone = self.bones["FX_Gem"]
	if not bone then
		return
	end
	local light = Instance.new("PointLight")
	light.Color, light.Brightness, light.Range = color, brightness, 14 * self:_scale()
	light.Parent = bone
	TweenService:Create(light, TweenInfo.new(fadeTime), { Brightness = 0 }):Play()
	Debris:AddItem(light, fadeTime + 0.1)
end

-- Hedefi yalnızca görsel olarak taşa çevirir, sonra eski hâline döndürür
local function petrify(target: Model, duration: number)
	if target:GetAttribute("MedusaPetrified") then
		return
	end
	target:SetAttribute("MedusaPetrified", true)
	local saved: { [BasePart]: { material: Enum.Material, color: Color3 } } = {}
	for _, part in target:GetDescendants() do
		if part:IsA("BasePart") then
			saved[part] = { material = part.Material, color = part.Color }
			part.Material = Enum.Material.Slate
			TweenService:Create(part, TweenInfo.new(0.6), { Color = Color3.fromRGB(135, 135, 142) }):Play()
		end
	end
	task.delay(duration, function()
		for part, old in saved do
			if part.Parent then
				part.Material, part.Color = old.material, old.color
			end
		end
		target:SetAttribute("MedusaPetrified", nil)
	end)
end

local EFFECTS: { [string]: (self: any, token: number, options: any) -> () } = {}

-- Yılan Uyanışı: tıslayan her yılanın ağzından zehir buğusu, göğüs taşı nabız gibi atar
function EFFECTS.Idle(self, token, _options)
	for i = 1, 14 do
		self:_at(token, snakeOrder(i) / 14 * LENGTH.Idle, function()
			self:_burst(self:_position(string.format("Snake%02d_Jaw", i)), GREEN, 8, 1.4, 0.9)
		end)
	end
	for beat = 0, 2 do
		self:_at(token, beat * 2, function()
			self:_light(PINK, 1.6, 1.8)
		end)
	end
end

-- Zehirli Sürünüş: kuyruğun geçtiği yerde yeşil/mor zehir izi
function EFFECTS.Slither(self, _token, _options)
	local waited = 0
	self:_loop(function(dt)
		waited += dt
		if waited >= 0.09 then
			waited = 0
			local color = if math.random() < 0.75 then GREEN else VIOLET
			self:_burst(self:_position(string.format("Tail%02d", math.random(4, 18))), color, 3, 0.8, 1.3)
		end
	end)
end

-- Taşlaştıran Bakış: gözlerde güç toplanır, ışın çıkar, hedef taşa döner
function EFFECTS.PetrifyGaze(self, token, options)
	for k = 0, 4 do
		self:_at(token, 0.2 + k * 0.18, function()
			self:_burst(self:_position("FX_Eyes"), YELLOW, 5, 1, 0.4)
		end)
	end
	self:_at(token, 1.22, function()
		local s = self:_scale()
		local beam = neon(Enum.PartType.Block, Vector3.new(0.2, 0.2, 1) * s, YELLOW)
		beam.Transparency = 0.25
		beam.Parent = workspace
		table.insert(self.cleanup, function()
			beam:Destroy()
		end)
		local target: Model? = options.target
		self:_loop(function()
			if not beam.Parent then
				return
			end
			local from = self:_position("FX_Eyes")
			local to = if target and target.Parent then target:GetPivot().Position else from + self:Forward() * 14 * s
			local length = math.max((to - from).Magnitude, 0.1)
			local width = (0.16 + math.random() * 0.1) * s
			beam.Size = Vector3.new(width, width, length)
			beam.CFrame = CFrame.lookAt(from:Lerp(to, 0.5), to)
		end)
		self:_at(token, 1.5, function()
			beam:Destroy()
		end)
		self:_burst(self:_position("FX_Eyes"), YELLOW, 40, 5, 0.7)
		self:_light(YELLOW, 5, 1.6)
		self:_ring(YELLOW, 7, 0.9)
		if target then
			petrify(target, options.petrifyTime or 3)
		end
	end)
	self:_at(token, 1.6, function()
		self:_ring(Color3.fromRGB(185, 185, 200), 7, 0.9)
	end)
end

-- Yılan Saldırısı: 14 yılan sırayla ileri zehir topu tükürür
function EFFECTS.SnakeStrike(self, token, _options)
	for i = 1, 14 do
		self:_at(token, 0.45 + snakeOrder(i) * 0.125, function()
			local s = self:_scale()
			local from = self:_position(string.format("Snake%02d_Jaw", i))
			local side = Vector3.new(math.random() - 0.5, -0.1, math.random() - 0.5) * 0.35
			local goal = from + (self:Forward() + side).Unit * 14 * s
			local ball = neon(Enum.PartType.Ball, Vector3.one * 0.35 * s, GREEN)
			ball.Position = from
			local trail = Instance.new("ParticleEmitter")
			trail.Texture = "rbxasset://textures/particles/sparkles_main.dds"
			trail.Color, trail.LightEmission = ColorSequence.new(GREEN), 1
			trail.Rate, trail.Lifetime, trail.Speed = 60, NumberRange.new(0.3, 0.5), NumberRange.new(0.3)
			trail.Size = NumberSequence.new(0.25 * s, 0)
			trail.Parent = ball
			ball.Parent = workspace
			self:_burst(from, YELLOW, 6, 2, 0.35)
			TweenService:Create(ball, TweenInfo.new(0.5, Enum.EasingStyle.Linear), { Position = goal }):Play()
			task.delay(0.5, function()
				self:_burst(goal, GREEN, 14, 4, 0.6, 8)
				ball:Destroy()
			end)
		end)
	end
end

-- Kristal Doğuş: koza içinde enerji toplanır, patlar, 8 kristal etrafında döner
function EFFECTS.Reveal(self, token, _options)
	for k = 0, 6 do
		self:_at(token, 0.2 + k * 0.17, function()
			self:_burst(self:_position("FX_Gem"), PINK, 4 + k * 2, 1.5, 0.5)
		end)
	end
	self:_at(token, 1.42, function()
		self:_burst(self:_position("FX_Gem"), PINK, 120, 14, 1.5, 8)
		self:_burst(self:_position("FX_Eyes"), GOLD, 60, 10, 1.5, 6)
		self:_light(PINK, 9, 2)
		self:_ring(PINK, 8, 1.1)
		local s = self:_scale()
		local crystals: { Part } = {}
		for i = 1, 8 do
			local crystal = neon(Enum.PartType.Block, Vector3.new(0.22, 0.55, 0.22) * s, PINK)
			crystal.Parent = workspace
			crystals[i] = crystal
		end
		table.insert(self.cleanup, function()
			for _, crystal in crystals do
				crystal:Destroy()
			end
		end)
		local started = os.clock()
		self:_loop(function()
			local t = os.clock() - started
			local grow = math.clamp(t / 0.4, 0, 1) * (1 - math.clamp((t - 1.9) / 0.6, 0, 1))
			local center = self:_position("Hips")
			for i, crystal in crystals do
				local angle = i / 8 * math.pi * 2 + t * 2.6
				local offset = Vector3.new(math.cos(angle) * 3.2 * grow, 0.5 + 0.4 * math.sin(angle * 2 + t * 3), math.sin(angle) * 3.2 * grow) * s
				crystal.CFrame = CFrame.new(center + offset) * CFrame.Angles(0, t * 4, math.rad(20))
				crystal.Transparency = 1 - 0.9 * grow
			end
		end)
	end)
	self:_at(token, 1.55, function()
		self:_ring(GOLD, 6, 1.1)
	end)
	self:_at(token, 1.75, function()
		self:_ring(VIOLET, 8, 1.2)
	end)
end

-- Medusa'nın baktığı yön; iskeletten hesaplanır, böylece içe aktarma yönünden etkilenmez
function MedusaFX.Forward(self: any): Vector3
	local gem, chest = self.bones["FX_Gem"], self.bones["Chest"]
	if gem and chest then
		local d = gem.WorldPosition - chest.WorldPosition
		local flat = Vector3.new(d.X, 0, d.Z)
		if flat.Magnitude > 0.01 then
			return flat.Unit
		end
	end
	return self.root.CFrame.LookVector
end

function MedusaFX.Stop(self: any)
	self.token += 1
	for _, clean in self.cleanup do
		clean()
	end
	table.clear(self.cleanup)
	for _, track in self.tracks do
		track:Stop(0.25)
	end
	self.current = ""
end

function MedusaFX.Play(self: any, name: string, options: { [string]: any }?)
	assert(EFFECTS[name], "Bilinmeyen Medusa animasyonu: " .. tostring(name))
	if self.current == name and LOOPED[name] then
		return
	end
	self:Stop()
	self.current = name
	local token = self.token
	local track = self.tracks[name]
	if track then
		track:Play(0.25)
	end
	local function run()
		EFFECTS[name](self, token, options or {})
		self:_at(token, LENGTH[name], function()
			if name == "Idle" then
				run() -- tıslama sırası her döngüde yenilenir
			elseif not LOOPED[name] then
				self:Play("Idle")
			end
		end)
	end
	run()
end

return MedusaFX
