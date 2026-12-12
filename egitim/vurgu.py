"""Dinle Türkçe vurgu modülü v0 — espeak fonemlerindeki vurgu (ˈ) işaretini Türkçe kurallara göre düzeltir."""
import re, csv, unicodedata
import zeyrek
from num2words import num2words

TV = 'aeıioöuüâîû'                    # Türkçe yazım ünlüleri
IV = set('aeiouyøɯœɛɪʊæɔəʏ')           # espeak IPA ünlüleri
AN = zeyrek.MorphAnalyzer()

def low(w): return w.replace('I','ı').replace('İ','i').lower()
def nv(s): return sum(1 for c in low(s) if c in TV)

# --- 1. İstisna sözlüğü: kelime -> vurgulu hece (1'den başlar); 0 = vurgusuz (klitik)
SOZLUK = {}
def ekle(liste, h):
    for w in liste.split(): SOZLUK[w] = h
ekle('mi mı mu mü misin mısın musun müsün miyim mıyım musunuz misiniz miyiz mıyız mi? da de ki', 0)
ekle('şimdi yarın demin hâlâ hala yine tekrar artık önce sonra öğleyin hayli yeniden ayrıca sadece birden hemen gene henüz hatta şöyle öyle böyle '
     'ama fakat ancak belki sanki eğer gibi kadar nere nasıl neden hangi kaçta haydi işte elbette eyvah aferin keşke '
     'anne teyze yenge hala amca abla masa radyo hasta banka posta pasta lütfen harika tıpkı gece merhaba bile değil', 1)
ekle('pencere sinema asansör sandalye efendi gazete lokanta galaksi', 2)
KOKSABIT = set('masa radyo hasta banka posta pasta pencere sinema asansör sandalye efendi gazete lokanta galaksi parlamento üniversite harika'.split())
ekle('parlamento', 3); ekle('üniversite', 4)
ekle('çünkü', 2)
# RTÜK sözlüğündeki işaretli vurgular
try:
    for r in csv.DictReader(open('/home/claude/rtuk/rtuk_telaffuz_sozlugu.tsv', encoding='utf-8'), delimiter='\t'):
        if r['vurgulu_hece'] and ' ' not in r['kelime'].strip():
            SOZLUK.setdefault(low(r['kelime'].strip()), int(r['vurgulu_hece']))
except FileNotFoundError: pass

ONVURGULU = {'Neg','Cop','While','Ins','Rel','WithoutHavingDoneSo','WithoutBeingAbleToHaveDoneSo','AsIf','Ly','Equ','Unable'}
ZAMAN_KISI = {'Aor','Fut','Prog1','Prog2','Narr'}
KISI = {'A1sg','A2sg','A3sg','A1pl','A2pl','A3pl','Cop','Pres'}
EKIN_ILK = {'ByDoingSo','When','AsLongAs'}

OZEL = set()
try:
    for r in csv.DictReader(open('/home/claude/rtuk/rtuk_telaffuz_sozlugu.tsv', encoding='utf-8'), delimiter='\t'):
        k = r['kelime'].strip()
        if k[:1].isupper() and ' ' not in k: OZEL.add(low(k))
except FileNotFoundError: pass

def sezer(w):
    n = nv(w)
    if n <= 1: return 1
    if n == 2: return 1
    hece = re.findall(r'[^aeıioöuüâîû]*[aeıioöuüâîû](?:[^aeıioöuüâîû]*$|[^aeıioöuüâîû](?=[^aeıioöuüâîû]))?', low(w))
    if len(hece) == n and hece[-3][-1] not in TV and hece[-2][-1] in TV: return n - 2
    return n - 1

def segmentler(parse):
    """'[gelmek:Verb] gel:Verb+me:Neg+di:Past+A3sg' -> [('gel','Verb'),('me','Neg'),('di','Past'),('', 'A3sg')]"""
    govde = parse.formatted.split('] ', 1)[1]
    out = []
    for parca in re.split(r'[+|]', govde):
        parca = parca.split('→')[0]
        if ':' in parca: s, t = parca.rsplit(':', 1)
        else: s, t = '', parca
        out.append((s, t))
    return out

