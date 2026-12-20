#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Checker DETERMINISTA de reglas de PLANTILLA para electricistaculiacanpro.mx.

Convierte en comprobaciones mecanicas (grep/parseo, sin juicio) las reglas de
REGLAS.md que hoy dependian de que un revisor LLM "recordara leerlas" (seo, movil,
a11y, perf, links). Lo subjetivo (contraste, intencion de busqueda, similitud de
doorways, calidad de copy) NO esta aqui: se queda en los revisores LLM.

Solo LEE disco y parsea archivos locales. Sin red, sin servidor. Solo REPORTA.
Salida DETERMINISTA: idéntica entre corridas (los hallazgos se ordenan de forma
estable antes de asignar ids).

Emite a stdout SOLO el JSON comun de hallazgos:
  {"hallazgos":[{"id":"plt-001","archivo":"ruta","linea":0,
                 "severidad":"alta|media|baja","categoria":"seo|movil|a11y|perf|links",
                 "descripcion":"...","fix_sugerido":"..."}]}

Reglas mecanicas (todas ancladas en REGLAS.md):
  1. links  (alta)  Enlace/recurso interno (href/src/srcset) a archivo inexistente
                    en disco y sin redirect que lo cubra.            (8a747e6e, f8c72299)
  2. seo    (alta)  og:image / twitter:image apuntando a archivo inexistente.
                                                          (590d3e4a, f8c72299, 26cf9939)
  3. seo    (alta)  aggregateRating / Review self-serving en paginas de /blog/. (08a95902)
  4. seo    (media) Email contaminado de otra plantilla (dominio con "plomero").
  5. a11y   (media) #exit-intent-popup sin role=dialog / aria-modal / aria-labelledby,
                    o su titulo sin id="exit-popup-title".              (a11y-302)
  6. perf   (media) Mas de UNA <img> con fetchpriority="high" (compiten por el LCP).
                                                            (perf-202/203/204)
  7. perf   (media) <img loading="eager"> que NO es el hero (sin fetchpriority=high)
                    ni el logo del nav -> debe ir loading="lazy".       (perf-301..314)
  8. perf   (media) <img> sin width y/o height (CLS).                    (bd9ccadf)
  9. movil  (media) Paridad CSS: una regla critica presente en algun styles*.css pero
                    ausente en otro (los 3 deben tener la misma regla). (f44ef39f + reinc.)
 10. movil  (baja)  <table> sin envoltura <div class="table-wrapper"> (mitigado por el
                    fallback CSS global, por eso baja).                 (f44ef39f)
 11. perf   (baja)  theme-color == #0066cc (placeholder prohibido); o pagina indexable
                    sin meta theme-color alguna.                   (bd9ccadf, fdc89c6c)
 12. links  (alta)  Telefono NO canonico: cualquier wa.me/<digitos>, tel:<...> o
                    "telephone":"<...>" cuyo numero (solo digitos) no sea 526674787021
                    ni 6674787021 (wa.me: 526674787021 / 6674787021, WhatsApp
                    cambiado el 19-oct-2026). Caza el placeholder 6677890000, el corrupto
                    526676674787021 y el tel sin +52.                 (2026-06-17)
 13. seo    (media) Overclaim "certificada/certificacion CFE" o "certificado oficial"+
                    "cfe": solo una UVIE acreditada certifica; nosotros entregamos
                    constancia/a norma NOM-001-SEDE.                  (2026-06-17)
 14. perf   (baja)  Referencia a main.js sin minificar (debe ser main.min.js). (2026-06-17)
 18. movil  (media) Página con markup class="floating-btn ..." pero SIN la regla CSS
                    `.floating-btn{` en su <style> inline -> los botones flotantes CTA
                    se renderizan static/diminutos (CSS critico inline no propagado, misma
                    familia que .sr-only / .hero-cta-buttons).        (2026-06-20)
 19. seo    (alta)  Badge de stats con label "Meses garantía" (markup partido) contradice
                    el estándar "30 a 90 días" del hero/schema.        (2026-06-21)
 20. seo    (alta)  Incoherencia de nombre de colonia: el nombre del <title> ("Electricista
                    en <X>, Culiacán") aparece en el MISMO documento con distinta acentuación
                    o caja de preposición (misma colonia escrita de 2 maneras). Solo páginas
                    indexables de colonia (no el hub).                 (2026-06-21)
 21. a11y   (media) Botón hamburguesa <button class="mobile-menu-btn"> sin aria-expanded
                    y/o aria-controls (la home index.html SÍ los tiene). Misma familia de
                    "deriva de ARIA/CSS crítico vs homepage" (.sr-only/.hero-cta-buttons/
                    .floating-btn). Solo marca HTML con el botón.       (2026-06-21)
 22. contenido(media) Claim "30-60 min" INCONDICIONAL en SERVICIO agendable (hero feature span,
                    H3 de beneficio o meta/og/twitter description). Allowlist = despacho/
                    emergencia. La promesa de llegada va SOLO en emergencia. (2026-06-22)
 23. contenido(media) Claim "30-60 min" en BLOG no-emergencia: hero feature span literal
                    <span>Llegamos en 30-60 min</span> en blog/<slug>/index.html cuyo slug NO
                    está en la allowlist de emergencia. El check 22 solo mira servicios/, así
                    que el blog escapaba (5 blogs regresaron el 2026-06-22).   (2026-06-22)
 24. seo    (media) "priceRange":"<dígitos>" con valor NUMÉRICO crudo (p.ej. "18270") en vez
                    del formato schema.org ($, $$, $$$, $$$$).                 (2026-06-22)
 26. seo    (media) GPS inconsistente: meta geo.position y JSON-LD GeoCoordinates difieren
                    en más de 0.01 grado. Solo páginas en servicios/.           (2026-06-26)
 27. seo    (media) Logo en JSON-LD con asset incorrecto (logo-512.png/webp en vez de
                    electricista-culiacan-pro-logo.webp).                        (2026-06-26)
 28. contenido(media) Precio visible en body HTML ($N,NNN) fuera de <script>/<style>/JSON-LD.
                    NEGOCIO.md prohíbe precios en el cuerpo visible.            (2026-06-26)
 29. perf    (media) JS duplicado: IIFE inline (function() en <script> no-JSON-LD) Y TAMBIÉN
                    <script src="main.min.js"> en la misma página → listener del menú duplicado
                    → toggle roto. Los dos patrones son mutuamente excluyentes.  (2026-06-27)
 30. contenido(media) Popup exit-intent con ortografía rota heredada de plantilla: '>Espera!</h3>'
                    (falta ¡), 'Tienes una emergencia' sin ¿ de apertura, o 'Contactanos' sin tilde
                    (debe ser 'Contáctanos'). Detectado en 15 servicios (2026-06-28), 18 servicios+hub
                    (2026-06-29 lote 1) y 16 colonias indexables (2026-06-29 lote 2). Solo páginas
                    con popup presente (id="exit-intent-popup"). Corrección correcta: re.sub con
                    lookbehind (?<!¿) para evitar doble-¿ (bug de cascada, ver REPLACE-CASCADA).
                                                                                    (2026-06-29)
"""
import os
import re
import json
import glob
import unicodedata
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # raiz del repo
BASE = "https://electricistaculiacanpro.mx"

# Telefono canonico UNICO del sitio (solo digitos). Se aceptan dos formas:
# con lada nacional 52 (526674787021, p.ej. wa.me/tel/JSON-LD) y sin ella
# (6674787021, p.ej. un tel: nacional). Cualquier otro numero = fuga/placeholder/
# corrupcion. Patrones malos vistos el 2026-06-17: placeholder de plantilla
# 6677890000, corrupto por digitos duplicados 526676674787021, tel sin +52.
PHONE_CANONICAL = {"526674787021", "6674787021"}
# 19-oct-2026: UN solo número (667 478 7021) para WhatsApp (wa.me) y llamadas (tel:/telephone)
WA_CANONICAL = {"526674787021", "6674787021"}

# Directorios que NUNCA son paginas servidas del sitio (mismo criterio que
# check-indexabilidad.py).
SKIP_DIRS = ("/node_modules/", "/.git/", "/partials/", "/docs/", "/.netlify/",
             "/reivision de sitio/", "/site-check/", "/keyword-volume-tool/",
             "/mcp-local-seo/", "/scripts/")

# Extensiones que son RECURSOS en disco (un href/src a esto debe existir tal cual).
RESOURCE_EXT = (".css", ".js", ".mjs", ".webp", ".png", ".jpg", ".jpeg", ".gif",
                ".svg", ".ico", ".webmanifest", ".json", ".xml", ".pdf", ".txt",
                ".woff", ".woff2", ".ttf", ".otf", ".mp4", ".webm", ".avif")

# ---------------------------------------------------------------- hallazgos
_findings = []  # se ordenan y se les asigna id al final (determinismo)


def add(sev, archivo, categoria, desc, fix):
    _findings.append({
        "archivo": archivo, "linea": 0, "severidad": sev,
        "categoria": categoria, "descripcion": desc, "fix_sugerido": fix,
    })


def rel(p):
    return os.path.relpath(p, ROOT).replace(os.sep, "/")


def read(p):
    try:
        return open(p, encoding="utf-8", errors="replace").read()
    except OSError:
        return ""


# ---------------------------------------------------------------- redirects (para no
# marcar como roto un enlace que Netlify resuelve via 301/200 rewrite)
def _mk_redirect(frm, status):
    if frm.endswith("*"):
        return (frm[:-1], True, status)   # "/foo/*" -> prefijo "/foo/"
    return (frm, False, status)


def load_redirects():
    rules = []  # (prefijo_o_ruta, es_prefijo, status)
    rp = os.path.join(ROOT, "_redirects")
    if os.path.isfile(rp):
        for line in read(rp).splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = s.split()
            if len(parts) < 2:
                continue
            status = parts[-1] if parts[-1].isdigit() else "301"
            rules.append(_mk_redirect(parts[0], status))
    nt = os.path.join(ROOT, "netlify.toml")
    if os.path.isfile(nt):
        txt = read(nt)
        for blk in re.split(r"\[\[redirects\]\]", txt)[1:]:
            mf = re.search(r'from\s*=\s*"([^"]+)"', blk)
            ms = re.search(r'status\s*=\s*(\d+)', blk)
            if mf:
                rules.append(_mk_redirect(mf.group(1), ms.group(1) if ms else "301"))
    return rules


def redirect_covers(path, rules):
    """True solo si una regla ESPECIFICA reescribe/redirige el path a un destino real
    (2xx/3xx). Se ignoran: el comodin raiz "/" (demasiado amplio) y las reglas 4xx/5xx
    como el fallback `/* -> /404.html 404` (que ES el caso de enlace roto, no lo tapa)."""
    for pref, is_prefix, status in rules:
        if status[:1] in ("4", "5"):
            continue
        if is_prefix and pref in ("", "/"):
            continue  # catch-all: no cuenta como redirect intencional de un enlace
        if is_prefix:
            if path.startswith(pref):
                return True
        elif path == pref:
            return True
    return False


# ---------------------------------------------------------------- helpers de parseo
def attr(tag, name):
    m = re.search(name + r'\s*=\s*["\']([^"\']*)["\']', tag, re.I)
    return m.group(1) if m else None


def imgs(t):
    return re.findall(r'<img\b[^>]*>', t, re.I)


def is_stub(t):
    return bool(re.search(r'<meta[^>]*http-equiv=["\']refresh["\']', t, re.I))


def has_noindex(t):
    for m in re.finditer(r'<meta[^>]*name=["\'](?:robots|googlebot)["\'][^>]*>', t, re.I):
        c = re.search(r'content=["\']([^"\']*)["\']', m.group(0), re.I)
        if c and "noindex" in c.group(1).lower():
            return True
    return False


# ---------------------------------------------------------------- nombre de colonia
# (check 20: incoherencia interna title vs cuerpo). Preposiciones/artículos cuya
# CAPITALIZACIÓN sí distingue grafías ("De San Miguel" vs "de San Miguel"): un cambio
# SOLO en estas palabras = misma colonia escrita de 2 maneras (no es un nombre distinto).
_PREPS = {"de", "del", "la", "las", "los", "y", "el", "san", "santa"}


def _strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def _accent_variant(a, b):
    """True si a y b son la MISMA palabra/frase salvo por las TILDES (insensible a
    mayúsculas): 'Hidraulicos' vs 'Hidráulicos', 'Culiacan' vs 'Culiacán'."""
    return (_strip_accents(a).casefold() == _strip_accents(b).casefold()
            and a.casefold() != b.casefold())


def _prep_case_variant(name, var):
    """True si name y var difieren SOLO en la capitalización de una preposición/artículo
    ('Hacienda Del Valle' vs 'Hacienda del Valle'). NO marca el cambio de caja de una
    palabra de contenido (p.ej. el slug en minúsculas 'bachigualato' vs 'Bachigualato')."""
    nw, vw = name.split(), var.split()
    if len(nw) != len(vw):
        return False
    cambio_prep = False
    for a, b in zip(nw, vw):
        if a == b:
            continue
        if a.casefold() != b.casefold():
            return False  # palabra realmente distinta (o diff de tilde, va por otro lado)
        if _strip_accents(a).casefold() not in _PREPS:
            return False  # difiere la caja de una palabra de contenido -> no se marca
        cambio_prep = True
    return cambio_prep


def _colonia_title_name(t):
    """Nombre de colonia del <title> 'Electricista en <NOMBRE>, Culiacán | ...' (la parte
    tras 'Electricista en ' y hasta la primera coma). None si no calza el patrón."""
    m = re.search(r'<title>\s*Electricista en (.+?),', t, re.I)
    return m.group(1).strip() if m else None


def _colonia_body_variants(t, name):
    """Ocurrencias en el documento de una frase con la MISMA secuencia de palabras que
    `name` ignorando tildes/caja, que normalizada (sin tildes, casefold) coincide con name."""
    words = name.split()
    if not words:
        return set()

    def wpat(w):
        out = []
        for ch in w:
            base = _strip_accents(ch)
            out.append(r"[^\s,<>]" if base.isalpha() else re.escape(ch))
        return "".join(out)

    pat = (r'(?<![A-Za-zÀ-ÿ])' + r'\s+'.join(wpat(w) for w in words)
           + r'(?![A-Za-zÀ-ÿ])')
    target = _strip_accents(name).casefold()
    out = set()
    for m in re.finditer(pat, t):
        v = m.group(0)
        # 20-dic-2026: "La Campiña" dentro de "Colinas de la Campiña" es OTRA colonia (nombre más
        # largo), no una mala grafía. Si el nombre empieza con artículo en minúscula y va pegado a
        # "de"/"del", es parte de un nombre compuesto: no cuenta como variante.
        if v[:1].islower() and name[:1].isupper() and re.search(r'(?i)\bdel?\s+$', t[max(0, m.start() - 5):m.start()]):
            continue
        if _strip_accents(v).casefold() == target:
            out.add(v)
    return out


# ---------------------------------------------------------------- recoleccion de paginas
def collect_pages():
    pages = []
    for dirpath, dirnames, files in os.walk(ROOT):
        dn = "/" + os.path.relpath(dirpath, ROOT).replace(os.sep, "/") + "/"
        if any(s in dn for s in SKIP_DIRS):
            dirnames[:] = []
            continue
        for fn in files:
            if not fn.endswith(".html"):
                continue
            if fn.endswith(".min.html") or ".backup" in fn:
                continue
            pages.append(os.path.join(dirpath, fn))
    pages.sort()
    return pages


# ---------------------------------------------------------------- mapeo enlace -> disco
def resolve_to_disk(value, page_dir):
    """Devuelve (ruta_disco_o_None, url_path_normalizada) para un href/src interno.
    None en ruta -> no es un enlace interno verificable (externo/anchor/etc.)."""
    v = value.strip()
    if not v:
        return None, None
    low = v.lower()
    if (low.startswith(("http://", "https://", "//", "mailto:", "tel:", "#",
                        "data:", "javascript:", "sms:", "geo:"))):
        return None, None
    # quitar query y fragmento
    clean = v.split("#")[0].split("?")[0]
    if not clean:
        return None, None
    # ruta URL normalizada (para redirects): siempre absoluta desde la raiz del sitio
    if clean.startswith("/"):
        disk = os.path.normpath(os.path.join(ROOT, clean.lstrip("/")))
        url_path = clean
    else:
        disk = os.path.normpath(os.path.join(page_dir, clean))
        url_path = "/" + os.path.relpath(disk, ROOT).replace(os.sep, "/")
    # mapear a archivo concreto
    if clean.endswith("/"):
        return os.path.join(disk, "index.html"), url_path
    _, ext = os.path.splitext(disk)
    ext = ext.lower()
    if ext in RESOURCE_EXT or ext in (".html", ".htm"):
        return disk, url_path  # referencia directa a un archivo concreto
    # sin extension y sin slash final: ruta "bonita" -> dir/index.html, luego .html
    cand = os.path.join(disk, "index.html")
    if os.path.isfile(cand):
        return cand, url_path
    if os.path.isfile(disk + ".html"):
        return disk + ".html", url_path
    return cand, url_path  # se reportara como inexistente (index.html del dir)


def _is_template_literal(v):
    """href/src construido dinámicamente en JS (`${...}`) o plantillas (`{{...}}`):
    no es una ruta estática, no se valida como archivo en disco."""
    return "${" in v or "{{" in v


def link_candidates(t):
    """Lista de valores de href/src/srcset del documento."""
    vals = []
    for m in re.finditer(r'(?:href|src)\s*=\s*["\']([^"\']+)["\']', t, re.I):
        if not _is_template_literal(m.group(1)):
            vals.append(m.group(1))
    for m in re.finditer(r'srcset\s*=\s*["\']([^"\']+)["\']', t, re.I):
        for piece in m.group(1).split(","):
            url = piece.strip().split()[0] if piece.strip() else ""
            if url and not _is_template_literal(url):
                vals.append(url)
    return vals


# ================================================================ CHECKS por pagina
def check_page(fpath, t, noindex, redirects):
    r = rel(fpath)
    page_dir = os.path.dirname(fpath)

    # --- 1. enlaces/recursos internos rotos (alta, links)
    seen = set()
    for val in link_candidates(t):
        disk, url_path = resolve_to_disk(val, page_dir)
        if disk is None:
            continue
        key = (disk, url_path)
        if key in seen:
            continue
        seen.add(key)
        if os.path.isfile(disk):
            continue
        if url_path and redirect_covers(url_path, redirects):
            continue  # lo cubre un redirect/rewrite: no es 404
        add("alta", r, "links",
            "Enlace/recurso interno a archivo inexistente: %s" % val,
            "Corregir la ruta a un archivo que exista en disco, o eliminar el enlace; "
            "si la URL depende de un redirect, añadir la regla en _redirects/netlify.toml")

    # --- 2. og:image / twitter:image a archivo inexistente (alta, seo)
    for m in re.finditer(r'<meta\b[^>]*>', t, re.I):
        tag = m.group(0)
        prop = (attr(tag, "property") or attr(tag, "name") or "").lower()
        if prop not in ("og:image", "twitter:image"):
            continue
        content = attr(tag, "content")
        if not content:
            continue
        disk, _ = resolve_to_disk(content, page_dir)
        if disk is None:
            continue  # imagen externa (CDN): no verificable en disco
        if not os.path.isfile(disk):
            add("alta", r, "seo",
                "%s apunta a un archivo inexistente: %s" % (prop, content),
                "Apuntar %s a una imagen que exista en disco (ej. un .webp del repo)" % prop)

    # --- 3. aggregateRating / Review en /blog/ (alta, seo)
    if r.startswith("blog/"):
        if re.search(r'"aggregateRating"', t) or re.search(r'"@type"\s*:\s*"Review"', t):
            add("alta", r, "seo",
                "Schema con aggregateRating/Review self-serving en página de blog",
                "Quitar aggregateRating/Review del JSON-LD del blog (política self-serving "
                "de Google); las reseñas solo en páginas de negocio")

    # --- 4. email/dominio contaminado de otra plantilla (media, seo)
    #        Un email cuyo dominio contiene "plomero" en el sitio de electricista
    #        es una fuga de copy-paste de la plantilla origen.
    m_mail = re.search(r'[\w.%+-]+@[\w.-]*plomero[\w.-]*', t, re.I)
    if m_mail:
        add("media", r, "seo",
            "Email contaminado de otra plantilla (dominio con 'plomero'): %s" % m_mail.group(0),
            "Reemplazar por el email correcto de electricistaculiacanpro.mx")

    # --- 4c. ANTI-FUGA site-wide (alta, contenido): la palabra "plomero" y el GTM del
    #     sitio hermano (GTM-W75CRTX5) JAMÁS deben aparecer aquí. gen-landing solo cubre
    #     la GENERACIÓN; ediciones de colonias/blog no pasaban por ningún guard (port de
    #     infra-009 del plomero, 2026-07-07).
    low_t = t.lower()
    for bad in ("plomero", "gtm-w75crtx5"):
        if bad in low_t:
            add("alta", r, "contenido",
                "FUGA del sitio hermano: la página contiene %r (contaminación de la plantilla origen)" % bad,
                "Eliminar toda mención/tracking del plomero; esta página es del sitio de ELECTRICIDAD")
            break

    # --- 5. exit-intent-popup sin ARIA (media, a11y)
    mp = re.search(r'<div\b[^>]*id=["\']exit-intent-popup["\'][^>]*>', t, re.I)
    if mp:
        tag = mp.group(0)
        falta = []
        if not re.search(r'role=["\']dialog["\']', tag, re.I):
            falta.append('role="dialog"')
        if not re.search(r'aria-modal=["\']true["\']', tag, re.I):
            falta.append('aria-modal="true"')
        if not re.search(r'aria-labelledby=', tag, re.I):
            falta.append('aria-labelledby')
        if not re.search(r'id=["\']exit-popup-title["\']', t, re.I):
            falta.append('título con id="exit-popup-title"')
        if falta:
            add("media", r, "a11y",
                "#exit-intent-popup sin atributos de diálogo modal: falta %s" % ", ".join(falta),
                'Igualar al patrón correcto (index.html): <div id="exit-intent-popup" '
                'role="dialog" aria-modal="true" aria-labelledby="exit-popup-title"> y el '
                '<h3> con id="exit-popup-title"')

    # --- 6/7/8. checks sobre <img>
    img_tags = imgs(t)
    high = 0
    for tag in img_tags:
        is_high = bool(re.search(r'fetchpriority=["\']high["\']', tag, re.I))
        if is_high:
            high += 1
        # 7. loading=eager que no es hero ni logo
        if re.search(r'loading=["\']eager["\']', tag, re.I):
            src = (attr(tag, "src") or "")
            if not is_high and "logo" not in src.lower():
                add("media", r, "perf",
                    "<img> con loading=\"eager\" que no es el hero LCP ni el logo: %s"
                    % (src or tag[:60]),
                    'Cambiar a loading="lazy" (solo el hero con fetchpriority="high" va eager)')
        # 8. sin width y/o height
        if not re.search(r'\bwidth\s*=', tag, re.I) or not re.search(r'\bheight\s*=', tag, re.I):
            src = (attr(tag, "src") or "")
            add("media", r, "perf",
                "<img> sin width y/o height (CLS): %s" % (src or tag[:60]),
                "Declarar width y height explícitos en la imagen para reservar espacio (evitar CLS)")
    # 6. mas de una img high
    if high > 1:
        add("media", r, "perf",
            "%d imágenes con fetchpriority=\"high\" (solo el hero LCP debe llevarlo)" % high,
            "Dejar fetchpriority=\"high\" en UNA sola imagen (el hero); quitarlo del resto")

    # --- 10. tabla sin table-wrapper (baja, movil)
    for tm in re.finditer(r'<table\b', t, re.I):
        start = tm.start()
        window = t[max(0, start - 200):start]
        if "table-wrapper" not in window:
            add("baja", r, "movil",
                "<table> sin envoltura <div class=\"table-wrapper\"> (scroll horizontal móvil)",
                'Envolver la <table> en <div class="table-wrapper"> (patrón establecido); '
                'el fallback CSS global mitiga, pero el wrapper es el patrón correcto')

    # --- 11. theme-color (baja, perf)
    tc_metas = re.findall(r'<meta\b[^>]*name=["\']theme-color["\'][^>]*>', t, re.I)
    if tc_metas:
        for tag in tc_metas:
            val = (attr(tag, "content") or "").strip().lower()
            if val == "#0066cc":
                add("baja", r, "perf",
                    "theme-color usa el placeholder prohibido #0066cc",
                    "Cambiar theme-color al color de marca vigente del sitio (no el placeholder #0066cc)")
    elif not noindex:
        add("baja", r, "perf",
            "Página indexable sin <meta name=\"theme-color\">",
            "Añadir <meta name=\"theme-color\" content=\"#...\"> con el color de marca en el <head>")

    # --- 11b. marca/color: hex off-brand prohibidos (seo)
    # La marca de ESTE sitio es NARANJA + AZUL (la home la usa): naranja #E36414/#F97316/#C2410C
    # y AZUL DE MARCA #1e40af/#0f4fa8/#1a73e8/#0d3f8a. LEGÍTIMOS además: #22c55e (disponibilidad),
    # WhatsApp #25d366/#128c7e, logo Google #4285f4/#ea4335/#34a853/#fbbc05, neutros slate, ámbar
    # de avisos. PROHIBIDO: azules que NO son los de marca, morado, rojo y verde decorativo (se
    # colaban por clonación del sitio hermano). OJO: NO incluir aquí los azules de marca.
    # Casos color-elec-20260620. Si aparece un tono nuevo off-brand, añádelo aquí.
    OFFBRAND_HEX = (
        # azules NO-marca (los de marca #1e40af/#0f4fa8/#1a73e8/#0d3f8a NO van aquí)
        "#0066cc", "#0284c7", "#0369a1", "#004499", "#0c4a6e", "#0ea5e9", "#075985",
        "#1a5276", "#bae6fd", "#e8f4fd", "#f0f8ff", "#f0f9ff", "#e0f2fe", "#2c3e50",
        # morado / rojo
        "#667eea", "#764ba2", "#dc2626", "#dc3545", "#b91c1c", "#991b1b", "#fef2f2",
        # verde decorativo (NO el #22c55e de marca, NI WhatsApp #25d366/#128c7e, NI Google #34a853)
        "#059669", "#166534", "#16a34a", "#28a745", "#10b981", "#dcfce7", "#f0fdf4", "#ecfdf5",
    )
    offb = {h: len(re.findall(h, t, re.I)) for h in OFFBRAND_HEX}
    offb = {h: n for h, n in offb.items() if n}
    if offb:
        detalle = ", ".join("%s×%d" % (h, n) for h, n in offb.items())
        add("media", r, "seo",
            "Color off-brand (azul-no-marca/morado/rojo/verde) en la página: %s — la marca es NARANJA+AZUL como la home" % detalle,
            "Reemplazar por la paleta: naranja #C2410C / azul de marca #1e40af; verde→#22c55e; "
            "fondos claros #FFF7ED. No tocar el logo de Google (#4285f4/#ea4335 en <path fill> de SVG).")

    # --- 11c. a11y/contraste: gradiente naranja viejo hardcodeado en .btn-primary (2026-08-02)
    # El 2026-08-01 se corrigió el contraste del CTA principal (texto blanco sobre
    # linear-gradient(135deg,#F97316→#E36414), 2.80-3.44:1, falla WCAG AA) a
    # #C2410C→#7C2D12 (5.18-9.37:1) en TODO el sitio — pero el fixer inicial solo cubrió las 44
    # páginas que usan la variable --gradient-brand; un 2º barrido (verificador independiente)
    # encontró 676 páginas más con el mismo gradiente hardcodeado DIRECTO en el <style> crítico
    # inline de .btn-primary (2 variantes 2-stop + 1 de 3-stop con #fba336 intermedio). Regresión
    # mecanizable: si una página nueva se genera copiando un esqueleto viejo (gen-landing.py,
    # generar-colonias-v2.py, o un skeleton no actualizado), reintroduce el gradiente de bajo
    # contraste. Severidad media (no bloquea pre-commit) para no repetir la trampa de 2026-07-03.
    OLD_GRADIENT = re.compile(
        r'linear-gradient\(135deg,#[fF]97316 0%,#[eE]36414 100%\)'
        r'|linear-gradient\(135deg,#fba336 0%,#f97316 45%,#e36414 100%\)'
    )
    # 2026-08-04: excluye el falso positivo de una declaración de variable SIN uso —
    # ej. --gradient-brand:linear-gradient(...) en :root cuando ningún selector del
    # archivo la aplica (var(--gradient-brand) ausente). Detectado en blog/index.html:
    # la variable estaba declarada pero .btn-primary no existía en el archivo, así que
    # 0 elementos renderizaban ese gradiente. Solo cuenta si el match NO es una
    # declaración de variable, o si la variable SÍ se usa en otro lugar del archivo.
    usa_var_gradient = "var(--gradient-brand)" in t
    n_old_gradient = 0
    for m in OLD_GRADIENT.finditer(t):
        es_declaracion_var = t[max(0, m.start() - 20):m.start()].endswith("--gradient-brand:")
        if es_declaracion_var and not usa_var_gradient:
            continue
        n_old_gradient += 1
    if n_old_gradient:
        add("media", r, "a11y",
            "Gradiente naranja viejo de bajo contraste hardcodeado en .btn-primary (×%d) — 2.80-3.44:1, falla WCAG AA" % n_old_gradient,
            "Reemplazar por linear-gradient(135deg,#C2410C 0%,#7C2D12 100%) (o su variante 3-stop con #C2410C "
            "en el stop intermedio) — mismo fix que auto-fixers.py:gradient-btn-primary-inline")

    # --- 12. telefono NO canonico (alta, links) — contacto roto = leads perdidos
    #         Normaliza a solo digitos (ignora +, espacios y guiones). Si el numero
    #         no es 526674787021 ni 6674787021 -> fuga/placeholder/corrupcion.
    seen_phones = set()
    for m in re.finditer(
            r'wa\.me/(\+?[\d\s\-]+)'                       # wa.me/<numero>
            r'|tel:(\+?[\d\s\-]+)'                          # tel:<numero>
            r'|"telephone"\s*:\s*"(\+?[\d\s\-]+)"',         # JSON-LD telephone
            t, re.I):
        raw = m.group(1) or m.group(2) or m.group(3) or ""
        digits = re.sub(r'\D', "", raw)
        if not digits:
            continue
        es_wa = m.group(0).lower().startswith("wa.me")
        if digits in (WA_CANONICAL if es_wa else PHONE_CANONICAL):
            continue
        if digits in seen_phones:
            continue
        seen_phones.add(digits)
        add("alta", r, "links",
            "Teléfono no canónico (%s); el único número del sitio es 526674787021"
            % m.group(0).strip(),
            "Reemplazar por el canónico: wa.me/526674787021 (WhatsApp) · tel:+526674787021 · "
            '"telephone":"+526674787021" (display "667 478 7021"). Patrones malos: placeholder '
            "6677890000, corrupto 526676674787021, tel sin +52")

    # --- 13. overclaim certificación CFE (media — NO bloquea; visibiliza el lote)
    #         Solo una UVIE acreditada emite la verificación oficial para CFE; el
    #         negocio entrega "constancia de instalación / a norma NOM-001-SEDE".
    #   Análisis por ORACIÓN (no por documento): se ignora la oración si atribuye
    #   el certificado a una UVIE acreditada (deslinde honesto, p.ej. dictamen-electrico)
    #   y se cazan TODAS las variantes "certificad{a,o,os,as} ... CFE" (cualquier orden,
    #   ventana de 40 car.) + "certificación CFE". Antes solo cazaba 3 frases exactas y
    #   se le escapaba "Certificado CFE" / "tableros certificados CFE" / "conforme a CFE"
    #   (los cazó el revisor LLM el 2026-06-18; ahora son deterministas).
    #   Heurística de deslinde: si la página menciona "UVIE" en cualquier parte, fue
    #   redactada con el entendimiento correcto (el certificado oficial lo emite una
    #   Unidad de Verificación), p.ej. dictamen-electrico → se confía y NO se marca.
    overclaim = None
    if "uvie" not in t.lower():
        for frase in re.split(r"[.\n]", t):
            fl = frase.lower()
            if "cfe" not in fl:
                continue
            m = (re.search(r"certificad[oa]s?\b[^.]{0,40}\bcfe\b", fl)
                 or re.search(r"\bcfe\b[^.]{0,40}\bcertificad[oa]s?\b", fl)
                 or re.search(r"certificaci[oó]n\s+cfe", fl))
            if m:
                overclaim = m.group(0).strip()[:50]
                break
    if overclaim:
        add("media", r, "seo",
            "Overclaim certificación CFE (\"%s\"): solo una UVIE acreditada certifica para CFE"
            % overclaim,
            'Reescribir a "constancia de instalación" / "a norma NOM-001-SEDE" (NO "certificada/'
            'certificación/certificado(s) CFE"). Las oraciones que atribuyen el certificado a una '
            "UVIE acreditada NO se marcan (deslinde honesto)")

    # --- 14. main.js sin minificar (baja, perf)
    for m in re.finditer(r'src\s*=\s*["\']([^"\']*main\.js)["\']', t, re.I):
        add("baja", r, "perf",
            "Referencia a main.js sin minificar: %s (debe ser main.min.js)" % m.group(1),
            "Cambiar el src a main.min.js (mismo path, versión minificada que usa index.html). "
            "Tras el cambio verificar que las URLs wa.me no quedaron truncadas")

    # --- 15. (2026-10-04) RETIRADO: exigía 4.8 como "estándar de marca". Esa calificación
    #         no estaba respaldada por una ficha de Google real; ahora cualquier calificación
    #         o testimonio visible lo caza check_resenas_inventadas() (alta).

    # --- 16. overclaim absoluto / garantía financiera (media, seo): claims no sostenibles
    #         tipo "cero riesgo", "retorno garantizado", "se pagan solos" — familia de los ya
    #         prohibidos ("sin riesgos para tu familia"/"se pagan solos", remediados 2026-06-17).
    #         "sin riesgo" a secas puede aparecer en instrucciones honestas, pero
    #         "sin riesgo de descarga" promete seguridad absoluta tras una reparación.
    for pat_oc, etiqueta in (
        (r"cero\s+riesgo", "cero riesgo"),
        (r"riesgo\s+cero", "riesgo cero"),
        (r"cero\s+fugas", "cero fugas"),
        (r"cero\s+fallas", "cero fallas"),
        (r"cero\s+errores", "cero errores"),
        (r"sin\s+riesgo\s+de\s+descarga", "sin riesgo de descarga"),
        (r"retorno\s+garantizado", "retorno garantizado"),
        (r"se\s+pagan\s+solos?", "se pagan solos"),
        (r"se\s+paga\s+solo\b", "se paga solo"),
    ):
        if re.search(pat_oc, t, re.I):
            add("media", r, "seo",
                'Overclaim absoluto/garantía financiera ("%s"): claim no sostenible' % etiqueta,
                'Suavizar a algo verificable: "minimiza/reduce el riesgo", "suele recuperarse en '
                'pocos meses según el consumo". Evitar "cero riesgo"/"garantizado"/"se pagan solos"')
            break

    # --- 17. tarjeta card--img sin wrapper media-box (media, movil): si un <a class="card
    #         card--img"> contiene <picture> SIN el <figure class="media-box"> de la homepage
    #         (fuente de verdad), la imagen se renderiza a su ancho intrínseco (~420px) y se
    #         recorta ~77px en móvil. Pasó en 11 blogs (remediado 2026-06-19).
    if re.search(r'class="card card--img"[^>]*>\s*<picture', t):
        add("media", r, "movil",
            "Tarjeta card--img con <picture> sin envolver en figure.media-box (la imagen se "
            "recorta en móvil)",
            'Envolver el <picture> en <div class="service-card"><figure class="media-box">...'
            '</figure></div> replicando la estructura de index.html (fuente de verdad)')

    # --- 18. floating-btn sin CSS inline (media, movil): la regla `.floating-btn{...}`
    #         (+ .floating-call/.floating-whatsapp/.floating-btn--phone/--whatsapp/.floating-cta)
    #         que posiciona los botones flotantes WhatsApp/Llamar vive SOLO en el <style>
    #         critico inline (NO en el CSS servido hasheado). Si una pagina lleva el markup
    #         class="floating-btn ..." pero NO trae la regla `.floating-btn{` en su mismo
    #         <style>, los botones se renderizan static/diminutos (~20x26px) = CTA movil roto.
    #         Misma familia que .sr-only (2026-06-16) y .hero-cta-buttons (2026-06-17). Pasaron
    #         13 paginas (11 blogs + contacto + gracias), remediadas 2026-06-20. El check ignora
    #         espacios entre `.floating-btn` y la llave. NO marca index.html ni las paginas que
    #         SI tienen la regla. OJO: hay DOS convenciones de markup (floating-whatsapp/-call
    #         y floating-btn--whatsapp/-phone); el markup que dispara este check es `class="floating-btn`
    #         (literal), presente en AMBAS porque comparten la clase base.
    if re.search(r'class="floating-btn\b', t) and not re.search(r'\.floating-btn\s*\{', t):
        add("media", r, "movil",
            "Markup class=\"floating-btn\" presente pero SIN la regla CSS .floating-btn{ en el "
            "<style> inline -> los botones flotantes WhatsApp/Llamar se renderizan static y "
            "diminutos (CTA móvil roto)",
            'Replicar el bloque CSS inline de los botones flotantes (de index.html) en el <style> '
            'de esta página, cubriendo AMBAS variantes de markup: .floating-btn/.floating-call/'
            '.floating-whatsapp y .floating-btn--phone/.floating-btn--whatsapp/.floating-cta. NO se '
            'arregla por el CSS servido (es hasheado: obligaría a re-versionar cientos de HTML)')

    # --- 19. garantía inconsistente en stat-badge (alta, seo): el estándar del sitio es
    #         "garantía de 30 a 90 días" (hero, schema/aggregateRating, FAQ; unificado
    #         2026-06-17). Un badge de stats con label "Meses garantía" —markup PARTIDO
    #         <span class="stat-number">6</span><span class="stat-label">Meses garantía</span>—
    #         contradice el resto del sitio y el schema. El grep de texto "6 meses" NO lo caza
    #         porque el número y la unidad viven en spans separados; por eso sobrevivió a la
    #         unificación y salió como ALTA el 2026-06-21 (index.html, remediado). NO confundir
    #         con "6 meses" legítimos (pagos diferidos CFE, mantenimiento cada 6 meses): este
    #         check SOLO mira dentro de un stat-label de garantía.
    if re.search(r'stat-label"\s*>\s*[^<]*\bmeses\s+garant', t, re.I):
        add("alta", r, "seo",
            'Badge de stats con "Meses garantía" contradice el estándar del sitio (garantía de '
            '30 a 90 días, coherente con el aggregateRating del schema)',
            'Cambiar el stat-badge a "30-90" / "Días garantía" para alinear con el hero, el '
            'JSON-LD y el resto del sitio')

    # --- 20. incoherencia de nombre de colonia: title vs cuerpo (alta, seo). SOLO sobre
    #         páginas INDEXABLES de colonia (servicios/electricista-colonias-culiacan/<slug>/
    #         index.html, NUNCA el index.html del hub). El nombre del <title> ('Electricista
    #         en <NOMBRE>, Culiacán | ...') a veces queda mal escrito en title/H1/schema
    #         (sin tilde, p.ej. "Recursos Hidraulicos") MIENTRAS el cuerpo (description +
    #         sección única) ya trae la forma correcta acentuada ("Recursos Hidráulicos") —
    #         la MISMA colonia escrita de 2 maneras DENTRO de la misma página. Eso es lo que
    #         lo hace mecanizable. Mismo patrón para preposiciones con caja distinta ("Hacienda
    #         Del Valle" en title vs "Hacienda del Valle" en cuerpo). Cluster re-aparecido el
    #         2026-06-21 en 6 colonias (recursos-hidraulicos, las-americas, la-campina,
    #         adolfo-lopez-mateos, colinas-de-san-miguel, hacienda-del-valle) + nuevo-culiacan;
    #         la regla SOLO-LLM previa (2026-06-21) dejó escapar 6 páginas. Heurística robusta:
    #         normalizar quitando tildes y bajando a minúsculas ambas formas; si normalizadas
    #         son iguales pero las originales difieren EN TILDES o en la caja de una preposición
    #         -> es la misma colonia escrita de 2 maneras = incoherencia. NO marca el cambio de
    #         caja de una palabra de contenido (el slug en minúsculas 'bachigualato' que aparece
    #         en URLs/JS NO dispara). El SLUG/URL se conserva siempre (regla 2026-06-21); lo que
    #         se corrige es el TEXTO VISIBLE para que title/H1 == cuerpo.
    rl = r.lower()
    is_colonia_slug = bool(re.match(
        r'^servicios/electricista-colonias-culiacan/[^/]+/index\.html$', rl))
    if is_colonia_slug and not noindex:
        name = _colonia_title_name(t)
        if name:
            target = _strip_accents(name).casefold()
            malas = set()
            for v in _colonia_body_variants(t, name):
                if v == name:
                    continue
                # defensa: misma colonia normalizada y difiere SOLO en tildes o caja de prep
                if _strip_accents(v).casefold() != target:
                    continue
                if _accent_variant(name, v) or _prep_case_variant(name, v):
                    malas.add(v)
            if malas:
                detalle = ", ".join('"%s"' % v for v in sorted(malas))
                add("alta", r, "seo",
                    "Incoherencia de nombre de colonia (title vs cuerpo): el <title> dice "
                    "\"%s\" pero el mismo documento usa %s (misma colonia, distinta "
                    "acentuación/caja de preposición)" % (name, detalle),
                    "Unificar el TEXTO VISIBLE del nombre de la colonia en TODA la página "
                    "(title, H1, description, og/twitter, breadcrumb, schema, wa.me ?text=) a la "
                    "grafía correcta acentuada que ya usa el cuerpo. CONSERVAR el slug/URL en "
                    "disco (canonical/og:url/breadcrumb-item) para no romper la URL indexada")

    # --- 21. hamburguesa sin aria-expanded/aria-controls (media, a11y): el botón
    #         <button class="mobile-menu-btn"> de la home (index.html, FUENTE DE VERDAD) lleva
    #         aria-expanded="false" + aria-controls="nav-menu"; sin ellos el lector de pantalla
    #         no anuncia que es un toggle ni a qué controla. Misma familia de "deriva vs homepage"
    #         ya mecanizada para .sr-only/.hero-cta-buttons/.floating-btn (check 18). Pasó en 11
    #         páginas (10 blogs + el hub electricista-colonias-culiacan), remediadas 2026-06-21.
    #         SOLO mira el <button> con la clase (no las reglas CSS `.mobile-menu-btn{...}` del
    #         <style>, ni `id="mobile-menu-btn"` del JS): localiza tags <button ...> cuyo
    #         atributo class contenga la palabra mobile-menu-btn. NO marca páginas sin el botón.
    for bm in re.finditer(r'<button\b[^>]*>', t, re.I):
        btag = bm.group(0)
        cls = (attr(btag, "class") or "")
        if "mobile-menu-btn" not in cls.split():
            continue
        falta = []
        if not re.search(r'\baria-expanded\s*=', btag, re.I):
            falta.append("aria-expanded")
        if not re.search(r'\baria-controls\s*=', btag, re.I):
            falta.append("aria-controls")
        if falta:
            add("media", r, "a11y",
                "Botón hamburguesa <button class=\"mobile-menu-btn\"> sin %s (deriva del patrón "
                "de la home index.html, que sí los tiene)" % " y ".join(falta),
                'Añadir aria-expanded="false" y aria-controls="nav-menu" al <button class="'
                'mobile-menu-btn"> (y asegurar que el <ul class="nav-menu"> lleve id="nav-menu"), '
                "replicando index.html (fuente de verdad)")

    # --- 22. claim "30-60 min" INCONDICIONAL en servicio AGENDABLE (media, contenido):
    #         NEGOCIO.md > Promesas de marca (decisión del dueño 2026-06-22): el badge de
    #         "llegada en 30-60 min" va SOLO en servicios de EMERGENCIA/URGENCIA. En servicios
    #         que se AGENDAN con cita (instalación, reparación, mantenimiento, trámite) NO se
    #         promete tiempo de llegada (no es realista). Pasó en 16 servicios (corrida 2026-06-22).
    #         SOLO marca marcadores INCONDICIONALES propios de la página: el feature del hero
    #         <span>Llegamos en 30-60 min</span>, el H3 de beneficio "Llegada Rápida 30-60 Min",
    #         y "30-60 min" dentro de la meta/og/twitter description. NO marca lo legítimo: el
    #         bloque cross-sell "...en emergencias 24/7", el popup, ni las FAQs condicionadas a
    #         emergencia ("En emergencias...", "si tu tablero está quemado..."), que viven en el
    #         <body>, no en la meta. Allowlist = páginas de DESPACHO/EMERGENCIA donde 30-60 SÍ aplica.
    EMERG_DISPATCH = {
        "emergencia-24-7", "no-hay-luz-en-parte-casa", "reparacion-cortocircuitos",
        "electricista", "electricista-a-domicilio", "electricista-cerca-de-mi",
        "electricista-comercial", "electricista-centro-culiacan",
        "electricista-zona-norte-culiacan", "electricista-zona-sur-culiacan",
        "electricista-zona-oriente-culiacan", "electricista-zona-poniente-culiacan",
        "electricista-colonias-culiacan",  # hub de cobertura a domicilio (despacho, no install)
    }
    m_serv = re.match(r'^servicios/([^/]+)/index\.html$', r)
    if m_serv and m_serv.group(1) not in EMERG_DISPATCH:
        if ("<span>Llegamos en 30-60 min</span>" in t
                or re.search(r'>\s*Llegada Rápida 30-60 Min\s*<', t)):
            add("media", r, "contenido",
                'Promesa INCONDICIONAL de "llegada 30-60 min" en servicio agendable (hero/beneficio)',
                'Quitar el feature/H3 de 30-60 min en servicios que se agendan con cita; el badge '
                'va SOLO en emergencia/urgencia (NEGOCIO.md). Usar "cotización sin costo"/"agenda el '
                'mismo día". CONSERVAR el cross-sell "...en emergencias 24/7" y el popup.')
        for mm in re.finditer(r'<meta\b[^>]*>', t, re.I):
            tag = mm.group(0)
            key = (attr(tag, "name") or attr(tag, "property") or "").lower()
            if key in ("description", "og:description", "twitter:description"):
                if re.search(r'30[ -]?(a )?60\s*min', attr(tag, "content") or "", re.I):
                    add("media", r, "contenido",
                        'Meta "%s" promete "30-60 min" en servicio agendable' % key,
                        'Quitar el claim de tiempo de llegada de la meta/og/twitter description; '
                        'va SOLO en emergencia/urgencia (NEGOCIO.md).')
                    break

    # --- 23. claim "30-60 min" en BLOG no-emergencia (media, contenido): el check 22
    #         SOLO escanea servicios/, así que el hero feature span <span>Llegamos en 30-60
    #         min</span> (promesa INCONDICIONAL de llegada) se coló en 5 blogs informativos
    #         (ahorro-energia-iluminacion-led, senales-instalacion-electrica-obsoleta,
    #         seguridad-electrica-temporada-lluvias, como-prevenir-cortocircuitos-casa,
    #         mantenimiento-tablero-electrico-preventivo) y escapó. Decisión del dueño
    #         (NEGOCIO.md): 30-60 min va SOLO en emergencia/urgencia. Se corrigió a
    #         "Cotización sin costo" (2026-06-22). Este check marca SOLO el hero feature span
    #         literal en blog/<slug>/index.html cuando el slug NO es de emergencia. NO marca el
    #         30-60 de cards/FAQ/cross-sell de emergencia (solo el hero feature span). Allowlist
    #         = blogs de emergencia explícita (cuando-llamar-electricista-emergencia + cualquier
    #         slug con 'emergencia'/'urgente').
    BLOG_EMERG_ALLOW = {"cuando-llamar-electricista-emergencia"}
    m_blog = re.match(r'^blog/([^/]+)/index\.html$', r)
    if m_blog:
        slug = m_blog.group(1)
        es_emergencia = (slug in BLOG_EMERG_ALLOW
                         or "emergencia" in slug or "urgente" in slug)
        if not es_emergencia and "<span>Llegamos en 30-60 min</span>" in t:
            add("media", r, "contenido",
                'Claim "30-60 min" (hero) en blog no-emergencia',
                'Quitar el hero feature span <span>Llegamos en 30-60 min</span>; la promesa de '
                'llegada va SOLO en emergencia/urgencia (NEGOCIO.md). Usar "Cotización sin costo". '
                'CONSERVAR el 30-60 dentro de cards/FAQ/cross-sell de emergencia explícita.')

    # --- 24. priceRange numérico crudo (media, seo): schema.org/LocalBusiness.priceRange es
    #         un INDICADOR relativo de precio ($, $$, $$$, $$$$), NUNCA un número de pesos.
    #         servicios/instalacion-electrica traía "priceRange":"18270" (pesos crudos) — única
    #         página así, remediado 2026-06-22. Marca cualquier valor cuyo contenido (tras
    #         recortar) sean SOLO dígitos (con o sin separadores/decimales/moneda inicial),
    #         es decir, que NO sea uno de los símbolos $ válidos.
    for m in re.finditer(r'"priceRange"\s*:\s*"([^"]*)"', t):
        val = m.group(1).strip()
        if re.search(r'\d', val) and not re.search(r'[A-Za-z]', val):
            add("media", r, "seo",
                'priceRange numérico crudo (usar $-$$$$): "priceRange":"%s"' % val,
                'Reemplazar el valor numérico por el indicador relativo de schema.org: uno de '
                '"$", "$$", "$$$", "$$$$" (el estándar del sitio es "$$").')

    # --- 25. twitter:image sin twitter:card (media, seo): una página INDEXABLE que declara
    #         twitter:image PERO no <meta name="twitter:card"> produce una Twitter/X Card
    #         INVÁLIDA — X ignora TODAS las etiquetas twitter:* si falta twitter:card, así que
    #         la imagen/título/descripción nunca renderizan al compartir. Pasó en las 40 colonias
    #         indexables: el lote 'twitter-image-parity' (bk-c7879cde) añadió twitter:image pero
    #         NO el twitter:card; las páginas de servicio sí lo tienen. SOLO indexables (una
    #         noindex no necesita preview social). Detectado por revisor-seo 2026-06-23.
    if not noindex and re.search(r'<meta[^>]+name=["\']twitter:image["\']', t, re.I) \
            and not re.search(r'<meta[^>]+name=["\']twitter:card["\']', t, re.I):
        add("media", r, "seo",
            'twitter:image presente pero falta <meta name="twitter:card"> '
            '-> la Twitter/X Card es inválida (X ignora todo sin twitter:card)',
            'Añadir <meta name="twitter:card" content="summary_large_image"> en el <head> '
            '(replicar el patrón de las páginas de servicio). Corregir también el generador '
            'de colonias para que las nuevas la hereden.')

    # --- 26. GPS inconsistente: meta geo.position vs JSON-LD GeoCoordinates (media, seo):
    #         Las páginas de zona/servicio pueden tener <meta name="geo.position" content="lat;lon">
    #         (coordenadas específicas de la zona) PERO el JSON-LD GeoCoordinates con las coordenadas
    #         del centro de la ciudad, o viceversa. La discrepancia es invisible en el render pero
    #         confunde a los crawlers y a Google Maps. Detectado 2026-06-26 en 5 páginas de zona
    #         (meta con coord de zona, JSON-LD con 24.7903/-107.3878 para todas).
    #         SOLO aplica a páginas en servicios/ (las demás no suelen tener geo.position).
    #         Tolerancia: 0.01 grado (~1.1 km); una diferencia mayor = coordenadas distintas = error.
    if r.startswith("servicios/"):
        m_geo = re.search(r'<meta[^>]+name=["\']geo\.position["\'][^>]*content=["\']([^"\']+)["\']',
                          t, re.I)
        if not m_geo:
            m_geo = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]*name=["\']geo\.position["\']',
                              t, re.I)
        if m_geo:
            geo_val = m_geo.group(1).strip()
            parts = re.split(r'[;,\s]+', geo_val)
            if len(parts) >= 2:
                try:
                    meta_lat = float(parts[0])
                    meta_lon = float(parts[1])
                    # Extraer latitude y longitude del JSON-LD GeoCoordinates
                    m_jlat = re.search(r'"latitude"\s*:\s*"?([\d.\-]+)"?', t)
                    m_jlon = re.search(r'"longitude"\s*:\s*"?([\d.\-]+)"?', t)
                    if m_jlat and m_jlon:
                        jld_lat = float(m_jlat.group(1))
                        jld_lon = float(m_jlon.group(1))
                        if abs(meta_lat - jld_lat) > 0.01 or abs(meta_lon - jld_lon) > 0.01:
                            add("media", r, "seo",
                                "GPS inconsistente: meta geo.position (%s, %s) difiere del "
                                "JSON-LD GeoCoordinates (%s, %s) en más de 0.01 grado"
                                % (meta_lat, meta_lon, jld_lat, jld_lon),
                                "Unificar las coordenadas: el JSON-LD GeoCoordinates latitude/"
                                "longitude debe coincidir con el meta geo.position (ambos deben "
                                "apuntar a la misma ubicación real de la zona/servicio)")
                except ValueError:
                    pass

    # --- 27. logo en JSON-LD con asset incorrecto (media, seo): el logo canónico para JSON-LD
    #         es electricista-culiacan-pro-logo.webp. ALLOWLIST (no denylist): cualquier URL de
    #         "logo" que NO apunte a ese asset es sospechosa — antes solo se cazaba el nombre
    #         "logo-512.(png|webp)" (2026-06-26) y eso dejó pasar en silencio otro asset
    #         genérico de plantilla, "icon-512x512.png", en 4 blogs (detectado 2026-07-16 por
    #         revisor-seo; el denylist estrecho no lo veía). Ampliado a allowlist para cerrar
    #         toda esta familia de una vez. Ver REGLAS.md jsonld-logo-asset-generico-20260716.
    _LOGO_OK = "electricista-culiacan-pro-logo.webp"
    for m_logo in re.finditer(r'"logo"\s*:\s*\{[^}]*?"url"\s*:\s*"([^"]+)"', t, re.S):
        logo_url = m_logo.group(1)
        if _LOGO_OK not in logo_url:
            add("media", r, "seo",
                'Logo en JSON-LD usa asset incorrecto: "%s" (debe ser %s)'
                % (logo_url, _LOGO_OK),
                'Cambiar la URL del logo en el JSON-LD a la ruta de %s '
                '(el asset canónico de marca). Ningún otro nombre de archivo es válido en el '
                'campo "logo" del JSON-LD.' % _LOGO_OK)
    # Alternativa: "logo":"<url>" (string directo, no objeto)
    for m_logo2 in re.finditer(r'"logo"\s*:\s*"([^"]+)"', t):
        logo_url2 = m_logo2.group(1)
        if _LOGO_OK not in logo_url2:
            add("media", r, "seo",
                'Logo en JSON-LD usa asset incorrecto: "%s" (debe ser %s)'
                % (logo_url2, _LOGO_OK),
                'Cambiar la URL del logo en el JSON-LD a la ruta de %s '
                '(el asset canónico de marca). Ningún otro nombre de archivo es válido en el '
                'campo "logo" del JSON-LD.' % _LOGO_OK)

    # --- 28. precio visible en body HTML (media, contenido): NEGOCIO.md prohíbe mostrar precios
    #         ($MXN) en el cuerpo visible de la página. Los precios están SOLO en JSON-LD
    #         (priceRange schema.org). Detectado 2026-06-26: instalacion-tierra-fisica tenía
    #         "Desde $1,500 MXN" en el hero-subtitle y en el FAQ HTML body.
    #         Estrategia: eliminar el contenido de <script> y <style> para no cazar precios en
    #         JSON-LD ni en CSS, luego buscar patrón $digits en el resto del HTML visible.
    #         Se excluyen los patrones dentro de comentarios HTML (<!-- ... -->).
    t_no_script = re.sub(r'<script\b[^>]*>.*?</script>', '', t, flags=re.S | re.I)
    t_no_script = re.sub(r'<style\b[^>]*>.*?</style>', '', t_no_script, flags=re.S | re.I)
    t_no_script = re.sub(r'<!--.*?-->', '', t_no_script, flags=re.S)
    # Buscar "$N" donde N es un número con posibles comas/puntos (precios MXN).
    # Se usa [0-9,\.]{2,} para capturar tanto "$1500" como "$1,500".
    price_pat = re.compile(r'\$\s*[1-9][0-9,\.]{2,}(?:\s*(?:MXN|pesos?|mx))?', re.I)
    price_hit = price_pat.search(t_no_script)
    if price_hit:
        add("media", r, "contenido",
            'Precio visible en body HTML ("%s"): NEGOCIO.md prohíbe precios en el cuerpo visible'
            % price_hit.group(0).strip()[:40],
            'Eliminar el precio del body HTML (hero-subtitle, FAQ, párrafos). Los precios van SOLO '
            'en JSON-LD como priceRange con formato $/$$/$$$ (sin valor numérico). Usar en su lugar '
            '"cotización sin costo" / "agenda una visita" como CTA.')

    # --- 30. popup ortografía rota (media, contenido): el popup exit-intent lleva 3 errores
    #         heredados de la plantilla origen que nadie veía en el render:
    #           a) '>Espera!</h3>' en vez de '>¡Espera!</h3>' (falta el ¡ de apertura)
    #           b) 'Tienes una emergencia' sin el signo '¿' de apertura (debe ser '¿Tienes...')
    #           c) 'Contactanos' sin tilde (debe ser 'Contáctanos')
    #         Detectados 2026-06-28 en 15 servicios, 2026-06-29 en 18 servicios+hub y en
    #         16 colonias indexables. SOLO mira páginas con el popup presente.
    #         Corrección robusta: re.sub con lookbehind (?<!¿) para no añadir ¿ si ya existe
    #         (bug de cascada REPLACE-CASCADA, ver REGLAS.md 2026-06-29). NO aplica a páginas
    #         sin popup (deja de marcar si el popup no está). Idempotente: si ya se corrigió,
    #         los 3 patrones malos no aparecen y no se emite hallazgo.
    if re.search(r'id=["\']exit-intent-popup["\']', t, re.I):
        popup_errors = []
        # a) 'Espera!' sin ¡ — el texto correcto es '>¡Espera!</h3>'
        if re.search(r'>Espera!</h3>', t):
            popup_errors.append("'>Espera!</h3>' (falta ¡ de apertura)")
        # b) 'Tienes una emergencia' sin '¿' de apertura.
        #    Usamos lookbehind negativo: si '¿' NO precede a 'Tienes', es error.
        #    La expresión (?<!¿)Tienes una emergencia detecta el caso malo.
        if re.search(r'(?<!¿)Tienes una emergencia', t):
            popup_errors.append("'Tienes una emergencia' sin ¿ de apertura")
        # c) 'Contactanos' sin tilde (la forma correcta es 'Contáctanos')
        if re.search(r'Contactanos\b', t):
            popup_errors.append("'Contactanos' sin tilde (debe ser 'Contáctanos')")
        if popup_errors:
            add("media", r, "contenido",
                "Popup exit-intent con ortografía rota: %s" % "; ".join(popup_errors),
                "Corregir en el popup: '>¡Espera!</h3>', '¿Tienes una emergencia...?', "
                "'Contáctanos'. Usar re.sub con lookbehind (?<!¿) para el signo ¿ y NO "
                "encadenar varias llamadas a str.replace() (bug de cascada REPLACE-CASCADA). "
                "Ver REGLAS.md 2026-06-29 OPERACION-PIPELINE/REPLACE-CASCADA.")

    # --- 31. ruta con directorio duplicado en URL propia (media, links): al copiar/generar
    #         una página desde un esqueleto, un placeholder mal armado puede duplicar un
    #         segmento del path, p.ej. ".../assets/images/assets/images/logo.webp" en vez de
    #         ".../assets/images/logo.webp". El archivo con la ruta duplicada NO existe en
    #         disco -> 404 silencioso (no se ve en el render, solo en JSON-LD/href/src).
    #         Detectado 2026-06-30 en el campo "logo" del JSON-LD de 2 blogs (jsonld-logo-ruta-
    #         duplicada-20260630). Regex genérico: un segmento de carpeta de 3+ letras que se
    #         repite consecutivo dos veces en la misma URL propia del dominio.
    for m in re.finditer(
            r'electricistaculiacanpro\.mx/([a-z0-9_-]{3,}/[a-z0-9_-]{3,}/)\1',
            t, re.I):
        add("media", r, "links",
            "Ruta con directorio duplicado en una URL propia: .../%s%s..." % (m.group(1), m.group(1)),
            "Quitar el segmento repetido (el archivo con la ruta duplicada no existe en disco, "
            "404 silencioso). Ver REGLAS.md 2026-06-30 jsonld-logo-ruta-duplicada.")

    # --- 33. contraste insuficiente #FBBC04/#FFA000 dentro del HTML de CADA página (alta,
    #         a11y): el check 32 solo mira los CSS compartidos; la regresión real de
    #         2026-06-30/07-01 vivía en el <style> crítico INLINE de cada página y en
    #         atributos style="" inline de los testimonios (mayor especificidad, el CSS
    #         externo nunca los sobreescribe). bk-3d5ba91f (las últimas 12 páginas) se
    #         cerró 2026-07-03 → el sitio ya da 0 ALTA de entrada, así que este check ya
    #         puede activarse sin auto-bloquear el pre-commit hook (que corre sobre TODO
    #         el disco). Ver REGLAS.md regresion-contraste-inline-20260701.
    for bad_hex in ("#FBBC04", "#FFA000"):
        if bad_hex in t:
            add("alta", r, "a11y",
                "Regresión de contraste dentro del HTML: %s sigue presente (en <style> crítico "
                "inline o en un atributo style=\"\") — falla WCAG AA 4.5:1" % bad_hex,
                "Reemplazar por #B45309 (~5:1) en el <style> inline y en cualquier style=\"\" "
                "de la página. Ver REGLAS.md 2026-07-01 regresion-contraste-inline-20260701.")

    # --- 34. color muerto/latente #FBBF24 en .rating-stars del <style> crítico inline (baja,
    #         a11y): un TERCER color de bajo contraste (~1.67:1) que nunca formó parte de la
    #         remediación FBBC04/FFA000. Hoy NO es visible en producción (la hoja externa ya
    #         corregida a #B45309 gana el empate de especificidad al declararse después en el
    #         DOM), pero es una bomba latente (flash de carga / riesgo si se reordena
    #         <style>/<link>). Severidad BAJA a propósito (no ALTA): son ~674 páginas, activarla
    #         como ALTA auto-bloquearía el pre-commit hook (misma trampa que ya se documentó
    #         para el check 33). Ver REGLAS.md 2026-07-03 A11Y/COLOR-MUERTO-LATENTE-FBBF24
    #         (bk-3bd33864, pendiente de lote de corrección).
    if re.search(r'\.rating-stars\{color:#FBBF24', t, re.I):
        add("baja", r, "a11y",
            "Color muerto/latente: .rating-stars{color:#FBBF24} en el <style> crítico inline "
            "(~1.67:1, nunca migrado a #B45309; hoy no visible porque el CSS externo gana el "
            "empate de especificidad, pero es riesgo de flash/regresión)",
            "Reemplazar por #B45309 en el <style> crítico inline, igual que ya se hizo en las "
            "3 hojas CSS compartidas y en los atributos style=\"\" de testimonios. bk-3bd33864.")

    # --- 29. JS duplicado: IIFE inline + main.min.js coexisten (media, perf): la regla
    #         [2026-06-17] PERF/JS-MINIFICADO obliga a usar main.min.js (no main.js), y la
    #         regla [2026-06-23] PERF/JS-INLINE-IIFE dice que páginas con IIFE inline NO deben
    #         cargar main.min.js (duplicaría listeners). El caso opuesto ocurrió el 2026-06-27:
    #         2 blogs (como-prevenir-cortocircuitos-casa, senales-instalacion-electrica-obsoleta)
    #         tenían AMBOS — el IIFE inline completo Y <script src="/main.min.js" defer> —
    #         duplicando el listener del toggle de menú móvil y rompiéndolo.
    #         Detección: un <script> no-ld+json que contiene "(function()" (IIFE) en la misma
    #         página que un <script src=...main.min.js...> es el patrón doble prohibido.
    #         SOLO mira páginas con src a main.min.js (el check 14 ya caza main.js sin minificar).
    # El marcador ÚNICO del IIFE de blog es el comentario "// IIFE para evitar variables globales"
    # que diferencia el bloque de menú/CTA/form inline del GTM y otros scripts de terceros que
    # también usan (function(). NO usar la detección genérica de (function() porque da 677 falsos
    # positivos (GTM, Clarity, etc. que son (function() LEGÍTIMAS junto con main.min.js).
    has_iife_inline = bool(re.search(
        r'//\s*IIFE\s+para\s+evitar\s+variables\s+globales',
        t, re.I))
    has_main_min = bool(re.search(r'<script\b[^>]+src=["\'][^"\']*main\.min\.js["\']', t, re.I))
    if has_iife_inline and has_main_min:
        add("media", r, "perf",
            "JS duplicado: IIFE inline y <script src=\"main.min.js\"> coexisten en la misma página "
            "— el listener del menú móvil se registra dos veces y el toggle queda roto",
            "Elegir UN patrón: (a) si la página tiene IIFE inline funcional, eliminar el "
            "<script src=\"/main.min.js\" defer> (dejar solo el IIFE); (b) si se migra al script "
            "externo, eliminar el IIFE inline. Los dos son mutuamente excluyentes. "
            "Regla: [2026-06-23] PERF/JS-INLINE-IIFE + [2026-06-27] js-iife-main-doble.")

    # --- 35. botones flotantes tapan la tabla de precios en móvil (media, movil): en toda
    #         página con .table-wrapper (tabla con scroll horizontal) Y los botones flotantes
    #         (.floating-btn), en @media(max-width:768px) el .table-wrapper necesita
    #         padding-right para que la columna derecha de la tabla no quede oculta detrás de
    #         los botones fijos durante el scroll. Detectado 2026-07-08 por revisor-movil en
    #         index.html/electricista-precios; el fix inicial solo cubrió esos 2 ejemplos y el
    #         VERIFICADOR (ronda 1) cazó que el mismo patrón estructural seguía roto en 5 blogs
    #         con tabla de precios. Ver REGLAS.md 2026-07-08 MOVIL/FLOATING-BTN-TAPA-TABLA-PRECIOS.
    # NOTA 2026-07-29: el fix original (padding-right) NO funciona — en un contenedor con
    # overflow-x:auto el recorte ocurre en el borde de PADDING, no en el de contenido, así
    # que la tabla se seguía pintando debajo de los botones (revisor-móvil mov-001). El fix
    # correcto es margin-right (reduce el ancho real del contenedor). Se acepta cualquiera de
    # los dos como "ya tiene el bloque @media" para no marcar en falso una página que YA
    # migró al fix correcto, pero margin-right es el único que de verdad funciona.
    has_table_wrapper = bool(re.search(r'\.table-wrapper\{', t))
    has_floating_btn = bool(re.search(r'\.floating-btn\{', t))
    has_padding_fix = bool(re.search(
        r'@media\(max-width:768px\)\{\.table-wrapper\{(?:padding-right|margin-right):', t))
    if has_table_wrapper and has_floating_btn and not has_padding_fix:
        add("media", r, "movil",
            "Botones flotantes (WhatsApp/Llamar) pueden tapar la tabla con scroll horizontal en "
            "móvil: falta @media(max-width:768px){.table-wrapper{margin-right:...}} junto al "
            "resto del CSS crítico de .table-wrapper",
            "Añadir @media(max-width:768px){.table-wrapper{margin-right:76px;padding-right:0}} al "
            "<style> crítico inline de esta página, igual que index.html. padding-right NO funciona "
            "(el recorte de overflow-x:auto ocurre en el borde de padding). Ver REGLAS.md 2026-07-08 "
            "y 2026-07-29 MOVIL/FLOATING-BTN-TAPA-TABLA-PRECIOS.")

    # --- 36. iframe noscript de GTM sin title (media, a11y): MISMA FAMILIA que .sr-only
    #         2026-06-16 / .hero-cta-buttons 2026-06-17 / .floating-btn 2026-06-20 /
    #         hamburguesa-aria 2026-06-21 — "un fix se aplica a la mayoría de páginas pero
    #         un subconjunto se queda fuera". El auto-fixer gtm-iframe-title (2026-07-17)
    #         aplicó title="Google Tag Manager" al iframe noscript en 677 páginas, pero
    #         14 (blog/index, contacto/index + 12 colonias) lo escaparon; el check-plantilla
    #         nunca tuvo un check DETERMINISTA propio para esto (solo el fixer detectaba).
    #         Ver REGLAS.md GTM-IFRAME-TITLE-FAMILIA-REGRESION-20260723.
    if re.search(r'<iframe(?![^>]*\btitle=)[^>]*\bsrc="https://www\.googletagmanager\.com/ns\.html[^"]*"[^>]*>',
                 t, re.I):
        add("media", r, "a11y",
            "iframe noscript de Google Tag Manager sin title (nombre accesible)",
            "Añadir title=\"Google Tag Manager\" al <iframe> de googletagmanager.com/ns.html, "
            "igual que el resto del sitio (auto-fixer gtm-iframe-title). Respetar CUARENTENA si "
            "la página está en ella (auto-fixers.py) — no bloquear la corrida completa.")

    # --- 37. .footer-nav a sin min-height:44px (baja, movil): tap target insuficiente en el
    #         footer de blog. Detectado 2026-07-23: blog/index.html era la ÚNICA de 10 páginas
    #         de blog con la regla .footer-nav a{...} SIN min-height:44px (las otras 9 sí,
    #         desde un fix previo que no la alcanzó). Misma familia "fix no propagado a todas
    #         las páginas".
    m_fn = re.search(r'\.footer-nav a\{([^}]*)\}', t)
    if m_fn and "min-height:44px" not in m_fn.group(1):
        add("baja", r, "movil",
            ".footer-nav a existe pero sin min-height:44px (tap target insuficiente)",
            "Añadir min-height:44px (+ display:inline-flex;align-items:center) a la regla "
            ".footer-nav a del <style> crítico inline, igual que las demás páginas de blog.")

    # --- 38. <link rel=stylesheet> del CSS compartido bloqueante en página INDEXABLE (media,
    #         perf): index.html usa el patrón async de 3 partes (<link ... media="print"
    #         onload="this.media='all'"> + <noscript><link rel=stylesheet ...></noscript>) para
    #         no bloquear el render con el CSS compartido. Detectado 2026-07-24: 11 páginas de
    #         colonia (5 diferenciadas 07-23, 6 diferenciadas/tocadas 07-24) tenían un
    #         <link rel=stylesheet> crudo y bloqueante — nacieron indexables sin heredar el
    #         patrón porque diferenciar-colonia.py no lo verifica. Ver REGLAS.md
    #         PERF/CSS-ASYNC-PATTERN-NO-PROPAGADO-COLONIAS-NUEVAS-20260724.
    if not noindex:
        m_css = re.search(r'<link rel="stylesheet" href="[^"]*styles[\w.]*\.css\?v=\d+"[^>]*>', t)
        if m_css and 'media="print"' not in m_css.group(0):
            add("media", r, "perf",
                "CSS compartido cargado con <link rel=stylesheet> bloqueante en vez del patrón "
                "async de 3 partes (media=print + onload + noscript)",
                "Reemplazar por el patrón de index.html: "
                "<link rel=\"stylesheet\" href=\"...css?v=...\" media=\"print\" "
                "onload=\"this.media='all'\"><noscript><link rel=\"stylesheet\" "
                "href=\"...css?v=...\"></noscript>. No requiere bump de ?v= si el CSS no cambió, "
                "solo cómo se carga.")

    # --- 39. JSON-LD con claves @ vaciadas a cadena vacía (alta, seo): detectado 2026-07-25 en
    #         contacto/index.html — un edit anterior vació "@context"/"@graph"/"@type"/"@id" a
    #         "" (posible artefacto de un find&replace mal dirigido), el JSON seguía parseando
    #         (válido sintácticamente) pero Google descarta el bloque entero por no tener
    #         @context/@type. Los checkers de JSON existentes solo validan sintaxis, no
    #         semántica. Ver REGLAS.md jsonld-claves-arroba-vaciadas-20260725.
    for m_ld in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
        block = m_ld.group(1)
        try:
            import json as _json
            data = _json.loads(block)
        except Exception:
            continue  # sintaxis inválida ya la caza otro check; no duplicar
        objs = data if isinstance(data, list) else [data]
        # @graph puede anidar más objetos
        flat = []
        for o in objs:
            if isinstance(o, dict):
                flat.append(o)
                g = o.get("@graph")
                if isinstance(g, list):
                    flat.extend(x for x in g if isinstance(x, dict))
        if flat and not any(("@type" in o or "@context" in o) for o in flat):
            add("alta", r, "seo",
                "JSON-LD parsea pero NO tiene ninguna clave @context/@type (posible vaciado "
                "accidental de las claves @ a cadena vacía) — Google descarta el bloque entero",
                "Revisar el bloque application/ld+json: las claves deben ser literalmente "
                "\"@context\", \"@type\", \"@id\", \"@graph\" (no \"\"). Ver caso "
                "contacto/index.html 2026-07-25.")


# ================================================================ CHECK global: paridad CSS
# PARIDAD TOTAL (no solo firmas): las 689 paginas sirven styles.7f293647.css (el VIVO, =
# index.html FUENTE DE VERDAD); styles.min.css esta huerfana (nadie la sirve) y styles.css
# es la fuente. Las tres DEBEN tener las mismas reglas: si la fuente/min se desvian del
# vivo, son una bomba latente (si algun build reconstruye el servido desde ahi, el sitio
# cambia de colores/logo sin querer; caso real 20260619: la fuente traia otro esquema de
# marca y otro .logo). El checker viejo solo comparaba 3 firmas hardcodeadas.
#
# Se descompone cada styles*.css en ATOMOS (selector individual + bloque de declaraciones
# normalizado, con su contexto @media) y se reporta todo atomo presente en alguna hoja pero
# ausente en otra. Ignora minificacion (espacios) y agrupacion de selectores -> sin falsos
# positivos. (Logica espejo de .pipeline/check-css-paridad.py.)
def _css_norm_sel(s):
    s = re.sub(r"\s+", " ", s).strip()  # conserva el combinador descendiente (' '), semantico
    return re.sub(r"\s*([>+~,])\s*", r"\1", s)


def _css_norm_decls(body):
    b = re.sub(r"\s+", " ", body).strip()
    b = re.sub(r"\s*([;:,])\s*", r"\1", b)
    return ";".join(sorted(d.strip() for d in b.split(";") if d.strip()))


def _css_split_rules(css):
    rules, depth, prelude, buf, prelude_s = [], 0, [], [], ""
    for ch in css:
        if ch == "{":
            if depth == 0:
                prelude_s, prelude, depth = "".join(prelude), [], 1
            else:
                depth += 1
                buf.append(ch)
        elif ch == "}":
            depth -= 1
            if depth == 0:
                rules.append((prelude_s.strip(), "".join(buf)))
                buf = []
            else:
                buf.append(ch)
        else:
            (prelude if depth == 0 else buf).append(ch)
    return rules


def _css_style_atoms(prelude, body, ctx=""):
    decls = _css_norm_decls(body)
    return ["%s%s{%s}" % (ctx, sel, decls)
            for sel in _css_norm_sel(prelude).split(",") if sel]


def _css_atoms(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = set()
    for prelude, body in _css_split_rules(css):
        p = _css_norm_sel(prelude)
        head = p.split("(")[0].lower()
        if head.startswith("@media") or head.startswith("@supports"):
            ctx = re.sub(r"\s+", "", p) + "||"
            for ip, ib in _css_split_rules(body):
                out.update(_css_style_atoms(ip, ib, ctx))
        elif p.startswith("@"):
            out.add(re.sub(r"\s+", "", p) + "{" + re.sub(r"\s+", "", body) + "}")
        else:
            out.update(_css_style_atoms(prelude, body))
    return out


def check_css_version_sync():
    # --- 40. CSS ?v= desincronizado (alta, perf/seo): el sitio versiona el CSS SERVIDO
    #         (styles.7f293647.css?v=<AAAAMMDDHHMM>) para cache-busting site-wide; cada vez
    #         que se bumpea ese valor con un script de bump masivo, ALGUNAS páginas quedan
    #         fuera del glob (a menudo contacto/ y blog/, o páginas que estaban en CUARENTENA)
    #         y se quedan sirviendo el CSS VIEJO bajo Cache-Control:immutable — REGRESIÓN
    #         confirmada 3 veces (2026-06-30->07-01 vieja, 2026-07-21, 2026-07-25, 2026-07-27)
    #         y NINGÚN checker determinista la cazaba: la encontraron 3 revisores LLM
    #         independientes (seo/perf/links) el mismo día, cada uno re-descubriendo el mismo
    #         bug por separado. Enfoque elegido (el más simple y robusto: no depende de leer
    #         CACHE_VERSION de sw.js con su propio parseo/formato, ni de mantener una constante
    #         hardcodeada que hay que recordar subir a mano cada vez que se bumpea) — MAYORÍA
    #         SITE-WIDE: por cada página que referencia styles.7f293647.css?v=<N>, se extrae
    #         N; el valor que aparece en más páginas se toma como la versión "correcta" del
    #         sitio en esta corrida, y cualquier página con un valor distinto es una fuga del
    #         bump anterior. Si el sitio está sano, esto da 0 (todas comparten el mismo N); si
    #         una minoría quedó atrás, esto la caza sin importar cuál sea el valor vigente.
    ver_re = re.compile(r'styles\.7f293647\.css\?v=(\d+)')
    por_pagina = {}
    for fpath in collect_pages():
        t = read(fpath)
        if is_stub(t):
            continue
        m = ver_re.search(t)
        if m:
            por_pagina[fpath] = m.group(1)
    if not por_pagina:
        return  # ninguna pagina referencia el CSS versionado asi: nada que comparar
    conteo = Counter(por_pagina.values())
    mayoria, _ = conteo.most_common(1)[0]
    if len(conteo) <= 1:
        return  # todas coinciden, sitio sano
    for fpath, v in por_pagina.items():
        if v != mayoria:
            add("alta", rel(fpath), "perf",
                "CSS ?v= desincronizado: %s usa ?v=%s pero el sitio usa ?v=%s" %
                (rel(fpath), v, mayoria),
                "Actualizar el href de styles.7f293647.css a ?v=%s (mismo valor que el resto "
                "del sitio) en esta página. Ver REGLAS.md 2026-07-27 "
                "css-version-rezagada-paginas-aisladas (regresión confirmada 3 veces: verificar "
                "SIEMPRE que el script de bump masivo cubra TODAS las páginas, incluidas "
                "contacto/, blog/ y cualquiera en CUARENTENA)." % mayoria)

    # --- 40b. main.min.js ?v= desincronizado (misma familia que 40, extendida 2026-08-01):
    #          el check 40 original solo comparaba el ?v= del CSS; el verificador de la
    #          corrida 2026-07-29/recuperación 2026-08-01 encontró que contacto/index.html
    #          era la única página que se quedó en main.min.js?v=<viejo> mientras las otras
    #          678 ya estaban en el valor nuevo, y ningún checker lo cazaba. Ver REGLAS.md
    #          2026-08-01 INFRA/BUMP-JS-EN-PRECACHE-SIN-CACHE_VERSION.
    js_ver_re = re.compile(r'main\.min\.js\?v=(\d+)')
    js_por_pagina = {}
    for fpath in collect_pages():
        t = read(fpath)
        if is_stub(t):
            continue
        m = js_ver_re.search(t)
        if m:
            js_por_pagina[fpath] = m.group(1)
    if js_por_pagina:
        js_conteo = Counter(js_por_pagina.values())
        js_mayoria, _ = js_conteo.most_common(1)[0]
        if len(js_conteo) > 1:
            for fpath, v in js_por_pagina.items():
                if v != js_mayoria:
                    add("alta", rel(fpath), "perf",
                        "main.min.js ?v= desincronizado: %s usa ?v=%s pero el sitio usa ?v=%s" %
                        (rel(fpath), v, js_mayoria),
                        "Actualizar el src de main.min.js a ?v=%s (mismo valor que el resto del "
                        "sitio) en esta página. Ver REGLAS.md 2026-08-01 "
                        "BUMP-JS-EN-PRECACHE-SIN-CACHE_VERSION." % js_mayoria)


def check_css_contraste_regresion():
    # --- 32. contraste insuficiente en estrellas de calificación (alta, a11y): las clases
    #         .rating-stars/.stars usaban colores dorado/ámbar claro (#FBBC04 ~1.71:1,
    #         #FFA000 ~2.04:1 sobre blanco) muy por debajo del mínimo WCAG AA de 4.5:1.
    #         Corregido 2026-06-30 a #B45309 (~5:1) en las 3 hojas CSS. Este check SOLO
    #         corre sobre los archivos CSS servidos (styles*.css), no sobre HTML, para
    #         cazar una REGRESIÓN si alguien reintroduce el color viejo en esas clases.
    for c in sorted(glob.glob(os.path.join(ROOT, "styles*.css"))):
        t = read(c)
        for bad_hex, cls in (("#FBBC04", ".rating-stars"), ("#FFA000", ".stars")):
            if re.search(re.escape(cls) + r'\{color:' + re.escape(bad_hex), t, re.I):
                add("alta", rel(c), "a11y",
                    "Regresión de contraste: %s vuelve a usar %s (~1.7-2:1, falla WCAG AA 4.5:1)" % (cls, bad_hex),
                    "Volver a #B45309 (~5:1) en las 3 hojas CSS en paridad, versionando ?v= y "
                    "subiendo CACHE_VERSION en sw.js. Ver REGLAS.md 2026-06-30 contraste-rating-stars.")


def check_css_parity():
    css_files = sorted(glob.glob(os.path.join(ROOT, "styles*.css")))
    if len(css_files) < 2:
        return  # nada que comparar
    A = {c: _css_atoms(read(c)) for c in css_files}
    union = set().union(*A.values())
    for atom in sorted(union):
        tienen = [c for c in css_files if atom in A[c]]
        if len(tienen) == len(css_files):
            continue
        nombres = ", ".join(sorted(os.path.basename(c) for c in tienen))
        for c in css_files:
            if atom not in A[c]:
                add("media", rel(c), "movil",
                    "Paridad CSS rota: la regla '%s' existe en %s pero falta aquí" % (atom, nombres),
                    "Unificar las 3 hojas al VIVO (styles.7f293647.css = index.html fuente de verdad). "
                    "Si el cambio toca el archivo servido, versionar ?v= y subir CACHE_NAME en sw.js.")


# ================================================================ MAIN

def check_resenas_inventadas():
    """Prohibidas calificaciones/testimonios inventados. (alta, confianza)

    El 2026-10-04 se quitaron del sitio "★★★★★ 4.8/5 · 150+ reseñas" (686 págs), 25
    secciones de testimonios con nombres, AggregateRating 4.8/150 + Review[] del JSON-LD,
    sameAs g.page inexistente y "★4.8 en reseñas" de 606 metas: ninguna estaba respaldada
    por reseñas reales verificables. scripts/generar-colonias.py y otros scripts viejos las
    metían de plantilla: este check los frena. Si algún día hay reseñas REALES en la ficha de
    Google, se cambia aquí con el dato real.
    """
    pats = [
        (r'aggregateRating', "aggregateRating en JSON-LD"),
        (r'"@type"\s*:\s*"Review"', "Review en JSON-LD"),
        (r'Rese[ñn]a de (Google|Facebook)|Verificado en Google|Calificaci[oó]n Google|g\.page/', "atribución a Google/Facebook"),
        (r'class="hero-rating', "insignia de calificación"),
        (r'4[.,]8\s*(/\s*5|★|&#9733;|estrellas)|★\s*4[.,]8', "calificación 4.8"),
        (r'id="testimonios"|class="(testimonials|testimonial|testimonial-card|testimonial-grid|testimonio)"',
         "bloque de testimonios"),
        (r'\b\d{2,3}\+? (clientes|vecinos) satisfechos|\b150\+ reseñas', "cifra de clientes/reseñas"),
    ]
    for fpath in collect_pages():
        t = read(fpath)
        sin_css = re.sub(r"<style\b.*?</style>", "", t, flags=re.S)
        for pat, que in pats:
            if re.search(pat, sin_css):
                add("alta", rel(fpath), "confianza",
                    "Reseñas/calificación INVENTADA (%s): el sitio no tiene reseñas reales "
                    "verificables que la respalden (limpieza 2026-10-04)" % que,
                    "Quitar el bloque; solo publicar reseñas reales y verificables")

def main():
    redirects = load_redirects()
    for fpath in collect_pages():
        t = read(fpath)
        if is_stub(t):
            continue  # stub de redireccion (meta-refresh): no es pagina de contenido
        check_page(fpath, t, has_noindex(t), redirects)
    check_css_parity()
    check_css_contraste_regresion()
    check_css_version_sync()
    check_resenas_inventadas()

    # orden estable + asignacion de ids deterministas
    sev_rank = {"alta": 0, "media": 1, "baja": 2}
    _findings.sort(key=lambda h: (h["archivo"], sev_rank.get(h["severidad"], 9),
                                  h["categoria"], h["descripcion"]))
    out = []
    for i, h in enumerate(_findings, 1):
        out.append({
            "id": "plt-%03d" % i, "archivo": h["archivo"], "linea": h["linea"],
            "severidad": h["severidad"], "categoria": h["categoria"],
            "descripcion": h["descripcion"], "fix_sugerido": h["fix_sugerido"],
        })
    print(json.dumps({"hallazgos": out}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
