# Medusa: Roblox pet modeli

Rol (roll) sistemli prestij oyunu için kemikli, animasyonlu Medusa. Saçındaki 14 yılanın her birinin kendi
iskeleti (3 gövde kemiği, baş, çene) var. Yükseklik yaklaşık 5 stud.

## Dosyalar
| Dosya | İçerik |
|---|---|
| `Medusa.fbx` | Tam sürüm: 14.458 üçgen, 117 kemik, dokular gömülü |
| `Medusa_Lite.fbx` | Hafif sürüm: 10.632 üçgen, aynı iskelet, 512 px doku |
| `Medusa_Anim_*.fbx` | 5 animasyon |
| `MedusaFX.lua` | Animasyonu ve ona özel efekti birlikte oynatan ModuleScript |

## Animasyonlar
| Ad | Süre | Döngü | Hareket | Özel efekt |
|---|---|---|---|---|
| `Idle` | 6 sn | evet | Yılanlar ayrı ayrı süzülür, sırayla tıslar | Zehir buğusu, nabız gibi atan göğüs taşı |
| `Slither` | 1,33 sn | evet | Sarmal kuyruk çözülür, yılan gibi sürünür | Yeşil/mor zehir izi |
| `PetrifyGaze` | 3,53 sn | hayır | Geri çekilir, bütün yılanlar öne kilitlenir | Göz ışını, şok dalgası, hedefin taşa dönmesi |
| `SnakeStrike` | 3 sn | hayır | 14 yılan sırayla fırlar | Her yılandan zehir topu |
| `Reveal` | 4 sn | hayır | Yılanlar koza olur, patlayıp açılır | Kristal patlaması, 3 dalga, dönen 8 kristal |

## Kurulum
1. Studio'da Import 3D ile `Medusa.fbx` dosyasını al, birim: Stud. Modelin adını `Medusa` yap.
2. `GlowPink` ve `GlowEyes`: Material = Neon, renkler `#FF6AE6` ve `#FFE23A`.
3. Animation Editor > Import > From FBX Animation ile 5 animasyonu al ve yayınla.
   Animasyonlar oyunun sahibi olan hesap ya da grup altında yayınlanmalı.
4. `MedusaFX.lua` içeriğini ReplicatedStorage'da `MedusaFX` adlı ModuleScript'e yapıştır, ID'leri en üstteki tabloya yaz.
5. LocalScript'ten çağır:

```lua
local MedusaFX = require(game.ReplicatedStorage.MedusaFX)
local medusa = MedusaFX.new(workspace:WaitForChild("Medusa"))
medusa:Play("Reveal")                                 -- bitince kendiliğinden Idle'a döner
medusa:Play("Slither")                                -- hareket ederken
medusa:Play("PetrifyGaze", { target = hedefModel })   -- hedef 3 sn taş görünür
medusa.model:ScaleTo(1.6)                             -- efektler de boyuta uyar
```

Modül istemcide çalışır, efektler yalnızca görseldir: hasar ya da dondurma sunucuda ayrıca yazılmalı.
Not: Model Blender'da ve tarayıcıda, modül taklit bir Roblox ortamında denendi; Roblox Studio'da henüz denenmedi.