def kural(kelime, cumle_basi=False, sonda=False):
    w = low(re.sub(r"[’'].*", '', kelime)) if not re.search(r"[’']", kelime) else low(kelime)
    kok = low(re.split(r"[’']", kelime)[0])
    if w in SOZLUK: return SOZLUK[w], 'sözlük'
    if kok in KOKSABIT and kok != w: return SOZLUK[kok], 'sözlük(kök)'
    if kelime[:1].isupper() and kok in OZEL: return sezer(kok), 'özel ad (RTÜK)'
    ps = AN.analyze(kelime.replace("’","'"))
    ps = ps[0] if ps else []
    if not ps:
        if kelime[:1].isupper() and not cumle_basi: return sezer(kok), 'sezer'
        return None, 'varsayılan'
    buyuk = kelime[:1].isupper() and not cumle_basi
    if not buyuk:
        ps = [x for x in ps if ',Prop]' not in x.formatted] or ps
    p = ps[0]
    seg = segmentler(p)
    if 'Prop' in p.formatted and not p.formatted.startswith('[') is False:
        if ',Prop]' in p.formatted and (buyuk or re.search(r"[’']", kelime)):
            lem = low(p.lemma)
            return (SOZLUK.get(lem) or sezer(lem)), 'özel ad'
    # kök sözlükte mi
    lem = low(p.lemma); lem = lem[:-3] if p.pos == 'Verb' and lem.endswith(('mak','mek')) else lem
    pos = 0; konumlar = []
    for s, t in seg:
        konumlar.append((pos, nv(s), t)); pos += nv(s)
    if seg and low(seg[0][0]) in KOKSABIT:
        return SOZLUK[low(seg[0][0])], 'sözlük(kök)'
    etiketler = [x[2] for x in konumlar]
    if sonda and p.pos == 'Verb' and 'Imp' in etiketler and 'A2sg' in etiketler and len([x for x in konumlar if x[1]]) == 1:
        return 1, 'emir 2. tekil'
    for i, (bas, n, t) in enumerate(konumlar):
        if t == 'Neg':
            sonraki = [x[2] for x in konumlar[i+1:]]
            if 'Aor' in sonraki: return bas + 1, 'olumsuz geniş zaman'
            return max(bas, 1), 'olumsuzluk -mA'
        if t in EKIN_ILK and n: return bas + 1, 'ekin ilk hecesi'
        if t == 'Unable' and n: return bas + 1, 'yeterlik olumsuzu'
        if t in ONVURGULU and n and bas > 0:
            if t in ('Cop',) and i > 0 and any(x[2] in ZAMAN_KISI for x in konumlar[:i]): continue
            return bas, f'vurgusuz ek ({t})'
        if t in ('Past','Narr','Cond') and n and i > 0 and konumlar[i-1][2] == 'Zero' and bas > 0:
            return bas, f'ek fiil ({t})'
        if t in ZAMAN_KISI and n:
            sonrasi = konumlar[i+1:]
            if all(x[2] in KISI or x[1] == 0 for x in sonrasi):
                s = low(seg[i][0])
                if t == 'Prog1':
                    return (bas + 1 if s[:1] in TV else bas), '-yor'
                return bas + n, f'zaman eki ({t}) + kişi'
    return pos, 'varsayılan (son hece)'

def fonem_kelime_duzelt(fon, hece):
    """fon: espeak kelime fonemi; hece: 1'den sayılı vurgulu hece, 0 = vurgu yok"""
    f = fon.replace('ˈ', '').replace('ˌ', '')
    if hece == 0: return f
    say = 0
    for i, c in enumerate(f):
        if c in IV:
            say += 1
            if say == hece:
                # ünlüden önceki ünsüzü hecenin başına al (espeak de ˈ'yi hecenin başına koyar)
                return f[:i] + 'ˈ' + f[i:]   # espeak gibi: işaret doğrudan ünlünün önünde
    return fon

SAYI = re.compile(r'\d+')
def normalize(metin):
    return SAYI.sub(lambda m: num2words(int(m.group()), lang='tr'), metin)

