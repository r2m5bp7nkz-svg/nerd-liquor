#!/usr/bin/env python3
"""Regenerate data.json from the nerd liquor master list markdown.
Usage: python3 build_data.py [path/to/master-list.md]"""
import json, re, sys, os
from urllib.parse import urlparse

SRC = sys.argv[1] if len(sys.argv) > 1 else '/workspace/nerd-liquor-master-list.md'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.json')
md = open(SRC, encoding='utf-8').read()

m = re.search(r'\(updated ([^)]+)\)', md)
updated = m.group(1) if m else ''

SECTIONS = {'available now': 'Available now', 'preorder': 'Preorder / upcoming', 'watching': 'Watching'}
FRANCHISES = [('GoT', 'Game of Thrones'), ('LOTR', 'Lord of the Rings'), ('Star Trek', 'Star Trek'),
              ('D&D', 'Dungeons & Dragons'), ('Ghost in the Shell', 'Ghost in the Shell'),
              ('Godzilla', 'Godzilla'), ('Rocketeer', 'The Rocketeer'), ('Marvel', 'Marvel'), ('Ultraman', 'Ultraman')]
HOUSES = ['Stark', 'Lannister', 'Greyjoy', 'Targaryen', "Night's Watch", 'Baratheon', 'Tyrell', 'Tully']

def franchise(name):
    for k, v in FRANCHISES:
        if name.startswith(k): return v
    return 'Other'

def type_cat(t):
    l = t.lower()
    if 'scotch' in l: return 'Scotch'
    if 'bourbon' in l: return 'Bourbon'
    if 'rye' in l: return 'Rye'
    if 'brandy' in l: return 'Brandy'
    if 'liqueur' in l: return 'Liqueur'
    if 'rum' in l: return 'Rum'
    if 'gin' in l.split(' ')[0] or l.startswith('gin'): return 'Gin'
    if 'vodka' in l: return 'Vodka'
    return 'Other whisky'

BADGES = {'best price': ('good', 'Best price'), 'cheaper elsewhere': ('warn', 'Cheaper elsewhere'),
          'no comparison': ('none', 'No comparison')}

def field(rest, key):
    return next((re.sub(r'^' + key + r':\s*', '', p, flags=re.I) for p in rest if p.lower().startswith(key.lower() + ':')), '')

