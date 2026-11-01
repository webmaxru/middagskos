"""Måler tekstkontrast slik leseren ser den: fargen mot bakgrunnene bak teksten, ikke bare mot egen bakgrunn.

Hvert synlig tekstelement får bakgrunner fra forfedrene (nærmeste dekkende farge, og alle fargestopp i gradienter,
også de gjennomsiktige som lar fargen under skinne gjennom). Kontrasten må holde for hvert fargestopp, ikke bare
for et gjennomsnitt. Et gradientlag teller bare der det faktisk males: ``background-size/-position/-repeat/-origin/
-clip`` avgjør om laget ligger bak selve teksten (en 6 px stripe øverst på et kort gjelder ikke teksten lenger ned).
Sidens fastlåste «blobber» bak innholdet (``body::before``) er med, hver for seg: de ligger i hvert sitt hjørne, så å
stable alle med full styrke over hverandre ville målt noe leseren aldri ser.
"""

TERSKEL = 4.5

_JS = r"""
(opsjoner) => {
  const { terskel, nokkel } = opsjoner;
  const lerret = document.createElement('canvas');
  lerret.width = lerret.height = 1;
  const tegn = lerret.getContext('2d', { willReadFrequently: true });
  const FARGER = /(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\((?:[^()]|\([^()]*\))*\)/gi;
  const HOPP = new Set(['OPTION', 'OPTGROUP', 'SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'TITLE', 'META', 'LINK', 'CANVAS']);
  const STYR = 'input:not([type=checkbox]):not([type=radio]):not([type=hidden]):not([type=button]):not([type=submit]), select, textarea';
  const stil = (el, pseudo) => getComputedStyle(el, pseudo);

  const rgba = (s) => {
    s = s.trim().toLowerCase();
    const m = s.match(/^rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:\s*[,/]\s*([\d.]+)(%?))?\s*\)$/);
    if (m) return [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : (m[5] ? +m[4] / 100 : +m[4])];
    if (s === 'transparent') return [0, 0, 0, 0];
    tegn.clearRect(0, 0, 1, 1);
    tegn.fillStyle = '#010203';
    tegn.fillStyle = s;
    tegn.fillRect(0, 0, 1, 1);
    const d = tegn.getImageData(0, 0, 1, 1).data;
    return [d[0], d[1], d[2], d[3] / 255];
  };
  const over = (f, b) => [0, 1, 2].map((i) => f[3] * f[i] + (1 - f[3]) * b[i]);
  const lin = (c) => { c /= 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; };
  const lum = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  const forhold = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const noekkel = (c) => c.map((v) => Math.round(v)).join(',');
  const farge = (c) => `rgb(${c.map((v) => Math.round(v)).join(', ')})`;

  const deltTopp = (s) => {
    const ut = []; let dybde = 0, start = 0;
    for (let i = 0; i < s.length; i++) {
      if (s[i] === '(') dybde++;
      else if (s[i] === ')') dybde--;
      else if (s[i] === ',' && dybde === 0) { ut.push(s.slice(start, i).trim()); start = i + 1; }
    }
    ut.push(s.slice(start).trim());
    return ut.filter(Boolean);
  };
  // Rektangler er {v, o, h, n} = venstre, øverst, høyre, nederst i vinduskoordinater.
  const kasse = (r, cs, hva) => {
    const mal = (...n) => n.map((k) => parseFloat(cs[k]) || 0);
    const [bv, bo, bh, bn] = mal('borderLeftWidth', 'borderTopWidth', 'borderRightWidth', 'borderBottomWidth');
    const [pv, po, ph, pn] = mal('paddingLeft', 'paddingTop', 'paddingRight', 'paddingBottom');
    if (hva === 'border-box') return { v: r.left, o: r.top, h: r.right, n: r.bottom };
    if (hva === 'content-box') return { v: r.left + bv + pv, o: r.top + bo + po, h: r.right - bh - ph, n: r.bottom - bn - pn };
    return { v: r.left + bv, o: r.top + bo, h: r.right - bh, n: r.bottom - bn };
  };
  const enhet = (s, helhet) => {
    s = (s || '').trim();
    if (s.endsWith('%')) return parseFloat(s) / 100 * helhet;
    if (s.endsWith('px')) return parseFloat(s);
    return s === '0' ? 0 : NaN;
  };
  const velg = (verdi, i) => { const l = deltTopp(verdi); return l[i % l.length]; };
  // Der gradientlag nummer i faktisk males. Alt som ikke kan tolkes regnes som «hele beskjæringsboksen».
  const omrade = (cs, rect, i) => {
    const o = kasse(rect, cs, velg(cs.backgroundOrigin, i));
    const k = kasse(rect, cs, velg(cs.backgroundClip, i));
    const [sb = 'auto', sh = 'auto'] = velg(cs.backgroundSize, i).split(/\s+/);
    const W = o.h - o.v, H = o.n - o.o;
    const bredde = /^(auto|cover|contain)$/.test(sb) ? W : enhet(sb, W);
    const hoyde = /^(auto|cover|contain)$/.test(sh) ? H : enhet(sh, H);
    const rep = velg(cs.backgroundRepeat, i).split(/\s+/);
    const gx = (rep[0] === 'repeat-x' ? 'repeat' : rep[0] === 'repeat-y' ? 'no-repeat' : rep[0]) !== 'no-repeat';
    const gy = (rep[0] === 'repeat-y' ? 'repeat' : rep[0] === 'repeat-x' ? 'no-repeat' : (rep[1] || rep[0])) !== 'no-repeat';
    const x0 = o.v + enhet(velg(cs.backgroundPositionX, i), W - bredde);
    const y0 = o.o + enhet(velg(cs.backgroundPositionY, i), H - hoyde);
    if ([bredde, hoyde, x0, y0].some(Number.isNaN)) return k;
    return {
      v: gx ? k.v : Math.max(k.v, x0), h: gx ? k.h : Math.min(k.h, x0 + bredde),
      o: gy ? k.o : Math.max(k.o, y0), n: gy ? k.n : Math.min(k.n, y0 + hoyde),
    };
  };
  const skjer = (a, b) => Math.min(a.h, b.h) - Math.max(a.v, b.v) > 0.5 && Math.min(a.n, b.n) - Math.max(a.o, b.o) > 0.5;
  const dekker = (a, b) => a.v <= b.v + 0.5 && a.o <= b.o + 0.5 && a.h >= b.h - 0.5 && a.n >= b.n - 0.5;

  // Lag nedenfra og opp: bakgrunnsfargen, så bildene bakfra. Hvert lag har en liste med mulige farger (stopp) og
  // området det males i (null = hele elementet).
  const lagFra = (cs, rect) => {
    const lag = []; let ukjent = false;
    const bf = rgba(cs.backgroundColor);
    if (bf[3] > 0) lag.push({ stopp: [bf], omrade: null });
    const bilder = cs.backgroundImage === 'none' ? [] : deltTopp(cs.backgroundImage);
    for (let i = bilder.length - 1; i >= 0; i--) {
      if (/^(?:repeating-)?(?:linear|radial|conic)-gradient\(/i.test(bilder[i])) {
        const stopp = (bilder[i].match(FARGER) || []).map(rgba);
        if (stopp.length) lag.push({ stopp, omrade: omrade(cs, rect, i) }); else ukjent = true;
      } else if (!/^url\(\s*["']?data:image\/svg/i.test(bilder[i])) ukjent = true;
    }
    return { lag, ukjent };
  };
  const leggPaa = (kand, stopp) => {
    const ut = new Map();
    for (const k of kand) for (const s of stopp) { const c = over(s, k); ut.set(noekkel(c), c); }
    return [...ut.values()];
  };
  const forene = (...lister) => {
    const ut = new Map();
    for (const l of lister) for (const c of l) ut.set(noekkel(c), c);
    return [...ut.values()];
  };
  // Legger lagene oppå kandidatene, men bare de som ligger bak minst ett av tekstrektanglene. Dekker et lag ikke
  // alle rektanglene, er også «uten laget» en mulig bakgrunn.
  const paaLag = (kand, lag, rekter) => {
    for (const l of lag) {
      if (l.omrade && !rekter.some((q) => skjer(l.omrade, q))) continue;
      const med = leggPaa(kand, l.stopp);
      kand = !l.omrade || rekter.every((q) => dekker(l.omrade, q)) ? med : forene(kand, med);
    }
    return kand;
  };
  const bland = (kand, bak, op) => {
    const ut = new Map();
    for (const k of kand) for (const b of bak) { const c = [0, 1, 2].map((i) => op * k[i] + (1 - op) * b[i]); ut.set(noekkel(c), c); }
    return [...ut.values()];
  };
  const begrens = (kand) => {
    if (kand.length <= 400) return kand;
    const sortert = [...kand].sort((a, b) => lum(a) - lum(b));
    return Array.from({ length: 400 }, (_, i) => sortert[Math.round(i * (sortert.length - 1) / 399)]);
  };

  const lagMinne = new Map();
  const egneLag = (el) => {
    if (!lagMinne.has(el)) lagMinne.set(el, lagFra(stil(el), el.getBoundingClientRect()));
    return lagMinne.get(el);
  };
  const bak = (el, rekter) => {
    const forelder = el.parentElement ? bak(el.parentElement, rekter) : { kand: [[255, 255, 255]], ukjent: false, opasitet: 1 };
    const cs = stil(el);
    const egen = egneLag(el);
    let kand = paaLag(forelder.kand, egen.lag, rekter);
    let ukjent = egen.ukjent;
    if (el === document.documentElement) {
      const blobber = stil(document.body, '::before');
      if (blobber.content !== 'none' && blobber.display !== 'none') {
        const b = lagFra(blobber, { left: 0, top: 0, right: innerWidth, bottom: innerHeight });
        const grunn = kand;
        kand = forene(grunn, ...b.lag.map((l) => leggPaa(grunn, l.stopp)));
        ukjent = ukjent || b.ukjent;
      }
    }
    const op = parseFloat(cs.opacity);
    if (op < 1 && el.parentElement) kand = bland(kand, forelder.kand, op);
    return { kand: begrens(kand), ukjent: forelder.ukjent || ukjent, opasitet: forelder.opasitet * (el.parentElement ? op : 1) };
  };

  const synlig = (el) => {
    if (!el.checkVisibility({ checkVisibilityCSS: true, contentVisibilityAuto: true })) return false;
    const r = el.getBoundingClientRect();
    return r.width >= 2 && r.height >= 2;
  };
  const harTekst = (el) => [...el.childNodes].some((n) => n.nodeType === 3 && /[\p{L}\p{N}]/u.test(n.textContent));
  const tekstRekter = (el) => {
    const ut = [];
    for (const n of el.childNodes) {
      if (n.nodeType !== 3 || !/[\p{L}\p{N}]/u.test(n.textContent)) continue;
      const omfang = document.createRange();
      omfang.selectNodeContents(n);
      for (const q of omfang.getClientRects()) if (q.width > 0 && q.height > 0) ut.push({ v: q.left, o: q.top, h: q.right, n: q.bottom });
    }
    return ut;
  };
  const sti = (el) => {
    const d = [];
    for (let e = el; e && e !== document.body && d.length < 3; e = e.parentElement)
      d.unshift(e.localName + (e.id ? '#' + e.id : '') + [...e.classList].slice(0, 2).map((k) => '.' + k).join(''));
    return d.join(' > ');
  };
  const nokler = (el) => nokkel.filter((s) => { try { return el.closest(s) !== null; } catch (_) { return false; } });

  const resultat = [], ukjentSti = [];
  const maal = (el, fgStreng, alfa, bg, art, tekst) => {
    const fg = rgba(fgStreng);
    fg[3] *= alfa * bg.opasitet;
    let verst = null;
    for (const b of bg.kand) {
      const f = fg[3] >= 1 ? fg.slice(0, 3) : over(fg, b);
      const r = forhold(f, b);
      if (!verst || r < verst.r) verst = { r, f, b };
    }
    if (bg.ukjent) ukjentSti.push(sti(el));
    resultat.push({
      sti: sti(el), art, tekst: tekst.replace(/\s+/g, ' ').trim().slice(0, 48), forhold: Math.round(verst.r * 100) / 100,
      tekstfarge: farge(verst.f), bakgrunn: farge(verst.b), bakgrunner: bg.kand.length, nokler: nokler(el),
    });
  };

  for (const el of document.body.querySelectorAll('*')) {
    if (HOPP.has(el.tagName.toUpperCase()) || el instanceof SVGElement || !synlig(el) || el.closest(':disabled')) continue;
    const cs = stil(el);
    const r = el.getBoundingClientRect();
    const elementrekt = { v: r.left, o: r.top, h: r.right, n: r.bottom };
    const fyll = cs.getPropertyValue('-webkit-text-fill-color') || cs.color;
    if (el.matches(STYR)) {
      const innhold = kasse(r, cs, 'content-box');
      const bg = bak(el, [innhold.h - innhold.v > 1 && innhold.n - innhold.o > 1 ? innhold : elementrekt]);
      if (el.tagName === 'SELECT' || el.value !== '') maal(el, fyll, 1, bg, 'verdi', el.tagName === 'SELECT' ? el.selectedOptions[0]?.textContent ?? '' : el.value);
      else if (el.placeholder) {
        const ph = stil(el, '::placeholder');
        maal(el, ph.color, parseFloat(ph.opacity), bg, 'plassholder', el.placeholder);
      }
    } else if (harTekst(el)) {
      const rekter = tekstRekter(el);
      maal(el, fyll, 1, bak(el, rekter.length ? rekter : [elementrekt]), 'tekst',
        [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(' '));
    }
    for (const p of ['::before', '::after']) {
      const ps = stil(el, p);
      if (ps.content === 'none' || ps.content === 'normal' || ps.display === 'none' || ps.visibility !== 'visible') continue;
      if (!(/counter\(/.test(ps.content) || /[\p{L}\p{N}]/u.test(ps.content))) continue;
      const bg = bak(el, [elementrekt]);
      const egen = lagFra(ps, r);
      maal(el, ps.color, 1, { kand: paaLag(bg.kand, egen.lag, [elementrekt]), ukjent: bg.ukjent || egen.ukjent, opasitet: bg.opasitet },
        'pseudo' + p, ps.content);
    }
  }

  const dekning = Object.fromEntries(nokkel.map((s) => [s, resultat.filter((r) => r.nokler.includes(s)).length]));
  return {
    antall: resultat.length, dekning, ukjent: [...new Set(ukjentSti)],
    feil: resultat.filter((r) => r.forhold < terskel),
    lavest: [...resultat].sort((a, b) => a.forhold - b.forhold).slice(0, 6),
    tema: document.documentElement.dataset.theme || null,
  };
}
"""


def mal(side, nokkel=(), terskel: float = TERSKEL) -> dict:
    """Måler alle synlige tekster på siden slik den ser ut nå. ``nokkel``: velgere som må ha minst én måling."""
    return side.evaluate(_JS, {"terskel": terskel, "nokkel": list(nokkel)})


def beskriv(m: dict) -> str:
    """Lesbar oppsummering av målingene som ikke holder, med fargene og kontrasten."""
    return "\n".join(f"  {f['forhold']:>5} < {TERSKEL}  {f['art']:<14} {f['sti']}  «{f['tekst']}»  "
                     f"{f['tekstfarge']} på {f['bakgrunn']}" for f in m["feil"])