KELIME = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşüâîûÂÎÛ’']+")
def duzelt(voice, metin, rapor=None):
    metin = normalize(metin)
    sonuc = []
    for cumle in voice.phonemize(metin):
        s = ''.join(cumle)
        parcalar = re.split(r'(\s+)', s)
        fkel = [i for i, p in enumerate(parcalar) if p.strip() and any(c in IV for c in p)]
        sonuc.append((s, parcalar, fkel))
    kelimeler = KELIME.findall(metin)
    tum = sum(len(x[2]) for x in sonuc)
    if tum != len(kelimeler):
        if rapor is not None: rapor.append(f'eşleşmedi: {tum} fonem kelimesi / {len(kelimeler)} kelime')
        return [x[0] for x in sonuc]
    k = 0; out = []
    for s, parcalar, fkel in sonuc:
        for j, idx in enumerate(fkel):
            w = kelimeler[k]; k += 1
            sonda = bool(re.search(r'[,.!?;:]$', parcalar[idx])) or j == len(fkel) - 1
            hece, neden = kural(w, cumle_basi=(j == 0), sonda=sonda)
            if hece is None or nv(w) < 2 and hece != 0: continue
            if hece and sum(1 for c in parcalar[idx] if c in IV) != nv(w):
                if rapor is not None: rapor.append(f'{w}: atlandı (ünlü sayısı tutmuyor)')
                continue
            # noktalama fonemin sonunda olabilir
            m = re.match(r'(.*?)([,.!?;:…]*)$', parcalar[idx])
            yeni = fonem_kelime_duzelt(m.group(1), hece) + m.group(2)
            if rapor is not None and yeni != parcalar[idx]:
                rapor.append(f'{w}: {parcalar[idx]} → {yeni}  [{neden}]')
            parcalar[idx] = yeni
        out.append(''.join(parcalar))
    return out

# ---- 2. RTÜK telaffuz sözlüğü: uzun ünlüler ----
RV = 'aeıioöuüâîûéAEIİOÖUÜÂÎÛÉ'
UZUN = {}
try:
    for r in csv.DictReader(open('/home/claude/rtuk/rtuk_telaffuz_sozlugu.tsv', encoding='utf-8'), delimiter='\t'):
        k = low(r['kelime'].strip()); t = r['telaffuz'].strip()
        if ' ' in k or ':' not in t or ' ' in t: continue
        bayrak = []
        for i, c in enumerate(t):
            if c in RV: bayrak.append(False)
            elif c == ':' and bayrak: bayrak[-1] = True
        if len(bayrak) == nv(k): UZUN.setdefault(k, bayrak)   # hece sayısı yazımla aynı olanlar
except FileNotFoundError: pass

def uzun_bayrak(kelime):
    w = low(re.split(r"[’']", kelime)[0])
    if w in UZUN: return UZUN[w]
    ps = AN.analyze(kelime.replace("’", "'"))
    if ps and ps[0]:
        lem = low(ps[0][0].lemma)
        if ps[0][0].pos == 'Verb' and lem.endswith(('mak', 'mek')): lem = lem[:-3]
        if lem in UZUN and w.startswith(lem[:-1]): return UZUN[lem]
    return None

def uzun_uygula(fon, bayrak):
    out = []; say = 0
    for c in fon:
        out.append(c)
        if c in IV:
            if say < len(bayrak) and bayrak[say]: out.append('ː')
            say += 1
    return ''.join(out).replace('ːː', 'ː')

AE_DUZELT = {'anne'}   # espeak'in yanlış açık e (æ) verdiği kökler; dinledikçe eklenir

def tam_duzelt(voice, metin, rapor=None, uzun=True, acik_e=True):
    """vurgu + RTÜK uzun ünlüler + æ→e"""
    metin = normalize(metin)
    satirlar = duzelt(voice, metin, rapor)
    if not (uzun or acik_e): return satirlar
    kelimeler = KELIME.findall(metin); k = 0; out = []
    for s in satirlar:
        parcalar = re.split(r'(\s+)', s)
        for i, p in enumerate(parcalar):
            if not (p.strip() and any(c in IV for c in p)): continue
            w = kelimeler[k] if k < len(kelimeler) else ''; k += 1
            yeni = p
            if acik_e and w and 'æ' in yeni:
                kk = low(re.split(r"[’']", w)[0])
                if any(kk.startswith(r) for r in AE_DUZELT): yeni = yeni.replace('æ', 'e')
            if uzun and w:
                b = uzun_bayrak(w)
                if b: yeni = uzun_uygula(yeni, b)
            if rapor is not None and yeni != p and 'ː' in yeni and 'ː' not in p:
                rapor.append(f'{w}: uzun ünlü {p} → {yeni}')
            parcalar[i] = yeni
        out.append(''.join(parcalar))
    return out

