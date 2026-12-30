#!/usr/bin/env python3
"""items.json içindeki çakışan kimlik ve adları ayrıştırır (sıra DEĞİŞMEZ).

Sorun: CD / VHS gibi medya eşyalarında oyun içinde tek bir eşya kodu
(Base.Disc_Retail, Base.VHS_Retail, Base.VHS_Home) ve tek bir ad ("CD")
yüzlerce farklı wiki sayfasına (şarkı / film adı) karşılık gelir. Bu da
WordPress tarafında aynı external_id'ye sahip, "CD" başlıklı kopyalar üretir.

Kurallar:
1. Aynı `id` birden çok kayıtta varsa: ilk kayıt kodunu korur (sitedeki mevcut
   kayıt güncellenebilsin), diğerleri `id__sayfa-slug` olur. Asıl kod `game_id`
   alanında saklanır.
2. Geçersiz kodlar (wiki şablon artığı) `Page.<slug>` olur.
3. Medya eşyaları: name_en = "<Sayfa> (CD|VHS|Home VHS)", name_tr = "<Sayfa> (CD|VHS Kaset|Ev Kaydı VHS)".
4. Aynı name_en'i paylaşan diğer eşyalar: name_en = wiki sayfa adı (ör. "Berries (blackberries)");
   gruptaki resmi TR adlar birbirinden farklı değilse name_tr boşaltılır (AI ayırt edici adı çevirir).

Kullanım: python3 tools/disambiguate.py items.json
"""
import collections
import json
import re
import sys

MEDIA = {
    'Base.Disc_Retail': ('CD', 'CD'),
    'Base.VHS_Retail': ('VHS', 'VHS Kaset'),
    'Base.VHS_Home': ('Home VHS', 'Ev Kaydı VHS'),
}
VALID_ID = re.compile(r'^[A-Za-z0-9_]+\.[A-Za-z0-9_\-]+$')


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')[:40] or 'x'


def disambiguate(items):
    # 2. geçersiz kodlar
    for it in items:
        if not VALID_ID.match(it['id']):
            it['game_id'] = ''
            it['id'] = 'Page.' + slug(it['name'])

    # 3. medya
    for it in items:
        gid = it.get('game_id') or it['id']
        if gid in MEDIA:
            en_sfx, tr_sfx = MEDIA[gid]
            it['name_en'] = f"{it['name']} ({en_sfx})"
            it['name_tr'] = f"{it['name']} ({tr_sfx})"

    # 4. aynı ad, farklı sayfa
    groups = collections.defaultdict(list)
    for it in items:
        groups[it['name_en']].append(it)
    for name, grp in groups.items():
        if len(grp) < 2:
            continue
        tr_distinct = len({g['name_tr'] for g in grp if g['name_tr']}) == len(grp)
        for g in grp:
            if g['name'] and g['name'] != name:
                g['name_en'] = g['name']
                if not tr_distinct:
                    g['name_tr'] = ''

    # 1. aynı kod
    seen = collections.Counter()
    used = set()
    for it in items:
        base = it['id']
        seen[base] += 1
        if seen[base] > 1 or base in used:
            it.setdefault('game_id', base)
            new_id = f"{base}__{slug(it['name'])}"
            n = 2
            while new_id in used:
                new_id = f"{base}__{slug(it['name'])}-{n}"
                n += 1
            it['id'] = new_id
        used.add(it['id'])
    return items


if __name__ == '__main__':
    path = sys.argv[1] if len(sys.argv) > 1 else 'items.json'
    data = json.load(open(path, encoding='utf-8'))
    disambiguate(data)
    ids = collections.Counter(i['id'] for i in data)
    names = collections.Counter(i['name_en'] for i in data)
    json.dump(data, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, separators=(',', ':'))
    print(f"items={len(data)} dup_ids={sum(1 for v in ids.values() if v > 1)} "
          f"dup_names={sum(1 for v in names.values() if v > 1)} "
          f"tr_names={sum(1 for i in data if i['name_tr'])}")