items, section = [], None
for line in md.splitlines():
    h = re.match(r'^##\s+(.*)', line)
    if h:
        t = h.group(1).lower()
        section = next((v for k, v in SECTIONS.items() if t.startswith(k)), h.group(1))
        continue
    if not (section and line.startswith('- ')): continue
    parts = [p.strip() for p in line[2:].split(' | ')]
    name, ltype = parts[0], parts[1] if len(parts) > 1 else ''
    rest = parts[2:]
    pc = next((p for p in rest if p.lower().startswith('price check')), '')
    url = next((p for p in rest if p.startswith('http')), '')
    got = next((p for p in rest if p.startswith('GoT ')), '')
    price = ''
    if url:
        i = rest.index(url)
        if i > 0: price = rest[i - 1]
    else:
        price = next((p for p in rest if re.match(r'^([$£€—-]|GBP|JPY|NZ\$)', p)), '')
    series_full = field(rest, 'Series')
    msrp = field(rest, 'MSRP') or 'unknown'
    lowest_raw = field(rest, 'Lowest found')
    compare = field(rest, 'Compare')
    size = field(rest, 'Size') or 'size unconfirmed'
    special = {p for p in rest if re.match(r'^(Series|MSRP|Lowest found|Compare|Size):', p, re.I)}
    notes = [p for p in rest if p not in (pc, url, got, price) and p not in special]
    lm = re.match(r'^(.*?)\s*@\s*(.*?)(?:\s*<(\S+)>)?$', lowest_raw)
    price_lowest, lowest_store, lowest_url = (lm.group(1), lm.group(2), lm.group(3) or '') if lm else ('none', '', '')
    cm = re.match(r'^(Best price|Cheaper elsewhere|No comparison)\s*-\s*(.*)$', compare, re.I)
    if not cm: raise SystemExit(f'missing/invalid Compare field for: {name}')
    vclass, vlabel = BADGES[cm.group(1).lower()]
    verdict = cm.group(2).strip()
    series = series_full.split(' - ')[0].strip() if series_full else ''

    pc_text = re.sub(r'^price check:\s*', '', pc, flags=re.I)
    host = urlparse(url).hostname or '' if url else ''
    host = host.replace('www.', '')
    non_us = bool(re.search(r'\.(uk|jp|nz)$', host)) or host in ('kamikiwhisky.com',) \
        or price.startswith(('GBP', 'JPY', 'NZ$')) or 'Japan-only' in ' '.join(notes)
    house = next((h for h in HOUSES if re.search(r'House Collection: (House )?' + re.escape(h), got)), '')
    if not house and got: house = 'Add-on'
    full_type = ltype
    short_type = re.sub(r',\s*not beer.*', '', ltype.split(':')[0]).strip()
    if len(short_type) > 45: short_type = re.sub(r'\s*\(.*\)', '', short_type).strip()
    if short_type.isupper(): short_type = short_type.title()
    items.append(dict(
        name=re.sub(r'\s*\(ADDED [^)]*\)', '', name), new=(re.search(r'\(ADDED ([^)]*)\)', name).group(1) if re.search(r'\(ADDED ([^)]*)\)', name) else ''), status=section,
        franchise=franchise(name), type=short_type, type_full=full_type, type_cat=type_cat(ltype),
        price=price or '—', url=url, seller=host or 'n/a', region='Non-US' if non_us else 'US',
        got_tag=got, house=house, notes=' | '.join(notes), price_check=pc_text,
        verdict=verdict, verdict_class=vclass, verdict_label=vlabel,
        price_current=price or '—', price_msrp=msrp, price_lowest=price_lowest,
        size=size, lowest_store=lowest_store, lowest_url=lowest_url,
        series=series or 'None (standalone)', series_full=series_full))

# ---- USD conversion (added Dec 28, 2026) -------------------------------------
# The master list keeps each store's own currency. At build time every non-USD
# price in the generated data is converted to USD, so the page only shows $.
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
FX_CACHE = os.path.join(HERE, 'fx_rates.json')
FX_URL = 'https://open.er-api.com/v6/latest/USD'
# Last-resort rates (units of currency per 1 USD), used only if the fetch fails and no cache exists.
FX_BUILTIN = {'date': 'Dec 28, 2026', 'rates': {'GBP': 0.782833, 'JPY': 162.57374, 'EUR': 0.936437, 'NZD': 1.859702}}

def _fx_date(utc_str):
    try:
        dt = datetime.strptime(utc_str, '%a, %d %b %Y %H:%M:%S %z').astimezone(ZoneInfo('America/Los_Angeles'))
        return dt.strftime('%b %-d, %Y')
    except Exception:
        return utc_str

def load_rates():
    try:
        req = urllib.request.Request(FX_URL, headers={'User-Agent': 'nerd-liquor-build/1.0'})
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)
        if d.get('result') != 'success' or not d.get('rates', {}).get('GBP'):
            raise ValueError('unexpected rate response')
        fx = {'source': 'open.er-api.com', 'date': _fx_date(d.get('time_last_update_utc', '')),
              'fetched': datetime.now(ZoneInfo('America/Los_Angeles')).strftime('%b %-d, %Y %-I:%M %p PT'),
              'rates': d['rates'], 'status': 'live'}
        json.dump(fx, open(FX_CACHE, 'w'), indent=1)
        return fx
    except Exception as e:
        print(f'exchange-rate fetch failed ({e}); using cached/fallback rates', file=sys.stderr)
    try:
        fx = json.load(open(FX_CACHE))
        fx['status'] = 'cached'
        return fx
    except Exception:
        fx = dict(FX_BUILTIN); fx.update(source='built-in fallback', status='fallback')
        return fx

FX = load_rates()

