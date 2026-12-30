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

## B42 ikonlarıyla güncelleme
Oyun kurulumunuzdaki `media/texturepacks` ve `media/scripts` klasörleriyle:
```
python tools/extract_packs.py "<PZ>/media/texturepacks" build/icons
python tools/parse_items.py   "<PZ>/media/scripts"      build/items_b42.json
python tools/build_catalog.py   # ikon eşleşmesini B42 verisiyle yeniden kurar
```

## Yasal not
Resmi olmayan, ticari olmayan bir hayran projesidir; The Indie Stone ile bağlantılı değildir.
Eşya adları, ikonlar ve oyun verileri **© The Indie Stone Ltd.** mülkiyetindedir ve yalnızca oyuncular için başvuru amacıyla gösterilir.
Kaldırılması istenirse lütfen bir issue açın. Oyunu destekleyin: [Steam](https://store.steampowered.com/app/108600/Project_Zomboid/).

## Benzersiz kodlar (v1.1)
CD ve VHS kasetleri oyunda tek bir eşya koduyla (`Base.Disc_Retail`, `Base.VHS_Retail`, `Base.VHS_Home`) tutulur. Katalogda her şarkı/film ayrı kayıttır: ilk kayıt asıl kodu korur, diğerleri `Base.Disc_Retail__sarki-adi` biçiminde benzersiz kod alır (asıl kod `game_id` alanında). Adlar da `A Boy from Kentucky (CD)` biçiminde ayrıştırılır. Aynı adı paylaşan diğer eşyalar (ör. *Berries*) wiki sayfa adını kullanır. Kaynak: `tools/disambiguate.py`.
