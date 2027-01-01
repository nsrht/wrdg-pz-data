# WRDG PZ Data — Project Zomboid Eşya Kataloğu & İkonları

[pz.wrdg.tr](https://pz.wrdg.tr) WRDG WikiGame AI Botu için açık eşya kataloğu. NMS'deki AssistantNMS yaklaşımı gibi,
eşya listesi + envanter ikonları GitHub'da tutulur ve **jsDelivr CDN** üzerinden sunulur.

| Dosya | Açıklama |
|---|---|
| `items.json` | 4.165 eşya (B42 PZwiki sayfa sözlüğü): `id`, `name`, `name_en`, `name_tr` (resmi TIS çevirisi), `category`, `type`, `weight`, `icon`, `icon_url`, `wiki_url` |
| `icons/` | Oyun texturepack'lerinden çıkarılmış envanter ikonları (`Item_*.png`) |
| `manifest.json` | Sayılar, kategori dağılımı, CDN adresleri |
| `tools/` | Yeniden üretim betikleri |

**CDN:** `https://cdn.jsdelivr.net/gh/nsrht/wrdg-pz-data@main/items.json` ve `.../icons/<dosya>`

## Kaynaklar
- Eşya ↔ sayfa eşleşmesi: [Vaileasys/pz-wiki_parser](https://github.com/Vaileasys/pz-wiki_parser) `resources/page_dictionary.json` (MIT)
- Envanter ikonları (B41): [KevinLinTW1021/pz-item-browser](https://github.com/KevinLinTW1021/pz-item-browser) (betikler MIT)
- Resmi adlar: [TheIndieStone/ProjectZomboidTranslations](https://github.com/TheIndieStone/ProjectZomboidTranslations) `TR/ItemName_TR.txt`, `EN/ItemName_EN.txt`

## v2 — Yerel B42 verisiyle katalog güncelleme

Python 3.9+ ile Windows ve Linux üzerinde çalışır. Pillow yalnızca oyun
texturepack'lerinden tekrar ikon çıkarmak için gerekir. Var olan
`build/items_b42.json`, `build/icon_index.json` ve `build/icons/` kullanılabilir.
Ham oyun dosyaları, tüm texturepack çıktısı ve raporlar Git tarafından yok sayılan
`build/` altında tutulur.

### 1. Bilgisayarındaki mevcut çıktılardan aday oluştur

Windows PowerShell (oyun yolu örnektir):

```powershell
python tools/build_catalog.py --game-dir "E:\Steam\steamapps\common\ProjectZomboid"
```

Linux'ta aynı komutu kendi oyun klasörünle çalıştır. `--game-dir` yalnızca yerel
EN/TR eşya adı dosyalarını aramak için kullanılır. Bunlar bulunamazsa mevcut
isimler korunur ve bilinmeyen çeviriler boş bırakılır. Gerekirse
`--translations-dir "/path/to/Translate"` ile çeviri dizini açıkça verilebilir.

Bu işlem mevcut yayımlanan dosyaları değiştirmeden aşağıdaki çıktıları oluşturur:

| Çıktı | Görev |
|---|---|
| `build/catalog/items.json` | Eski kayıtların kimliklerini ve sırasını koruyan güncelleme adayı |
| `build/catalog/icons/` | Adayda kullanılan ikonlar ve inceleme listesinin ikonları |
| `build/catalog/manifest.json` | Kapsam istatistikleri ve sürüm bilgileri |
| `build/catalog/new_items.json` | Eski katalogda bulunmayan, gizli işaretli olmayan yeni adaylar |
| `build/catalog/report.md` | Kısa Türkçe inceleme raporu |
| `build/catalog/report.json` | Kimlik bazında değişiklikler, çakışmalar, eksik ikonlar ve alan kapsamı |

İlk çalıştırmada yeni eşyalar yalnızca inceleme listesinde kalır. Bütün yeni
adayları ana aday kataloğa eklemek için `--include-new` ile yeniden üret.
Yeni kayıtların `b42.review_required` işareti bulunur. Doğrulanmamış wiki linki
ve Türkçe çeviri eklenmez.

### 2. Teknik alanları kontrol et

```powershell
Get-Content build/catalog/report.md -Encoding UTF8
python tools/validate.py
```

Eşleştirme sıra ile mevcut ID / özel `game_id` ve tekil alias üzerinden yapılır.
Çakışan ham kimliklerde tahmin yapılmaz. Mevcut adlar, wiki URL'leri, kategoriler,
eski `type` alanı, alias'lar ve CD/VHS kimlikleri korunur. B42 `ItemType` değeri
yeni `item_type` alanında, doğrulanmış kategori `display_category` alanında,
ağırlık `weight` alanında bulunur. Diğer oyuncuya dönük teknik alanlar
`b42.stats` içinde orijinal oyun anahtarlarıyla ve sayısal/mantıksal tipleriyle
verilir. Örneğin `Weight`, `Calories`, `ConditionMax`, `Capacity` ve `BiteDefense`.
Değerler çarpılmaz, yüzdelere dönüştürülmez ve eksik alanlar sıfır sayılmaz.
Eski bir B42 kaydı güncel ham veriyle eşleşmezse
`b42.status = "unverified_current_build"` olarak işaretlenir.

B42 ikonu önce tam adla, sonra çakışmasız büyük/küçük harf eşleşmesiyle aranır.
PNG dosyası ve sağlama toplamı doğrulanır. Yeni ikon adları içerik karmasıyla
sürümden bağımsız tutulur. Eski ikonlar korunur. Varsa mevcut Türkçe isim değişmez.
Yeni CSV/JSON veri tüketen uygulamalar için `items.json` üst düzey JSON dizisi
ve eski alanlar aynı kalır. WordPress teknik alanlarının görüntülenmesi için
PZ eklentisine ayrıca destek eklenmelidir.

### 3. Bir sonraki oyun sürümünde tekrar veri çıkar

```powershell
python -m pip install -r requirements.txt
python tools/build_catalog.py --refresh --game-dir "E:\Steam\steamapps\common\ProjectZomboid"
```

`--refresh` yeni bir `build/extract-...` klasörü oluşturur. Daha önce başarıyla
çıkarılmış ham dosyaları korur. Aynı yeni girdileri yeniden kullanmak için
`--input-dir build/extract-...` seçeneğini ver. Başarısız ya da boş bir
çıkarma işleminden sonra katalog üretimi devam etmez.

### 4. İncelenmiş katalog adayını yerelde uygula

```powershell
python tools/build_catalog.py --apply
git status --short
git diff --stat
```

`--apply` mevcut JSON dosyalarını `build/backups/` altında yedekler, aday
kataloğu yeniden doğrular ve yalnızca referans verilen yeni ikonları ekler.
Var olan ikonların üzerine yazmaz veya bunları silmez. Çıktının üretilmesinden
sonra mevcut katalog değişmişse yeniden üretim gerekir. Herhangi bir otomatik
commit, push veya WordPress güncellemesi yapılmaz.

Yayınlamadan önce raporu incele ve yayımlanacak veri ve görselleri yeniden
dağıtma hakkını doğrula. GitHub/CDN güncellemesinden sonra WordPress
senkronizasyonunu mevcut external_id kayıtlarını koruyarak yürüt.

### Geliştirme kontrolleri

```
python -m unittest discover -s tests -v
```

## Yasal not
Resmi olmayan, ticari olmayan bir hayran projesidir; The Indie Stone ile bağlantılı değildir.
Eşya adları, ikonlar ve oyun verileri **© The Indie Stone Ltd.** mülkiyetindedir ve yalnızca oyuncular için başvuru amacıyla gösterilir.
Kaldırılması istenirse lütfen bir issue açın. Oyunu destekleyin: [Steam](https://store.steampowered.com/app/108600/Project_Zomboid/).

## Benzersiz kodlar (v1.1)
CD ve VHS kasetleri oyunda tek bir eşya koduyla (`Base.Disc_Retail`, `Base.VHS_Retail`, `Base.VHS_Home`) tutulur. Katalogda her şarkı/film ayrı kayıttır: ilk kayıt asıl kodu korur, diğerleri `Base.Disc_Retail__sarki-adi` biçiminde benzersiz kod alır (asıl kod `game_id` alanında). Adlar da `A Boy from Kentucky (CD)` biçiminde ayrıştırılır. Aynı adı paylaşan diğer eşyalar (ör. *Berries*) wiki sayfa adını kullanır. Kaynak: `tools/disambiguate.py`.