CUR_CODES = {'GBP': 'GBP', 'JPY': 'JPY', 'EUR': 'EUR', 'NZD': 'NZD', 'CAD': 'CAD', 'AUD': 'AUD', 'SEK': 'SEK',
             'CHF': 'CHF', 'KRW': 'KRW', 'HKD': 'HKD', 'SGD': 'SGD', 'CNY': 'CNY',
             '£': 'GBP', '¥': 'JPY', '€': 'EUR', 'NZ$': 'NZD', 'CA$': 'CAD', 'C$': 'CAD', 'AU$': 'AUD', 'A$': 'AUD'}
_NUM = r'\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?'
_CUR = r'NZ\$|CA\$|AU\$|C\$|A\$|GBP|JPY|EUR|NZD|CAD|AUD|SEK|CHF|KRW|HKD|SGD|CNY|£|¥|€'
FX_RE = re.compile(
    r'(?<![A-Za-z$])(?:(?P<pre>' + _CUR + r')\s*(?P<a>' + _NUM + r')'
    r'(?:\s*(?P<dash>[-–])\s*(?:(?:' + _CUR + r')\s*)?(?P<b>' + _NUM + r'))?'
    r'|(?P<c>' + _NUM + r')\s*(?:円|yen\b))')

def _num(s):
    return float(s.replace(',', ''))

def to_usd(amount, code):
    rate = FX['rates'].get(code)
    if not rate: return None
    usd = Decimal(str(amount)) / Decimal(str(rate))
    if usd < 10:
        return '$' + f"{usd.quantize(Decimal('0.01'), ROUND_HALF_UP):,.2f}"
    return '$' + f"{usd.quantize(Decimal('1'), ROUND_HALF_UP):,}"

def has_foreign(s):
    return bool(s) and bool(FX_RE.search(str(s)))

def usd_text(s):
    """Replace every non-USD price in s with its USD equivalent (prefixed with ≈)."""
    if not s: return s
    def rep(m):
        if m.group('c') is not None:
            code, a, b = 'JPY', m.group('c'), None
        else:
            code, a, b = CUR_CODES[m.group('pre')], m.group('a'), m.group('b')
        ua = to_usd(_num(a), code)
        if ua is None: return m.group(0)
        if b is not None:
            ub = to_usd(_num(b), code)
            return f'≈ {ua}–{ub}'
        return f'≈ {ua}'
    return FX_RE.sub(rep, str(s))

def store_price(s):
    """Original store price, normalised to a code form (e.g. 'GBP 74.99')."""
    return str(s).replace('£', 'GBP ').replace('¥', 'JPY ').replace('€', 'EUR ').strip()

for it in items:
    conv = []
    for key in ('price', 'price_current', 'price_msrp', 'price_lowest'):
        if has_foreign(it.get(key)):
            if key in ('price', 'price_current'):
                it['store_price_current'] = store_price(it[key])
            elif key == 'price_msrp':
                it['store_price_msrp'] = store_price(re.sub(r'\s*\(.*\)\s*$', '', it[key]))
            it[key] = usd_text(it[key]); conv.append(key)
    for key in ('notes', 'price_check', 'verdict', 'type_full', 'type', 'size', 'series_full'):
        if has_foreign(it.get(key)):
            it[key] = usd_text(it[key]); conv.append(key)
    if conv:
        it['converted_fields'] = conv
# -----------------------------------------------------------------------------

# GoT checklist
checklist = []
hc = re.search(r'GoT 2018 House Collection.*?:\n(.*?)\n', md, re.S)
pairs = re.findall(r"([A-Z][\w']+(?: [A-Z][\w']+)?) = ([^|.]+?)(?= \||\. |$)", hc.group(1)) if hc else []
for house, bottle in pairs:
    it = next((i for i in items if i['house'] == house), None)
    checklist.append(dict(kind='House', house=house, bottle=bottle.strip(),
                          listed=bool(it), item=it['name'] if it else None,
                          price=it['price'] if it else None, url=it['url'] if it else None))
