# Aetherial Essence Sentinel (Roblox pet)

| Dosya | İçerik |
|---|---|
| `model/AetherialSentinel.fbx` | Tam sürüm: 13.165 üçgen, 51 kemik, dokular gömülü |
| `model/AetherialSentinel_Lite.fbx` | Hafif sürüm: 7.809 üçgen, aynı iskelet |
| `model/AetherialSentinel_Anim_*.fbx` | Idle (4 sn), Walk (1 sn), Fly (1 sn), Reveal (3 sn, tek sefer) |
| `model/*.glb` | Aynı modeller, dört animasyon içinde |
| `model/AetherialSentinel.blend` | Düzenlenebilir Blender dosyası |
| `kaynak/*.py` | Modeli üreten betikler (`pip install bpy scikit-image`) |

## Studio'ya alma
1. **Import 3D** ile `AetherialSentinel.fbx` dosyasını aç, birim olarak **Stud** seç (yaklaşık 4,2 stud yükseklik).
   Pet ters bakıyorsa **World Forward** ayarını değiştir.
2. `GlowCyan` ve `GlowGold` parçalarında `Material = Neon`, renkler `#00E1FF` ve `#FFC93A`.
3. Animasyonlar: Animation Editor > Import > From FBX Animation. Idle/Walk/Fly için Loop açık, Reveal için kapalı. Yayınla ve ID'yi kullan.
4. Dereceye göre boyut: `pet:ScaleTo(0.6)` küçük, `pet:ScaleTo(1.6)` büyük.

Kemikler: `WingL/R1-3`, `FeatherL/R1-6`, `Halo`, `CoreL/R/Chest`, `Tail1-6`, `Head`, `EarL/R` ve bacaklar.

## Medusa
İkinci pet `medusa/` klasöründe: [medusa/OKU_BENI.md](medusa/OKU_BENI.md). Kaynak: `kaynak/build_medusa.py`, `kaynak/finalize_medusa.py`, `kaynak/ortak.py`.