# ---- 3. Şapka (^) kuralı: k, g, l'den sonra â/û inceltme işaretidir, uzunluk değil ----
INCE = {'k': 'kj', 'ɡ': 'ɟ', 'g': 'ɟ', 'ɫ': 'l'}
# k/g/l'den sonra gelse de şapkanın inceltme değil UZUNLUK gösterdiği kelimeler (kök)
SAPKA_UZUN = {'kâle': [True, False]}
for _k, _b in SAPKA_UZUN.items(): UZUN[_k] = _b
ekle('kâle', 1)
KOKSABIT.add('kâle')

def sapka_uygula(fon, kelime):
    w = low(re.split(r"[’']", kelime)[0])
    if any(w.startswith(k) for k in SAPKA_UZUN): return fon
    hedef = []; say = 0
    for i, ch in enumerate(w):
        if ch in TV:
            if ch in 'âû' and i > 0 and w[i-1] in 'kgl': hedef.append(say)
            say += 1
    if not hedef: return fon
    f = list(fon); say = 0
    for i, c in enumerate(f):
        if c in IV:
            if say in hedef:
                j = i - 1
                while j >= 0 and f[j] in 'ːˈˌ': j -= 1
                if j >= 0 and f[j] == 'k':                       # ince k: model 'c'yi az gördüğü için k(ː)+j
                    if i > 0 and f[i-1] == 'ˈ': f[i-1] = 'jˈ'
                    else: f[i] = 'j' + f[i]
                elif j >= 0 and f[j] in INCE: f[j] = INCE[f[j]]
            say += 1
    return ''.join(f)

def uzun_uygula(fon, bayrak):          # 2. sürüm: model uzunluğu az duyuruyor, çift işaret
    out = []; say = 0
    for c in fon:
        if c == 'ː': continue
        out.append(c)
        if c in IV:
            if say < len(bayrak) and bayrak[say]: out.append('ːː')
            say += 1
    return ''.join(out)

# Dinleme testleriyle seçilen kelimeye özel fonem düzeltmeleri (kök: (eski, yeni))
FONEM_OZEL = {'kâbe': ('aːːb', 'aːːbː'),   # Kâbe: b 'v'ye kaymasın
              'dükkân': ('kːja', 'kcæ'), 'dükkan': ('kːa', 'kcæ')}   # dükkân: uzatma yok, 2. k ve a yumuşak (Afife seçti)
for _w in ('dükkân', 'dükkan'): ekle(_w, 1); KOKSABIT.add(_w)   # vurgu ilk hecede, eklerde de

_eski_tam = tam_duzelt
def tam_duzelt(voice, metin, rapor=None, uzun=True, acik_e=True):
    satirlar = _eski_tam(voice, metin, rapor, uzun, acik_e)
    kelimeler = KELIME.findall(normalize(metin)); k = 0; out = []
    for s in satirlar:
        parcalar = re.split(r'(\s+)', s)
        for i, p in enumerate(parcalar):
            if not (p.strip() and any(c in IV for c in p)): continue
            w = kelimeler[k] if k < len(kelimeler) else ''; k += 1
            if w:
                y = sapka_uygula(p, w)
                kk = low(re.split(r"[’']", w)[0])
                for kok_, (eski_, yeni_) in FONEM_OZEL.items():
                    if kk.startswith(kok_): y = y.replace(eski_, yeni_, 1)
                if rapor is not None and y != p: rapor.append(f'{w}: şapka/inceltme {p} → {y}')
                parcalar[i] = y
        out.append(''.join(parcalar))
    return out
