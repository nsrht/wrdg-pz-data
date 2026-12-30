#!/usr/bin/env python3
"""WRDG PZ Data — Adım 1: B42 eşya listesi + B41 ikonları + resmi TR adlarını birleştirir.

Kaynaklar (hepsi GitHub üzerinden, Cloudflare engeli yok):
  * Vaileasys/pz-wiki_parser (MIT) resources/page_dictionary.json  -> B42 PZwiki sayfa ↔ eşya ID eşleşmesi
  * KevinLinTW1021/pz-item-browser icons/ + index.html PAYLOAD        -> B41 envanter ikonları, tür/kategori/ağırlık
  * TheIndieStone/ProjectZomboidTranslations TR/ItemName_TR.txt + EN -> resmi Türkçe/İngilizce eşya adları
"""
import json
import os
import re
import shutil
import urllib.request

OUT = os.environ.get('PZDATA_OUT', '/home/antigravity/wrdg-pz-data')
B41 = '/tmp/pzb/pz-item-browser-main'
RAW = 'https://raw.githubusercontent.com'


def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'WRDG-PZData/1.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def parse_translation(txt):
    out = {}
    for m in re.finditer(r'ItemName_([A-Za-z0-9_.\-]+)\s*=\s*"([^"]*)"', txt):
        out[m.group(1)] = m.group(2).strip()
    return out


page_dict = json.loads(fetch(f'{RAW}/Vaileasys/pz-wiki_parser/main/resources/page_dictionary.json'))['item']
tr_names = parse_translation(fetch(f'{RAW}/TheIndieStone/ProjectZomboidTranslations/master/TR/ItemName_TR.txt').decode('utf-8', 'replace'))
en_names = parse_translation(fetch(f'{RAW}/TheIndieStone/ProjectZomboidTranslations/master/EN/ItemName_EN.txt').decode('utf-8', 'replace'))

html = open(f'{B41}/index.html', encoding='utf-8').read()
start = html.index('const PAYLOAD = ') + len('const PAYLOAD = ')
payload, _ = json.JSONDecoder().raw_decode(html[start:])
b41 = {it['id']: it for it in payload['items']}
b41_by_name = {}
for it in payload['items']:
    b41_by_name.setdefault(it['name'].lower(), it)
icon_files = set(os.listdir(f'{B41}/icons'))

os.makedirs(f'{OUT}/icons', exist_ok=True)

items = []
used_icons = set()
for page, info in sorted(page_dict.items()):
    ids = [i for i in info.get('item_id', []) if i]
    if not ids:
        continue
    primary = ids[0]
    short = primary.split('.', 1)[-1]
    src = b41.get(primary) or b41_by_name.get(short.lower())
    if not src:
        for alt in ids[1:]:
            if alt in b41:
                src = b41[alt]
                break
    icon = ''
    if src and src.get('icon') in icon_files:
        icon = src['icon']
        used_icons.add(icon)
    name_tr = tr_names.get(primary) or tr_names.get(short) or ''
    items.append({
        'id': primary,
        'aliases': ids[1:],
        'name': page,
        'name_en': en_names.get(primary) or en_names.get(short) or page,
        'name_tr': name_tr,
        'category': ', '.join(info.get('categories', [])[:2]),
        'type': (src or {}).get('type', ''),
        'display_category': (src or {}).get('cat', ''),
        'weight': (src or {}).get('weight_num'),
        'icon': icon,
        'icon_source': 'b41-texturepack' if icon else '',
        'wiki_url': 'https://pzwiki.net/wiki/' + page.replace(' ', '_'),
        'fandom_title': page,
    })

for ic in used_icons:
    shutil.copy2(f'{B41}/icons/{ic}', f'{OUT}/icons/{ic}')

json.dump(items, open('/tmp/pz_items_stage1.json', 'w'), ensure_ascii=False)
with_icon = sum(1 for i in items if i['icon'])
with_tr = sum(1 for i in items if i['name_tr'])
print(f'items={len(items)} b41_icon={with_icon} tr_name={with_tr} b41_total={len(b41)} icons_copied={len(used_icons)}')

# Çakışan kod/adları ayrıştır (CD/VHS vb.) — bkz. tools/disambiguate.py
try:
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
    from disambiguate import disambiguate as _dis
    _dis(items)
    json.dump(items, open('/tmp/pz_items_stage1.json', 'w'), ensure_ascii=False)
except ImportError:
    pass