for key, label in [('Mortlach', 'Mortlach 15 "Six Kingdoms" (9th & final release, 2019)'),
                   ('White Walker', 'Johnnie Walker White Walker (2018 companion blend)')]:
    it = next((i for i in items if key in i['name']), None)
    checklist.append(dict(kind='Add-on', house='Add-on', bottle=label, listed=bool(it),
                          item=it['name'] if it else None, price=it['price'] if it else None,
                          url=it['url'] if it else None))


# ---- Bourbon award winners (added Dec 30, 2026) ------------------------------
# Separate source file; never mixed into the nerd-liquor items.
AWARDS_SRC = '/workspace/bourbon-award-winners.md'
COMP_NAMES = {'SFWSC': 'San Francisco World Spirits Competition', 'WWA': 'World Whiskies Awards'}
awards = []
awards_updated = ''
try:
    amd = open(AWARDS_SRC, encoding='utf-8').read()
except FileNotFoundError:
    amd = ''
m = re.search(r'\(updated ([^)]+)\)', amd)
if m: awards_updated = m.group(1)
in_winners = False
for line in amd.splitlines():
    h = re.match(r'^##\s+(.*)', line)
    if h:
        in_winners = h.group(1).strip().lower().startswith('winners')
        continue
    if not (in_winners and line.startswith('- ')): continue
    parts = [p.strip() for p in line[2:].split(' | ')]
    name = parts[0]
    rest = parts[1:]
    def af(key):
        return next((re.sub(r'^' + key + r':\s*', '', p, flags=re.I) for p in rest if p.lower().startswith(key.lower() + ':')), '')
    aw_raw = af('Awards')
    aw_list = []
    for a in [x.strip() for x in aw_raw.split(';') if x.strip()]:
        am = re.match(r'^(SFWSC|WWA)\s+(\d{4}):\s*(.*)$', a)
        if not am: raise SystemExit(f'bad award "{a}" for: {name}')
        aw_list.append(dict(comp=am.group(1), comp_name=COMP_NAMES[am.group(1)], year=am.group(2), award=am.group(3).strip(),
                            label=f"{am.group(1)} {am.group(2)}: {am.group(3).strip()}"))
    if not aw_list: raise SystemExit(f'missing Awards for: {name}')
    url = next((p for p in rest if p.startswith('http')), '')
    avail = af('Availability') or 'No seller found right now'
    host = (urlparse(url).hostname or '').replace('www.', '') if url else ''
    awards.append(dict(
        name=name, awards=aw_list,
        competitions=sorted({a['comp'] for a in aw_list}), years=sorted({a['year'] for a in aw_list}),
        size=af('Size'), retail=af('Retail'), current=af('Current'), url=url,
        seller=af('Seller') or host, availability=avail, available=avail.lower().startswith('available'),
        batch_note=af('Batch note'), notes=af('Notes'), source=af('Source'), markup=af('Markup'),
        proof=af('Proof'), proof2=af('Proof2')))
for a in awards:
    for key in ('retail', 'current', 'notes', 'batch_note', 'markup', 'size'):
        if has_foreign(a.get(key)):
            if key in ('retail', 'current'):
                a['store_price_' + key] = store_price(a[key])
            a[key] = usd_text(a[key])
# -----------------------------------------------------------------------------

fx_used = sorted({c for it in items for k in ('store_price_current', 'store_price_msrp') for c in [str(it.get(k, '')).split(' ')[0]] if c and c in FX['rates']})
fx_info = dict(source=FX.get('source'), status=FX.get('status'), date=FX.get('date'),
               rates={c: round(1 / FX['rates'][c], 6) for c in fx_used},
               note='Prices listed by stores in other currencies are converted to US dollars at the exchange rate of ' + str(FX.get('date')) + '. Converted prices (marked ≈) exclude international shipping, import duties and card foreign-exchange fees.')
json.dump(dict(updated=updated, source=os.path.basename(SRC), fx=fx_info, items=items, got_checklist=checklist,
          awards=awards, awards_source=os.path.basename(AWARDS_SRC), awards_updated=awards_updated),
          open(OUT, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print(f'wrote {OUT}: {len(items)} items, {len(checklist)} checklist rows, {len(awards)} award winners, updated {updated}')
