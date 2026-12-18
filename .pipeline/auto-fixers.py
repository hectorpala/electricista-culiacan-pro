#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auto-fixers.py — REGISTRO de arreglos MECÁNICOS conocidos (la apuesta del 90%).

Portado del sitio hermano y CALIBRADO a la marca de electricistaculiacanpro.mx
(NARANJA + AZUL): el azul es de marca aquí, así que un azul fuera-de-marca se
remapea al AZUL DE MARCA (#1e40af), NO a naranja. Email/theme-color son los de
este sitio.

Filosofía: detectar ya lo hacen los check-*.py; lo que faltaba es APLICAR el fix en vez de
diferirlo. Cada fixer es una receta ESTRECHA y determinista (NO "que el LLM arregle lo que sea"):
detecta un patrón conocido → aplica el fix exacto. Lo MECÁNICO se drena sin límite; lo grande
(reestructuras, claims de negocio, precios, borrar páginas) NO vive aquí.

Cada fixer respeta el SCOPE: p.ej. og:url solo en páginas INDEXABLES (una noindex no lo necesita).

Uso:
  python3 .pipeline/auto-fixers.py list                      # lista los fixers
  python3 .pipeline/auto-fixers.py run                       # DRY-RUN sobre todo el sitio (no escribe)
  python3 .pipeline/auto-fixers.py run --apply               # aplica y escribe
  python3 .pipeline/auto-fixers.py run --solo og-url [paths] # un fixer / rutas concretas
  python3 .pipeline/auto-fixers.py verify --base main        # certifica LOTE MECÁNICO (FASE 8)
"""
import datetime
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CORRECT_EMAIL = "contacto@electricistaculiacanpro.mx"
BRAND_THEME = "#E36414"   # theme-color de la home (fuente de verdad)

# ── CUARENTENA (bk pendiente: contenido delgado / fuera de plantilla) ─────────────────────
# Estas páginas FALLAN gate-pagina.py por razones PREEXISTENTES (<150 tokens visibles únicos,
# o contacto/: 7 errores de plantilla). Si un fixer las toca, el verificador de FASE 7 las
# inspecciona, falla, y la corrida ENTERA no publica. Se saltan aquí hasta que el agente las
# enriquezca (diferenciar-colonia.py / decisor-negocio); al cerrar su tarea de backlog,
# QUITARLAS de esta lista para que los fixers pendientes (skip-link, etc.) las alcancen.
CUARENTENA = {
    "contacto/index.html",
    # blog/index.html: enriquecido 2026-08-04 (párrafo editorial único, 141->251 tokens) +
    # 5 tarjetas zombie corregidas (título/imagen/JSON-LD apuntaban al artículo equivocado) +
    # 2 blogPost faltantes añadidos al schema. Sale de CUARENTENA.
    # campestre, las-americas, lazaro-cardenas, libertad, nuevo-culiacan: diferenciadas
    # 2026-07-24 (contenido único real, ≥150 tokens, Jaccard <0.44 vs hermanas) — salen de
    # CUARENTENA en el mismo changeset que las enriquece.
    # pemex y recursos-hidraulicos: pasadas a noindex 2026-07-24 (decisor-negocio: colonias
    # oscuras sin notoriedad de búsqueda, Google no las indexaría aunque se diferenciaran).
    # Ya no aplica CUARENTENA: check-relleno.py y el anti-doorway de gate-pagina.py solo
    # evalúan páginas INDEXABLES, así que una noindex nunca vuelve a disparar el candado.
}


def es_noindex(h):
    return bool(re.search(r'<meta[^>]+name=["\']robots["\'][^>]*noindex', h, re.I))


def canonical_de(h):
    m = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)["\']', h, re.I)
    return m.group(1) if m else None


# ── Cada fixer: (id, descripcion, riesgo, detecta(h)->bool, arregla(h)->(h, n)) ──

def _det_ogurl(h):
    return (not es_noindex(h)) and canonical_de(h) and 'property="og:url"' not in h and "property='og:url'" not in h

def _fix_ogurl(h):
    can = canonical_de(h)
    def repl(m):
        return m.group(0) + "\n" + m.group(1) + '<meta property="og:url" content="%s">' % can
    return re.subn(r'(^[ \t]*)<link[^>]+rel=["\']canonical["\'][^>]*>', repl, h, count=1, flags=re.I | re.M)


# twitter:url faltante en página indexable → copia el canonical (mismo scope que og-url: solo
# indexables). Se inserta inmediatamente después de la última etiqueta twitter:* existente (si
# no hubiera ninguna, después de og:url; si tampoco, justo antes del canonical), replicando el
# estilo (self-closing " />" o ">") de la etiqueta vecina y su salto de línea/indentación si la
# vecina vive en su propia línea, o quedando en línea si las etiquetas van encadenadas sin
# separador. Nunca un valor hardcodeado (REGLAS.md 2026-06-17 SEO/SOCIAL leak): siempre copia el
# canonical de ESA página.
_TWITTER_TAG_RE = re.compile(r'<meta[^>]+name=["\']twitter:[a-zA-Z]+["\'][^>]*>', re.I)
_OGURL_TAG_RE = re.compile(r'<meta[^>]+property=["\']og:url["\'][^>]*>', re.I)
_CANONICAL_TAG_RE = re.compile(r'(^[ \t]*)(<link[^>]+rel=["\']canonical["\'][^>]*>)', re.I | re.M)

def _det_twitterurl(h):
    return (not es_noindex(h)) and canonical_de(h) and 'name="twitter:url"' not in h and "name='twitter:url'" not in h

def _twitterurl_tras(h, match, can):
    """Inserta <meta name="twitter:url"> justo después de `match`, replicando su estilo de
    cierre (self-closing " />" o ">") y, si la vecina termina su línea, su indentación."""
    closer = ' />' if match.group(0).rstrip().endswith('/>') else '>'
    newtag = '<meta name="twitter:url" content="%s"%s' % (can, closer)
    end = match.end()
    if end < len(h) and h[end] == '\n':
        line_start = h.rfind('\n', 0, match.start()) + 1
        indent = re.match(r'[ \t]*', h[line_start:match.start()]).group(0)
        return h[:end] + '\n' + indent + newtag + h[end:]
    return h[:end] + newtag + h[end:]

def _fix_twitterurl(h):
    can = canonical_de(h)
    if not can:
        return h, 0
    tw_matches = list(_TWITTER_TAG_RE.finditer(h))
    if tw_matches:
        return _twitterurl_tras(h, tw_matches[-1], can), 1
    og_m = _OGURL_TAG_RE.search(h)
    if og_m:
        return _twitterurl_tras(h, og_m, can), 1
    def repl(m):
        indent, tag = m.group(1), m.group(2)
        return indent + '<meta name="twitter:url" content="%s">\n' % can + indent + tag
    return _CANONICAL_TAG_RE.subn(repl, h, count=1)


def _det_theme(h):
    return '#0066cc' in h and 'name="theme-color"' in h

def _fix_theme(h):
    return re.subn(r'(name=["\']theme-color["\'][^>]*content=["\'])#0066cc', r'\g<1>' + BRAND_THEME, h, flags=re.I)


# Email contaminado de la plantilla ORIGEN (cualquier email con "plomero" en el dominio)
def _det_email(h):
    return bool(re.search(r'[\w.%+-]+@[\w.-]*plomero[\w.-]*', h, re.I))

def _fix_email(h):
    return re.subn(r'[\w.%+-]+@[\w.-]*plomero[\w.-]*', CORRECT_EMAIL, h, flags=re.I)


_ROBOTS = '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">'

def _det_robots(h):
    return (not es_noindex(h)) and canonical_de(h) and not re.search(r'<meta[^>]+name=["\']robots["\']', h, re.I)

def _fix_robots(h):
    def repl(m):
        return m.group(1) + _ROBOTS + "\n" + m.group(0)
    return re.subn(r'(^[ \t]*)<link[^>]+rel=["\']canonical["\'][^>]*>', repl, h, count=1, flags=re.I | re.M)


# ── color off-brand → paleta de marca (NARANJA + AZUL). CALIBRADO: el azul que NO es de
#    marca se remapea al AZUL DE MARCA (#1e40af); rojo/morado → naranja #C2410C; verde
#    decorativo → verde de marca #22c55e; fondos claros → tinte naranja #FFF7ED.
#    CONSERVA: azules de marca #1e40af/#0f4fa8/#1a73e8/#0d3f8a, #22c55e, WhatsApp
#    #25d366/#128c7e, logo Google #4285f4/#ea4335/#34a853/#fbbc05, grises slate.
#    Espejo del check 11b de check-plantilla.py. ──
_COLOR_LIGHT_BG = ("#e0f2fe", "#f0f9ff", "#bae6fd", "#e8f4fd", "#f0f8ff",
                   "#fef2f2", "#dcfce7", "#f0fdf4", "#ecfdf5")                 # → tinte naranja
_COLOR_BLUE = ("#0066cc", "#0284c7", "#0369a1", "#004499", "#0c4a6e",
               "#0ea5e9", "#075985", "#1a5276", "#2c3e50")                    # azul-no-marca → azul de marca
_COLOR_RED_PURPLE = ("#667eea", "#764ba2", "#dc2626", "#dc3545", "#b91c1c", "#991b1b")  # → naranja
_COLOR_GREEN = ("#059669", "#166534", "#16a34a", "#28a745", "#10b981")        # verde decorativo → verde de marca
_COLOR_OFFBRAND = _COLOR_LIGHT_BG + _COLOR_BLUE + _COLOR_RED_PURPLE + _COLOR_GREEN

def _sin_svg(h):
    """Quita los bloques <svg>…</svg> (para detectar sin tocar arte vectorial)."""
    return re.sub(r"<svg\b.*?</svg>", " ", h, flags=re.S | re.I)

def _det_color(h):
    low = _sin_svg(h).lower()
    return any(c in low for c in _COLOR_OFFBRAND)

def _fix_color(h):
    # PROTEGER los <svg>: el reemplazo global ciego podía repintar un fill legítimo
    # dentro de arte vectorial — se apartan los bloques svg, se sanan los colores del
    # resto, y se restauran intactos. (La CALIBRACIÓN de la denylist se conserva: aquí
    # el AZUL SÍ es de marca — azul-stray → #1e40af, NO a naranja.)
    n = 0
    svgs = []
    def _stash(m):
        svgs.append(m.group(0))
        return "\x00SVG%d\x00" % (len(svgs) - 1)
    h = re.sub(r"<svg\b.*?</svg>", _stash, h, flags=re.S | re.I)
    for c in _COLOR_LIGHT_BG:
        h, k = re.subn(re.escape(c), "#FFF7ED", h, flags=re.I); n += k
    for c in _COLOR_BLUE:
        h, k = re.subn(re.escape(c), "#1e40af", h, flags=re.I); n += k
    for c in _COLOR_RED_PURPLE:
        h, k = re.subn(re.escape(c), "#C2410C", h, flags=re.I); n += k
    for c in _COLOR_GREEN:
        h, k = re.subn(re.escape(c), "#22c55e", h, flags=re.I); n += k
    h = re.sub(r"\x00SVG(\d+)\x00", lambda m: svgs[int(m.group(1))], h)
    return h, n


# ── tercer tono latente de estrellitas (bk-3bd33864 / REGLAS.md color-muerto-FBBF24):
#    el <style> crítico inline de ~674 páginas trae .rating-stars{color:#FBBF24} (1.67:1).
#    Hoy lo tapa styles.<hash>.css (#B45309, ya corregido), pero es bomba latente (flash de
#    carga / reorden de hojas). Mismo destino que la remediación FBBC04/FFA000 → #B45309. ──
def _det_star(h):
    return "fbbf24" in _sin_svg(h).lower()

def _fix_star(h):
    n = 0
    svgs = []
    def _stash(m):
        svgs.append(m.group(0))
        return "\x00SVG%d\x00" % (len(svgs) - 1)
    h = re.sub(r"<svg\b.*?</svg>", _stash, h, flags=re.S | re.I)
    h, n = re.subn(r"#FBBF24", "#B45309", h, flags=re.I)
    h = re.sub(r"\x00SVG(\d+)\x00", lambda m: svgs[int(m.group(1))], h)
    return h, n


# ── SVG decorativo sin aria-hidden en los botones flotantes (bk-08a2d9d5 / REGLAS.md
#    svg-aria-hidden-cta-20260628): el <a class="floating-btn"> ya trae aria-label; el svg
#    interior debe llevar aria-hidden="true" (patrón ya aplicado en la home). ──
_FLOAT_SVG = re.compile(r'(<a[^>]*class="[^"]*floating-btn[^"]*"[^>]*>\s*)<svg(?![^>]*aria-hidden)', re.I)

def _det_svg_float(h):
    return bool(_FLOAT_SVG.search(h))

def _fix_svg_float(h):
    return _FLOAT_SVG.subn(r'\g<1><svg aria-hidden="true"', h)


# ── SVG decorativo sin aria-hidden dentro de <a>/<button> con NOMBRE ACCESIBLE de texto
#    visible (hallazgo a11y-004, corrida 2026-08-03): los CTA de WhatsApp/Llamar del hero,
#    exit-popup y whatsapp-cta-box ya son autodescriptivos por su texto ("WhatsApp: 667 392
#    2273", "Llamar Ahora", "Abrir Chat"); el <svg> decorativo dentro NO debe anunciarse aparte.
#    Distinto de svg-aria-float (botones flotantes icon-only, ya cubiertos arriba y excluidos
#    aquí por su clase floating-btn). Solo aplica si hay texto visible tras el </svg> — un
#    control icon-only NO se toca aquí (necesitaría aria-label en el padre, no aria-hidden). ──
_CTA_SVG = re.compile(r'<(a|button)\b([^>]*)>(\s*)<svg(?![^>]*aria-hidden)([^>]*)>(.*?)</svg>(.*?)</\1>', re.I | re.S)

def _det_svg_cta(h):
    for m in _CTA_SVG.finditer(h):
        if 'floating-btn' in m.group(2).lower():
            continue
        if re.sub(r'<[^>]+>', '', m.group(6)).strip():
            return True
    return False

def _fix_svg_cta(h):
    count = [0]
    def repl(m):
        if 'floating-btn' in m.group(2).lower():
            return m.group(0)
        if not re.sub(r'<[^>]+>', '', m.group(6)).strip():
            return m.group(0)
        count[0] += 1
        return re.sub(r'<svg(?![^>]*aria-hidden)', '<svg aria-hidden="true"', m.group(0), count=1, flags=re.I)
    new_h = _CTA_SVG.sub(repl, h)
    return new_h, count[0]


# ── '.rating-divider' (el separador '·' del badge de reseñas) sin aria-hidden (hallazgo
#    a11y-007, 2026-08-03): es puramente decorativo (un carácter '·' entre "4.8" y "150+
#    reseñas"), su bajo contraste (1.33:1) es aceptable SOLO si está fuera del árbol accesible;
#    hoy se expone al lector de pantalla sin estarlo. ──
_RATING_DIVIDER = re.compile(r'<span class="rating-divider"(?![^>]*aria-hidden)>', re.I)

def _det_rating_divider(h):
    return bool(_RATING_DIVIDER.search(h))

def _fix_rating_divider(h):
    return _RATING_DIVIDER.subn('<span class="rating-divider" aria-hidden="true">', h)


# ── iframe de Google Maps sin title (HISTORIAL a11y-iframe-maps-title-20260714): sin
#    nombre accesible, un lector de pantalla lo anuncia como "iframe" sin propósito
#    (WCAG 4.1.2/2.4.1). Solo toca el embed de maps, no el iframe oculto de GTM. ──
_MAPS_IFRAME = re.compile(r'(<iframe(?![^>]*\btitle=)[^>]*\bsrc="[^"]*maps/embed[^"]*"[^>]*)(>)', re.I)

def _det_maps_iframe(h):
    return bool(_MAPS_IFRAME.search(h))

def _fix_maps_iframe(h):
    return _MAPS_IFRAME.subn(r'\g<1> title="Mapa de ubicación en Culiacán"\g<2>', h)


# ── iframe noscript de Google Tag Manager sin title (misma familia que maps-iframe-title,
#    hallazgo a11y-008 2026-07-17): auditores automáticos (axe frame-title) lo marcan en las
#    ~692 páginas que lo incluyen. Está oculto (0x0, display:none) así que los lectores de
#    pantalla lo ignoran en la práctica, pero el nombre accesible es gratis de añadir. ──
_GTM_IFRAME = re.compile(r'(<iframe(?![^>]*\btitle=)[^>]*\bsrc="https://www\.googletagmanager\.com/ns\.html[^"]*"[^>]*)(>)', re.I)

def _det_gtm_iframe(h):
    return bool(_GTM_IFRAME.search(h))

def _fix_gtm_iframe(h):
    return _GTM_IFRAME.subn(r'\g<1> title="Google Tag Manager"\g<2>', h)


# ── logo de header sin optimizar en páginas de colonia (hallazgo links-002 2026-07-25):
#    626 de las 642 colonias cargan el logo del header con la variante optimizada
#    (logo-256w.webp, 10.4KB); 16 (justo las prominentes/indexables) quedaron con el
#    original sin comprimir (electricista-culiacan-pro-logo.webp, 29KB) porque al
#    promoverlas noindex→indexable se editó el markup y no se propagó el asset optimizado.
#    Patrón exclusivo de colonias: el path relativo de 3 niveles (../../../) solo aparece
#    en servicios/electricista-colonias-culiacan/<slug>/; las páginas de servicio (2
#    niveles, ../../) usan el logo SIN optimizar a propósito en el FOOTER (lo exige
#    validate-landing.sh), así que este fixer no debe tocarlas — el patrón de 3 niveles
#    ya las excluye. NO tocar el campo "logo" de JSON-LD (regla jsonld-logo-brand-asset-
#    20260626): las colonias no declaran ese campo, solo el <img> del header. ──
_COLONIA_LOGO = re.compile(r'(<img src=")\.\./\.\./\.\./assets/images/electricista-culiacan-pro-logo\.webp(")')

def _det_colonia_logo(h):
    return bool(_COLONIA_LOGO.search(h))

def _fix_colonia_logo(h):
    return _COLONIA_LOGO.subn(r'\g<1>../../../assets/images/optimizadas/logo-256w.webp\g<2>', h)


# ── skip-link de accesibilidad (bk-e8643041): réplica EXACTA del de la home (fuente de
#    verdad) en las páginas que no lo tienen. Receta estrecha: (1) <a> pegado tras <body>,
#    (2) regla .skip-link:focus en el <style> crítico, (3) ancla: id="main-content" en el
#    primer <main>/<section> tras </header> — si ese elemento ya tiene id, se apunta el
#    href al id existente en vez de duplicar. Páginas sin </header> NO se tocan (quedan
#    para edición normal: son 4, caben en el cap de 18). ──
_SKIP_A = ('<a href="#main-content" class="skip-link" style="position:absolute;top:-40px;left:0;'
           'background:#1e40af;color:#fff;padding:8px 16px;z-index:100;font-size:14px;'
           'transition:top .2s">Saltar al contenido</a>')
_SKIP_CSS = '.skip-link:focus{top:0;min-height:44px;display:flex;align-items:center;box-sizing:border-box}'

def _det_skiplink(h):
    return ("skip-link" not in h) and ("</header>" in h) and ("<body" in h) and ("</style>" in h)

def _fix_skiplink(h):
    i = h.find("</header>")
    m = re.search(r"<(main|section)\b([^>]*)>", h[i:i + 600], re.I)
    if not m:
        return h, 0
    tag_attrs = m.group(2)
    mid = re.search(r'id=["\']([^"\']+)["\']', tag_attrs)
    if mid:
        ancla = mid.group(1)          # ya tiene id → el href apunta ahí
        skip_a = _SKIP_A.replace("#main-content", "#" + ancla)
    else:                             # sin id → se le pone main-content (como la home)
        abs_start = i + m.start()
        h = h[:abs_start] + "<%s id=\"main-content\"%s>" % (m.group(1), tag_attrs) + h[i + m.end():]
        skip_a = _SKIP_A
    h2, n1 = re.subn(r"(<body[^>]*>)", r"\g<1>" + skip_a.replace("\\", "\\\\"), h, count=1, flags=re.I)
    if not n1:
        return h, 0
    h3 = h2.replace("</style>", _SKIP_CSS + "</style>", 1)
    return h3, 1


# ── .whatsapp-cta-button / .service-cta usados en el markup pero SIN su regla en el <style>
#    crítico inline (33 páginas: index.html + 32 de servicio) — MISMA FAMILIA que .sr-only
#    2026-06-16 / .hero-cta-buttons 2026-06-17 / .floating-btn 2026-06-20 / hamburguesa-aria
#    2026-06-21: el botón CTA de WhatsApp con ícono ("Solicitar por WhatsApp") y el enlace
#    .service-cta de las tarjetas de servicio (.card.card--img) dependen de reglas que solo
#    viven en styles.css (servido, cacheado immutable) y no se reflejan en el CSS crítico
#    inline de cada página — durante la ventana de carga async del CSS externo el botón/tarjeta
#    se renderiza sin estilo (CTA roto visualmente). Reglas copiadas TAL CUAL de styles.css
#    (sin los :hover, que no aplican al crítico). Verificado: las 33 páginas afectadas
#    necesitan AMBOS selectores a la vez (ninguna tiene uno sin el otro), así que se apenda
#    el bloque completo en una sola pasada. ──
_SERVICE_CTA_CSS = (
    '.whatsapp-cta-button{display:inline-flex;align-items:center;gap:0.75rem;padding:1rem 2rem;'
    'background:#FFFFFF;color:#075E54;font-size:1.125rem;font-weight:700;text-decoration:none;'
    'border-radius:12px;box-shadow:0 4px 12px rgba(0,0,0,0.15);transition:all 0.3s ease;'
    'white-space:nowrap}'
    '.whatsapp-cta-button svg{flex-shrink:0}'
    '.service-cta{font-size:0.9rem;margin-top:0.5rem}'
    '.card.card--img .service-cta strong{display:none !important}'
    '.card.card--img .service-cta{display:block !important;margin:auto 1.5rem 1.5rem 1.5rem !important;'
    'margin-top:auto !important;padding:0.75rem 1.25rem !important;background:#C2410C !important;'
    'color:#ffffff !important;text-align:center !important;border-radius:8px !important;'
    'font-weight:600 !important;font-size:0.95rem !important;text-decoration:none !important;'
    'transition:background 0.2s ease !important}'
)

def _det_service_cta_critical(h):
    st = "\n".join(re.findall(r'<style[^>]*>(.*?)</style>', h, re.S))
    wa_falta = bool(re.search(r'class="[^"]*whatsapp-cta-button', h)) and '.whatsapp-cta-button' not in st
    sc_falta = bool(re.search(r'class="[^"]*service-cta', h)) and '.service-cta' not in st
    return wa_falta or sc_falta

def _fix_service_cta_critical(h):
    if "</style>" not in h:
        return h, 0
    return h.replace("</style>", _SERVICE_CTA_CSS + "</style>", 1), 1


# ── skip-link :focus nunca entra al viewport (revisor-móvil mov-003, 2026-07-26): el <a
#    class="skip-link"> lleva `top:-40px` en el ATRIBUTO style inline, que por especificidad
#    gana a la regla de clase `.skip-link:focus{top:0;...}` del <style> crítico — un usuario
#    de teclado nunca ve el control aunque su tamaño (44px) ya esté bien. Fix mínimo: forzar
#    top:0 con !important solo en esa regla (no toca el resto de la declaración). ──
_SKIPLINK_FOCUS = re.compile(r'(\.skip-link:focus\{)top:0;')

def _det_skiplink_focus_important(h):
    m = _SKIPLINK_FOCUS.search(h)
    return bool(m) and "top:0 !important" not in h

def _fix_skiplink_focus_important(h):
    return _SKIPLINK_FOCUS.subn(r'\g<1>top:0 !important;', h)


# ── texto blanco invisible en el hero móvil (revisor-a11y a11y-001, 2026-07-26): 14 páginas
#    de servicio tienen <p style="color: #fff; ...">Atendemos AHORA...</p> justo debajo del
#    hero, pero @media(max-width:768px) fuerza .hero-content{background:#fff !important} →
#    texto blanco sobre fondo blanco (1.00:1), invisible en móvil. index.html (fuente de
#    verdad) no tiene este bloque; el color correcto es el texto oscuro estándar del sitio. ──
# CORRECCIÓN 2026-07-26 (verificador, misma corrida): la 1ª versión de este fixer cambiaba
# color:#fff → color:#475569 SIN mirar el breakpoint. `.hero-content` solo tiene
# background:#fff dentro de @media(max-width:768px) (móvil); en escritorio (>768px) el fondo
# real es la foto del hero con overlay oscuro semitransparente, donde el texto SÍ debe ser
# blanco (contraste 11.67:1 con #fff; con #475569 cae a 1.54:1 — regresión, no fix). La receta
# correcta es responsive: clase + regla en el CSS compartido, solo bajo el breakpoint móvil.
_HERO_ATENDEMOS = re.compile(
    r'<p class="hero-atendemos-ahora" style="color: #fff; margin-top: 1rem; font-size: 0\.9rem; text-align: center;">\s*'
    r'(?:⚡\s*)?<strong>Atendemos AHORA</strong>'
)
_HERO_WHITE_TEXT = re.compile(
    r'<p style="color: #(?:fff|475569)(; margin-top: 1rem; font-size: 0\.9rem; text-align: center;">\s*'
    r'(?:⚡\s*)?<strong>Atendemos AHORA</strong>)'
)

def _det_hero_white_text(h):
    return bool(_HERO_WHITE_TEXT.search(h)) and not _HERO_ATENDEMOS.search(h)

def _fix_hero_white_text(h):
    return _HERO_WHITE_TEXT.subn(r'<p class="hero-atendemos-ahora" style="color: #fff\g<1>', h)


# ── fuentes duplicadas byte a byte (revisor-perf perf-001, 2026-07-26): inter-500.woff2 e
#    inter-600.woff2 son copias EXACTAS de inter-400.woff2 (mismo SHA256) y montserrat-700.woff2
#    copia exacta de montserrat-800.woff2, pero cada @font-face apunta a una URL distinta →
#    el navegador descarga los mismos bytes 3 (Inter) y 2 (Montserrat) veces por página. Como
#    el contenido YA es idéntico, apuntar todos los pesos a un solo archivo no cambia el
#    render (0 diferencia visual), solo evita la descarga repetida. Vive en el <style> crítico
#    INLINE de cada página (no solo en los 3 CSS compartidos). ──
_FONT_DEDUP_MAP = (
    ("assets/fonts/inter-500.woff2", "assets/fonts/inter-400.woff2"),
    ("assets/fonts/inter-600.woff2", "assets/fonts/inter-400.woff2"),
    ("assets/fonts/montserrat-700.woff2", "assets/fonts/montserrat-800.woff2"),
)

def _det_font_dedup(h):
    return any(old in h for old, _ in _FONT_DEDUP_MAP)

def _fix_font_dedup(h):
    n = 0
    for old, new in _FONT_DEDUP_MAP:
        h, k = re.subn(re.escape(old), new, h)
        n += k
    return h, n


# ── contacto/index.html y privacidad/index.html HUÉRFANAS (revisor-links links-001/002,
#    revisor-seo seo-001, revisor-gsc gsc-contacto-rastreada-sin-indexar, 2026-07-26): el ÚNICO
#    href="/contacto/" del sitio es su propio nav (autoenlace); las 687 páginas restantes solo
#    enlazan #contacto (ancla de la home) y /terminos/ en el footer. privacidad/ recibe 1 solo
#    inbound (desde terminos/). Se añaden los 2 enlaces al footer, junto a Términos (mismo
#    patrón/estilo), en TODAS las páginas — soluciona la orfandad sin tocar contacto/index.html
#    (que sigue en CUARENTENA: su contenido delgado es tarea aparte del backlog). ──
_FOOTER_TERMINOS = re.compile(
    r'(Todos los derechos reservados\. \| <a href="/terminos/" style="color:inherit;text-decoration:underline">Términos</a>)(</p>)'
)

def _det_footer_contacto_privacidad(h):
    m = _FOOTER_TERMINOS.search(h)
    if not m:
        return False
    return "/contacto/" not in h[m.end():m.end() + 200]

def _fix_footer_contacto_privacidad(h):
    return _FOOTER_TERMINOS.subn(
        r'\g<1> | <a href="/contacto/" style="color:inherit;text-decoration:underline">Contacto</a>'
        r' | <a href="/privacidad/" style="color:inherit;text-decoration:underline">Aviso de Privacidad</a>\g<2>',
        h)


# ── .breadcrumb-link inline sin tap-target 44px + color #E36414 bajo contraste (~2.9:1,
#    falla WCAG AA) — MISMA receta ya aplicada a mano el 2026-07-06 en 12 páginas de servicio
#    (A11Y/BREADCRUMB-CONTRASTE-TAPTARGET), aquí se registra para las 20 restantes + futuras
#    regresiones. Vive en el <style> crítico INLINE por página (no en el CSS compartido). ──
_BREADCRUMB_BLOCK = re.compile(r"(\.breadcrumb-link\s*\{)([^}]*)(\})")

def _det_breadcrumb_taptarget(h):
    m = _BREADCRUMB_BLOCK.search(h)
    if not m:
        return False
    decl = m.group(2)
    return "color: #E36414" in decl or "color:#E36414" in decl or "min-height" not in decl

def _fix_breadcrumb_taptarget(h):
    m = _BREADCRUMB_BLOCK.search(h)
    if not m:
        return h, 0
    decl = m.group(2)
    n = 0
    if "min-height" not in decl:
        newdecl = decl.rstrip()
        if not newdecl.endswith(";"):
            newdecl += ";"
        newdecl += "\n            display: inline-flex;\n            align-items: center;\n            min-height: 44px;\n        "
        decl = newdecl
        n += 1
    if "color: #E36414" in decl:
        decl = decl.replace("color: #E36414", "color: #C2410C", 1)
        n += 1
    if not n:
        return h, 0
    h2 = h[:m.start()] + m.group(1) + decl + m.group(3) + h[m.end():]
    return h2, n


# ── contraste del CTA del popup de salida (revisor-a11y, 2026-07-27): el
#    <a id="exit-popup-whatsapp"> de #exit-intent-popup lleva `background:#22c55e;color:#fff`
#    en su ATRIBUTO style inline → 2.28:1 medido con Puppeteer, falla WCAG AA (4.5:1). El
#    resto del sitio ya migró ese verde al TEAL DE MARCA #075E54 (7.67:1) en el lote de
#    contraste del 2026-07-26 (whatsapp-cta-contrast / .hero-availability); el popup quedó
#    fuera. SCOPE ESTRECHO: solo el `background:#22c55e` DENTRO de la etiqueta <a> que lleva
#    id="exit-popup-whatsapp" — el botón FLOTANTE de WhatsApp (.floating-whatsapp) conserva
#    #22c55e, que sigue siendo legítimo por contrato de marca (CLAUDE.md), igual que el
#    .eta-dot. `color:#fff` NO se toca: sobre #075E54 ya da 7.67:1. ──
_EXIT_POPUP_WA_TAG = re.compile(r'<a\b[^>]*\bid=["\']exit-popup-whatsapp["\'][^>]*>', re.I)
_EXIT_POPUP_WA_BG = re.compile(r'background:\s*#22c55e', re.I)

def _det_exit_popup_wa_contrast(h):
    return any(_EXIT_POPUP_WA_BG.search(m.group(0)) for m in _EXIT_POPUP_WA_TAG.finditer(h))

def _fix_exit_popup_wa_contrast(h):
    n = 0
    def repl(m):
        nonlocal n
        tag, k = _EXIT_POPUP_WA_BG.subn("background:#075E54", m.group(0))
        n += k
        return tag
    h = _EXIT_POPUP_WA_TAG.sub(repl, h)
    return h, n


# ── contraste del CTA principal .btn-primary, contraparte del :root CRÍTICO INLINE (revisor-a11y
#    a11y-001, 2026-08-01): 44 páginas (index.html + zonas/servicios top-level) duplican --gradient-
#    brand en su <style> crítico para el render antes de que cargue el CSS async — mismo fix que el
#    asset fixer gradient-brand-contrast, pero aquí NO requiere bump de ?v= (es HTML propio de cada
#    página, no el CSS immutable compartido). ──
_GRADIENT_BRAND_INLINE = re.compile(r'--gradient-brand:linear-gradient\(135deg,#F97316 0%,#E36414 100%\)')

def _det_gradient_brand_inline(h):
    return bool(_GRADIENT_BRAND_INLINE.search(h))

def _fix_gradient_brand_inline(h):
    return _GRADIENT_BRAND_INLINE.subn('--gradient-brand:linear-gradient(135deg,#C2410C 0%,#7C2D12 100%)', h)


# ── .btn-primary con el gradiente ANTIGUO hardcodeado DIRECTO en el <style> crítico inline, sin
#    pasar por la variable --gradient-brand (revisor-a11y a11y-001, 2026-08-01 — 2ª instancia: el
#    fixer gradient-brand-inline de arriba solo cubre 44 páginas que declaran --gradient-brand
#    como custom property; estas 695 páginas escriben el valor directo dentro de la regla
#    .btn-primary{background:linear-gradient(...)}, verificador independiente 2026-08-02 lo cazó
#    tras la corrida anterior). 3 variantes vistas: 2-stop minúsculas (644 páginas de colonia),
#    2-stop mayúsculas (19 páginas de servicio) y 3-stop con un tono claro intermedio #fba336 (32
#    páginas tipo electricista-centro-culiacan). Mismos tonos ya aprobados por el contrato de
#    marca (#C2410C→#7C2D12, 5.18-9.37:1); el stop intermedio del 3-stop se remapea también a
#    #C2410C para no reintroducir el tono claro que fallaba contraste. ──
_GRADIENT_BTN_OLD = re.compile(
    r'linear-gradient\(135deg,#[fF]97316 0%,#[eE]36414 100%\)'
    r'|linear-gradient\(135deg,#fba336 0%,#f97316 45%,#e36414 100%\)'
)

def _det_gradient_btn_inline(h):
    return bool(_GRADIENT_BTN_OLD.search(h))

def _fix_gradient_btn_inline(h):
    def repl(m):
        if '45%' in m.group(0):
            return 'linear-gradient(135deg,#C2410C 0%,#C2410C 45%,#7C2D12 100%)'
        return 'linear-gradient(135deg,#C2410C 0%,#7C2D12 100%)'
    return _GRADIENT_BTN_OLD.subn(repl, h)


# ── preload del hero en WebP mientras el <picture> pinta AVIF (revisor-perf perf-001,
#    2026-08-01): el <link rel=preload as=image> de 32-34 páginas de servicio apunta a los
#    .webp del hero SIN type=, así que el navegador precarga el WebP a prioridad alta mientras
#    el <picture> (que sí lleva <source type=image/avif> primero) pinta el AVIF — el WebP nunca
#    se usa, doble descarga en el camino crítico del LCP. index.html ya lo hace bien. Los 3
#    archivos .avif del hero (500w/800w/1200w) ya existen en disco (recodificados 2026-07-25). ──
_HERO_PRELOAD_WEBP = re.compile(
    r'<link rel="preload" as="image"\s*\n(\s*)href="([^"]*hero-electricista-culiacan-)1200w\.webp"\s*\n'
    r'\s*imagesrcset="[^"]*hero-electricista-culiacan-500w\.webp 500w,\s*\n'
    r'\s*[^"]*hero-electricista-culiacan-800w\.webp 800w,\s*\n'
    r'\s*[^"]*hero-electricista-culiacan-1200w\.webp 1200w"\s*\n'
    r'(\s*)imagesizes="([^"]*)"\s*\n'
    r'(\s*)fetchpriority="high">'
)

def _det_hero_preload_avif(h):
    return bool(_HERO_PRELOAD_WEBP.search(h))

def _fix_hero_preload_avif(h):
    def repl(m):
        indent, base, sizes = m.group(1), m.group(2), m.group(4)
        return (
            '<link rel="preload" as="image"\n'
            '%shref="%s500w.avif"\n'
            '%simagesrcset="%s500w.avif 500w,\n'
            '%s             %s800w.avif 800w,\n'
            '%s             %s1200w.avif 1200w"\n'
            '%simagesizes="%s"\n'
            '%stype="image/avif"\n'
            '%sfetchpriority="high">'
        ) % (indent, base, indent, base, indent, base, indent, base,
             indent, sizes, indent, indent)
    return _HERO_PRELOAD_WEBP.subn(repl, h)


# ── <meta name=keywords> en páginas indexables (revisor-seo seo-013, 2026-08-01): Google lo
#    ignora desde 2009, peso muerto en el <head> que además expone el mapa de keywords
#    objetivo a competidores. Scope: solo indexables (una noindex no necesita limpieza SEO). ──
_META_KEYWORDS = re.compile(r'<meta name="keywords"[^>]*>')

def _det_meta_keywords(h):
    return (not es_noindex(h)) and bool(_META_KEYWORDS.search(h))

def _fix_meta_keywords(h):
    return _META_KEYWORDS.subn('', h)


# ── botón secundario "Llamar" del hero con contraste insuficiente (revisor-a11y a11y-002,
#    2026-08-01): style inline background:#fff;color:#E36414;border:2px solid #E36414 da
#    3.44:1 (falla AA para texto normal) en 33 páginas. Style de atributo, no toca CSS
#    compartido → sin bump de ?v=/sw.js. ──
_LLAMAR_BTN = re.compile(r'background: #fff; color: #E36414; border: 2px solid #E36414;')

def _det_llamar_btn_contrast(h):
    return bool(_LLAMAR_BTN.search(h))

def _fix_llamar_btn_contrast(h):
    return _LLAMAR_BTN.subn('background: #fff; color: #C2410C; border: 2px solid #C2410C;', h)


# ── bloque "Colonias Cercanas" enlazando a colonias NOINDEX (revisor-seo seo-001, 2026-08-01,
#    escala bk-ed69bf02): las 642 páginas de colonia replican el MISMO bloque estático de 4
#    <li> apuntando siempre a {chapultepec, centro, las-quintas, lomas-del-boulevard} — 2 de
#    ellas noindex, así que las páginas indexables (autoridad) más enlazadas del sitio
#    (644/638 enlaces entrantes) son invisibles para Google. Fix ACOTADO (no rediseña la
#    lógica geográfica completa, ver bk-a2a5003c para eso): reemplaza SOLO los 2 destinos
#    noindex por 2 colonias indexables reales, con auto-exclusión si la propia página ES uno
#    de los reemplazos (evita auto-enlace, usando el slug propio vía canonical_de). ──
_CHAPULTEPEC_LI = '<li><a href="/servicios/electricista-colonias-culiacan/chapultepec/">Chapultepec</a></li>'
_LOMAS_LI = '<li><a href="/servicios/electricista-colonias-culiacan/lomas-del-boulevard/">Lomas del Boulevard</a></li>'
_COLONIA_REPL_A = ('tres-rios', 'Tres Ríos')
_COLONIA_REPL_A_FALLBACK = ('zona-dorada', 'Zona Dorada')
_COLONIA_REPL_B = ('rafael-buelna', 'Rafael Buelna')
_COLONIA_REPL_B_FALLBACK = ('las-americas', 'Las Américas')

def _det_colonias_cercanas_noindex(h):
    return _CHAPULTEPEC_LI in h or _LOMAS_LI in h

def _fix_colonias_cercanas_noindex(h):
    can = canonical_de(h) or ""
    m = re.search(r'electricista-colonias-culiacan/([a-z0-9-]+)/$', can)
    own_slug = m.group(1) if m else None
    a_slug, a_name = _COLONIA_REPL_A_FALLBACK if own_slug == _COLONIA_REPL_A[0] else _COLONIA_REPL_A
    b_slug, b_name = _COLONIA_REPL_B_FALLBACK if own_slug == _COLONIA_REPL_B[0] else _COLONIA_REPL_B
    new_a = '<li><a href="/servicios/electricista-colonias-culiacan/%s/">%s</a></li>' % (a_slug, a_name)
    new_b = '<li><a href="/servicios/electricista-colonias-culiacan/%s/">%s</a></li>' % (b_slug, b_name)
    n = 0
    if _CHAPULTEPEC_LI in h:
        h = h.replace(_CHAPULTEPEC_LI, new_a)
        n += 1
    if _LOMAS_LI in h:
        h = h.replace(_LOMAS_LI, new_b)
        n += 1
    return h, n


# ── nav-link con ancla de scroll en vez de URL real (revisor-links links-001, revisor-gsc
#    gsc-hub-servicios-nunca-rastreado, 2026-07-29): el fix de la regla [2026-07-27]
#    SEO/NAV-ANCLA-NO-ES-ENLACE-INTERNO se aplicó SOLO a index.html — las otras 689 páginas
#    siguen con href="/#servicios"/href="/#contacto" en su propio nav (ancla de scroll a la
#    HOME, no una URL real; Googlebot no lo cuenta como enlace interno). Es la causa raíz
#    confirmada por 3 revisores independientes de por qué /servicios/ lleva 4+ meses sin
#    rastrear. CUBRE DOS markups: (a) el <a class="nav-link"> del header, y (b) el <a> "pelón"
#    (sin clase) del <nav class="footer-nav"> del footer de los blogs — MISMA FAMILIA que
#    footer-nav 2026-07-23/07-27, un segundo lugar donde el mismo patrón vive sin la clase que
#    el primer barrido asumía. No toca #zonas/#sobre-nosotros (no son páginas reales) ni el
#    link inline con estilo propio de gracias/index.html (caso único, corregido a mano). Verificador
#    2026-07-29 (ronda 1) lo cazó: 10 blogs con el <a> del footer sin class="nav-link" seguían
#    en /#servicios//#contacto tras la 1ª versión de este fixer. CUARENTENA (blog/index.html,
#    contacto/index.html) se salta como el resto de fixers vía cmd_run. ──
_NAV_SERVICIOS = re.compile(r'href="/#servicios"(\s+class="nav-link"|>Servicios</a>)')
_NAV_CONTACTO = re.compile(r'href="/#contacto"(\s+class="nav-link"|>Contacto</a>)')

def _det_navlink_ancla(h):
    return bool(_NAV_SERVICIOS.search(h) or _NAV_CONTACTO.search(h))

def _fix_navlink_ancla(h):
    h, n1 = _NAV_SERVICIOS.subn(r'href="/servicios/"\g<1>', h)
    h, n2 = _NAV_CONTACTO.subn(r'href="/contacto/"\g<1>', h)
    return h, n1 + n2


# ── párrafo del bloque "CTA de Emergencias" sin color explícito (revisor-a11y a11y-001,
#    2026-07-29): el <p> hereda color:#fff del <section> padre, pero la regla global
#    p{color:var(--text-light)} (selector de tipo) GANA por especificidad a la herencia →
#    texto gris #475569 sobre el gradiente naranja (2.42:1, peor que el 2.99:1 del <h2>
#    vecino que sí lleva color:#FFF explícito). Restaura el color blanco explícito que el
#    diseño claramente pretendía (mismo <section style="...;color:#fff"> y <h2 style="color:#FFF">
#    ya lo hacen). NO toca el gradiente de fondo en sí (esa es la decisión de marca pendiente
#    bk-a259e406, ver hallazgo a11y-005/010: sigue igual de marginal que el h2, no empeora). ──
_CTA_EMERGENCIA_P = re.compile(r'<p style="(font-size:1\.125rem;margin-bottom:2rem;line-height:1\.7)">')

def _det_cta_emergencia_p_color(h):
    return bool(_CTA_EMERGENCIA_P.search(h))

def _fix_cta_emergencia_p_color(h):
    return _CTA_EMERGENCIA_P.subn(r'<p style="color:#fff;\g<1>">', h)


# ── botón CTA no-flotante en #22c55e dentro del bloque "CTA de Emergencias" (revisor-a11y
#    a11y-002, 2026-07-29): #22c55e está reservado por contrato de marca (CLAUDE.md) para el
#    botón FLOTANTE de WhatsApp; este es un botón normal (btn-primary) que lo tomó prestado y
#    da 2.28:1 (falla WCAG AA). Mismo criterio ya aplicado al popup de salida 2026-07-27
#    (exit-popup-whatsapp-contrast): remapea a TEAL DE MARCA #075E54 (7.67:1), sin tocar el
#    botón flotante real (.floating-whatsapp/.floating-btn--whatsapp, patrón distinto). ──
_CTA_EMERGENCIA_BTN = re.compile(r'background:#22c55e;box-shadow:0 10px 24px rgba\(37,211,102,0\.3\)')

def _det_cta_emergencia_btn(h):
    return bool(_CTA_EMERGENCIA_BTN.search(h))

def _fix_cta_emergencia_btn(h):
    return _CTA_EMERGENCIA_BTN.subn('background:#075E54;box-shadow:0 10px 24px rgba(7,94,84,0.3)', h)


# ── var(--brand-light) (#F97316) como color de TEXTO en spans "Ver más/Ver precios →"
#    (revisor-a11y a11y-004, 2026-07-29): #F97316 nunca alcanza 4.5:1 como texto sobre fondos
#    claros (2.66-2.80:1). Las 20 páginas afectadas NO declaran --brand-dark en su :root (a
#    diferencia de index.html), así que usar var(--brand-dark) resolvería a inválido/heredado
#    — se usa el HEX literal #C2410C (5.02-5.18:1), consistente con el resto del sitio. ──
_BRAND_LIGHT_TEXT = re.compile(r'style="color:var\(--brand-light\);font-weight:600"')

def _det_brand_light_text(h):
    return bool(_BRAND_LIGHT_TEXT.search(h))

def _fix_brand_light_text(h):
    return _BRAND_LIGHT_TEXT.subn('style="color:#C2410C;font-weight:600"', h)


# ── var(--brand)/#E36414 como color de TEXTO en atributos style= (pensador 2026-09-23):
#    591 textos en 41 páginas usan el naranja de marca como color de texto en style= sobre
#    fondo claro (blanco, #F9F9F9, #F8FAFC, #FFF7ED): contraste 3.27-3.44:1, falla WCAG AA
#    (4.5). Se remapea a HEX literal #C2410C (≥4.9:1), el naranja de texto del contrato de
#    marca. Solo la propiedad `color`, NUNCA background-color/border-color (el lookbehind
#    negativo evita casar esas), y nunca dentro de bloques <style> (solo atributos style=). ──
_BRAND_TEXT_INLINE_ATTR = re.compile(r'style="([^"]*)"')
_BRAND_TEXT_INLINE_PROP = re.compile(r'(?<![-\w])color\s*:\s*(?:var\(--brand\)|#[Ee]36414)(?![\w-])')

def _det_brand_text_inline(h):
    for m in _BRAND_TEXT_INLINE_ATTR.finditer(h):
        if _BRAND_TEXT_INLINE_PROP.search(m.group(1)):
            return True
    return False

def _fix_brand_text_inline(h):
    n = [0]
    def _sub_attr(m):
        val, cnt = _BRAND_TEXT_INLINE_PROP.subn('color:#C2410C', m.group(1))
        n[0] += cnt
        return 'style="%s"' % val
    h2 = _BRAND_TEXT_INLINE_ATTR.sub(_sub_attr, h)
    return h2, n[0]


# ── menú hamburguesa de blogs sin aria-expanded dinámico (revisor-a11y a11y-003 + revisor-
#    móvil mov-002, 2026-07-29): 3ª instancia de la familia 2026-06-21/2026-07-25 — el fix de
#    aria-expanded/menu-open/floating-btn-hide se aplicó al markup (691 páginas) y a
#    main.min.js, pero estas páginas de blog NO cargan main.min.js: llevan su propia copia
#    IIFE inline (3 variantes de nombres de variable vistas: mobileMenuBtn/navMenu en var o
#    const, y la forma minificada b/m) que solo hace .classList.toggle('active'), sin togglear
#    aria-expanded ni body.menu-open (así el fondo sigue scrolleando y los botones flotantes
#    no se ocultan). Envuelve la llamada exacta en una IIFE que replica lo que main.js ya hace,
#    funcionando para las 3 variantes porque captura el NOMBRE REAL de la variable en vez de
#    asumirlo fijo. NO añade main.min.js (duplicaría listeners, regla 2026-06-27). ──
_MENU_VAR = re.compile(r"(\w+)\s*=\s*document\.(?:getElementById\(['\"]nav-menu['\"]\)|querySelector\(['\"]\.nav-menu['\"]\))")
_BTN_VAR = re.compile(r"(\w+)\s*=\s*document\.(?:getElementById\(['\"]mobile-menu-btn['\"]\)|querySelector\(['\"]\.mobile-menu-btn['\"]\))")

def _det_blog_menu_aria(h):
    mm, mb = _MENU_VAR.search(h), _BTN_VAR.search(h)
    if not (mm and mb):
        return False
    menu = mm.group(1)
    if ("%s.classList.toggle('active')" % menu) not in h:
        return False
    return "setAttribute('aria-expanded'" not in h

def _fix_blog_menu_aria(h):
    mm, mb = _MENU_VAR.search(h), _BTN_VAR.search(h)
    if not (mm and mb):
        return h, 0
    menu, btn = mm.group(1), mb.group(1)
    n = 0
    toggle_old = "%s.classList.toggle('active')" % menu
    if toggle_old in h:
        toggle_new = ("(function(){var o=%s.classList.toggle('active');"
                      "document.body.classList.toggle('menu-open',o);"
                      "%s.setAttribute('aria-expanded',o?'true':'false');return o;})()") % (menu, btn)
        h = h.replace(toggle_old, toggle_new, 1)
        n += 1
    remove_old = "%s.classList.remove('active')" % menu
    cnt = h.count(remove_old)
    if cnt:
        remove_new = ("(function(){%s.classList.remove('active');"
                       "document.body.classList.remove('menu-open');"
                       "%s.setAttribute('aria-expanded','false');})()") % (menu, btn)
        h = h.replace(remove_old, remove_new)
        n += cnt
    return h, n


# ── botones flotantes tapan la tabla de precios en móvil (revisor-móvil mov-001, 2026-07-29):
#    el fix de REGLAS.md 2026-07-08 (`padding-right:76px`) NO funciona porque en un contenedor
#    con overflow-x:auto el recorte ocurre en el borde de PADDING, no en el de contenido — la
#    tabla se sigue pintando debajo de los botones. `margin-right` sí reduce el ancho real del
#    contenedor y saca la tabla de la zona de los flotantes. ──
_TABLE_WRAPPER_PADDING = re.compile(r'@media\(max-width:768px\)\{\.table-wrapper\{padding-right:76px\}\}')

def _det_table_wrapper_margin(h):
    return bool(_TABLE_WRAPPER_PADDING.search(h))

def _fix_table_wrapper_margin(h):
    return _TABLE_WRAPPER_PADDING.subn(
        '@media(max-width:768px){.table-wrapper{margin-right:76px;padding-right:0}}', h)


# ── acordeones FAQ <details><summary> sin tap-target de 44px en móvil (revisor-móvil
#    mov-002/bk-9dc9f9ac, 2026-07-23/2026-08-05): el <details> inline-styled (background/padding/
#    border-radius/box-shadow/border-left, IDÉNTICO a la regla base de la clase CSS .faq-item ya
#    servida en las 3 hojas) no lleva class="faq-item", así que pierde la regla MÓVIL específica
#    `.faq-item summary{padding:1rem 1.25rem;min-height:48px;display:flex;align-items:center}`
#    (dentro de @media(max-width:768px)) y el <summary> queda en ~28.5px de alto. Añadir la clase
#    no cambia nada en escritorio (el inline ya gana sobre la regla base de .faq-item por
#    especificidad/orden) y arregla el tap-target en móvil sin tocar CSS. ──
_FAQ_DETAILS_NOCLASS = re.compile(
    r'<details style="background:#fff;padding:1\.5rem;margin-bottom:1rem;border-radius:12px;'
    r'box-shadow:0 2px 8px rgba\(0,0,0,0\.1\);border-left:4px solid var\(--brand\)">'
)

def _det_faq_item_details(h):
    return bool(_FAQ_DETAILS_NOCLASS.search(h))

def _fix_faq_item_details(h):
    return _FAQ_DETAILS_NOCLASS.subn(
        '<details class="faq-item" style="background:#fff;padding:1.5rem;margin-bottom:1rem;'
        'border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,0.1);border-left:4px solid var(--brand)">',
        h)


# ── breadcrumb visible faltante en las 642 páginas de colonia (bk-c8e7857e/bk-11769dce): cada
#    colonia YA declara el BreadcrumbList en JSON-LD (schema.org) pero no tiene ningún <a>
#    visible al hub de colonias — con 'noindex, follow' el enlace SÍ transmite rastreo, así
#    que perderlo es enlazado interno desperdiciado. Extrae Inicio/Colonias/<Nombre> del propio
#    JSON-LD de la página (soporta las 3 variantes vistas: @graph, array plano y
#    pretty-printed/indentado) e inserta la barra visible en la unión exacta
#    '</nav>\n<header class="hero">' (idéntica en 642/642) + su CSS, copiado tal cual del
#    bloque "Breadcrumb Styles" de servicios/emergencia-24-7/index.html (líneas 121-166), al
#    <style> crítico inline + reduce el padding-top del .hero (100px→40px: la barra ya separa
#    del nav fijo). Scope IMPLÍCITO vía contenido: solo dispara si el propio BreadcrumbList
#    tiene position 2 name="Colonias" justo antes de position 3 — el hub
#    (servicios/electricista-colonias-culiacan/index.html) tiene position 2 name="Servicios",
#    así que nunca matchea (no hace falta mirar la ruta). Sin itemprop/itemscope: el JSON-LD ya
#    declara el BreadcrumbList, no se duplica structured data. ──
_COLONIA_BC_NAME3 = re.compile(
    r'\{\s*"@type":\s*"ListItem",\s*"position":\s*2,\s*"name":\s*"Colonias"[^}]*\}\s*,\s*'
    r'\{\s*"@type":\s*"ListItem",\s*"position":\s*3,\s*"name":\s*"((?:[^"\\]|\\.)*)"'
)
_COLONIA_BC_JUNCTION = '</nav>\n<header class="hero">'
_COLONIA_HERO_PADDING_OLD = ('.hero{min-height:80vh;position:relative;overflow:hidden;display:flex;'
                             'align-items:center;justify-content:center;text-align:center;'
                             'padding:100px 16px 60px}')
_COLONIA_HERO_PADDING_NEW = ('.hero{min-height:80vh;position:relative;overflow:hidden;display:flex;'
                             'align-items:center;justify-content:center;text-align:center;'
                             'padding:40px 16px 60px}')
# CSS copiado tal cual (minificado) de servicios/emergencia-24-7/index.html líneas 121-166.
_COLONIA_BC_CSS = (
    '.breadcrumb-wrapper{background:#f8fafc;border-bottom:1px solid #e2e8f0;padding:0.75rem 0;'
    'margin-top:80px;position:relative;z-index:10}'
    '.breadcrumb{display:flex;flex-wrap:wrap;align-items:center;gap:0.5rem;list-style:none;'
    'font-size:0.875rem;line-height:1.4;color:#64748b}'
    '.breadcrumb li{display:flex;align-items:center;gap:0.35rem}'
    '.breadcrumb-link{color:#C2410C;text-decoration:none;transition:color 0.2s;'
    'display:inline-flex;align-items:center;min-height:44px}'
    '.breadcrumb-link:hover{color:#ea580c;text-decoration:underline}'
    '.breadcrumb-separator{color:#cbd5e0;user-select:none}'
    '.breadcrumb-current{color:#475569;font-weight:500}'
)

def _colonia_html_escape(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def _det_colonia_breadcrumb_visible(h):
    if 'class="breadcrumb"' in h:
        return False
    if _COLONIA_BC_JUNCTION not in h or "</style>" not in h:
        return False
    return bool(_COLONIA_BC_NAME3.search(h))

def _fix_colonia_breadcrumb_visible(h):
    if 'class="breadcrumb"' in h:
        return h, 0
    m = _COLONIA_BC_NAME3.search(h)
    if not m or _COLONIA_BC_JUNCTION not in h or "</style>" not in h:
        return h, 0
    nombre = _colonia_html_escape(m.group(1))
    bloque = (
        '<div class="breadcrumb-wrapper"><div class="container"><nav aria-label="Breadcrumb">'
        '<ol class="breadcrumb"><li><a href="/" class="breadcrumb-link">Inicio</a>'
        '<span class="breadcrumb-separator" aria-hidden="true">&#x203A;</span></li>'
        '<li><a href="/servicios/electricista-colonias-culiacan/" class="breadcrumb-link">Colonias</a>'
        '<span class="breadcrumb-separator" aria-hidden="true">&#x203A;</span></li>'
        '<li><span class="breadcrumb-current" aria-current="page">%s</span></li></ol></nav></div></div>'
    ) % nombre
    h2 = h.replace(_COLONIA_BC_JUNCTION, "</nav>\n" + bloque + '<header class="hero">', 1)
    if h2 == h:
        return h, 0
    h3, _ = re.subn(re.escape(_COLONIA_HERO_PADDING_OLD), _COLONIA_HERO_PADDING_NEW, h2, count=1)
    h4 = h3.replace("</style>", _COLONIA_BC_CSS + "</style>", 1)
    return h4, 1


# ── enlace interno a /servicios/emergencia-24-7/ faltante en 30/32 páginas de servicio
#    (bk-b08aec58): esa página tiene la mayor intención comercial del sitio pero solo 2 de
#    32 páginas de servicio la enlazan desde su propio bloque "Servicios de Electricista en
#    Culiacán" (<section id="servicios"><div class="grid">…tarjetas…</div></section>).
#    Añade UNA tarjeta más al final del grid, clonando EXACTAMENTE la estructura de las
#    vecinas (a.card.card--img > div.service-card > figure.media-box > picture >
#    source+img > h3 > p > ul.service-list > span.service-cta), con copy propio de
#    emergencia ("30-60 min" permitido aquí por ser el contexto real de emergencia, ya usado
#    en la tarjeta vecina "Emergencias Eléctricas"). Sin precios. Scope implícito por
#    contenido: solo dispara si la página tiene la sección id="servicios" con su grid de
#    tarjetas y NO contiene ya "emergencia-24-7" (así servicios/index.html sin esa sección,
#    servicios/emergencia-24-7/ y servicios/electricista-colonias-culiacan/** —que no usan
#    este bloque— nunca matchean). El prefijo relativo (../../) se detecta del propio bloque
#    en vez de asumirlo, por si alguna página vecina usara otro. ──
_SERVICIOS_SECTION_RE = re.compile(r'<section class="section" id="servicios">.*?</section>', re.S)
_GRID_TAIL_RE = re.compile(r'</a>(\s*</div>\s*</div>\s*)</section>\Z', re.S)
_REL_PREFIX_RE = re.compile(r'(\.\./\.\./|\./|/)(?=assets/images/optimizadas/)')

_EMERGENCIA_CARD_TPL = (
    '                <a href="/servicios/emergencia-24-7/" class="card card--img">\n'
    '                    <div class="service-card">\n'
    '                        <figure class="media-box">\n'
    '                            <picture>\n'
    '                                <source type="image/webp" srcset="%(p)sassets/images/optimizadas/emergencia-electrica-culiacan-420w.webp 420w, %(p)sassets/images/optimizadas/emergencia-electrica-culiacan-800w.webp 800w" sizes="(max-width:768px) 100vw, 420px">\n'
    '                                <img src="%(p)sassets/images/optimizadas/emergencia-electrica-culiacan-420w.webp"\n'
    '                                     srcset="%(p)sassets/images/optimizadas/emergencia-electrica-culiacan-420w.webp 420w, %(p)sassets/images/optimizadas/emergencia-electrica-culiacan-800w.webp 800w"\n'
    '                                     sizes="(max-width:768px) 100vw, 420px"\n'
    '                                     alt="Electricista de emergencia 24 horas en Culiacán"\n'
    '                                     width="420" height="235"\n'
    '                                     loading="lazy" decoding="async">\n'
    '                            </picture>\n'
    '                        </figure>\n'
    '                    </div>\n'
    '                    <h3>Electricista 24 Horas</h3>\n'
    '                    <p>Apagón repentino, corto circuito u olor a quemado. Atendemos emergencias eléctricas las 24 horas, con llegada en 30-60 minutos a tu domicilio en Culiacán.</p>\n'
    '                    <ul class="service-list">\n'
    '                        <li>Apagones y cortos circuitos</li>\n'
    '                        <li>Atención inmediata las 24 horas</li>\n'
    '                    </ul>\n'
    '                    <span class="service-cta">Más Información →</span>\n'
    '                </a>'
)

def _det_enlace_emergencia_servicios(h):
    if 'emergencia-24-7' in h:
        return False
    m = _SERVICIOS_SECTION_RE.search(h)
    if not m:
        return False
    return bool(_GRID_TAIL_RE.search(m.group(0)))

def _fix_enlace_emergencia_servicios(h):
    if 'emergencia-24-7' in h:
        return h, 0
    m = _SERVICIOS_SECTION_RE.search(h)
    if not m:
        return h, 0
    section = m.group(0)
    tail = _GRID_TAIL_RE.search(section)
    if not tail:
        return h, 0
    pref_m = _REL_PREFIX_RE.search(section)
    prefix = pref_m.group(1) if pref_m else '../../'
    card = _EMERGENCIA_CARD_TPL % {'p': prefix}
    cut = tail.start(0) + len('</a>')
    new_section = section[:cut] + '\n' + card + section[cut:]
    h2 = h[:m.start()] + new_section + h[m.end():]
    return h2, 1


# ── <picture class="hero-background"> de las 642 páginas de colonia (bk-360e9303): el
#    <link rel="preload"> del hero declara imagesizes="(max-width:480px) 360px,
#    (max-width:768px) 480px, 1200px" (los breakpoints reales del hero) pero los 2
#    <source> del <picture> siguen con sizes="100vw" heredado de una plantilla vieja →
#    el navegador cree que la imagen ocupa el 100% del viewport y descarga una variante
#    más grande de la que realmente pinta, además de no coincidir con lo que el preload
#    ya adelantó (doble descarga en viewports comunes). index.html y servicios/*
#    (no-colonia) ya usan el mismo valor en preload y <picture>. Fix: copia el valor de
#    imagesizes de la propia página (no hardcodeado) a TODOS los sizes= dentro del
#    <picture class="hero-background">, incluido el <img> si trajera uno. Scope
#    implícito por contenido: el hub (.../electricista-colonias-culiacan/index.html) ya
#    tiene sizes==imagesizes, así que nunca dispara. ──
_COLONIA_HERO_PICTURE_RE = re.compile(r'(<picture class="hero-background">)(.*?)(</picture>)', re.S)
_COLONIA_HERO_IMAGESIZES_RE = re.compile(r'imagesizes="([^"]*)"')
_COLONIA_HERO_SIZES_ATTR_RE = re.compile(r'sizes="([^"]*)"')

def _det_colonia_hero_sizes(h):
    m_img = _COLONIA_HERO_IMAGESIZES_RE.search(h)
    if not m_img:
        return False
    m_pic = _COLONIA_HERO_PICTURE_RE.search(h)
    if not m_pic:
        return False
    sizes_vals = _COLONIA_HERO_SIZES_ATTR_RE.findall(m_pic.group(2))
    if not sizes_vals:
        return False
    return any(v != m_img.group(1) for v in sizes_vals)

def _fix_colonia_hero_sizes(h):
    m_img = _COLONIA_HERO_IMAGESIZES_RE.search(h)
    if not m_img:
        return h, 0
    m_pic = _COLONIA_HERO_PICTURE_RE.search(h)
    if not m_pic:
        return h, 0
    imagesizes = m_img.group(1)
    inner = m_pic.group(2)
    new_inner, n = _COLONIA_HERO_SIZES_ATTR_RE.subn(lambda m: 'sizes="%s"' % imagesizes, inner)
    if n == 0 or new_inner == inner:
        return h, 0
    new_pic = m_pic.group(1) + new_inner + m_pic.group(3)
    h2 = h[:m_pic.start()] + new_pic + h[m_pic.end():]
    return h2, 1


# ── franja vacía entre el nav fijo y el breadcrumb (674 páginas: 32 servicios + 642
#    colonias) — el bloque .breadcrumb-wrapper del <style> crítico inline trae
#    margin-top:80px heredado de la plantilla hermana (compensaba un nav más alto que el
#    de este sitio); medido: nav bottom real 78-94px (<1024) / 118px (>=1024), body
#    padding-top 80px. 80px deja un hueco de 42-82px bajo el nav. Se baja a 16px (móvil)
#    + un @media(min-width:1024px) a 40px (escritorio), dejando el breadcrumb pegado al
#    nav (0-20px de hueco) sin solaparlo. Expandido en servicios, minificado en colonias;
#    el regex captura ambas variantes (bloque sin llaves anidadas).
_BREADCRUMB_GAP_RE = re.compile(r'\.breadcrumb-wrapper\s*\{[^}]*\}')
_BREADCRUMB_GAP_MARKER = '.breadcrumb-wrapper{margin-top:40px}'

def _det_breadcrumb_gap(h):
    if _BREADCRUMB_GAP_MARKER in h:
        return False
    m = _BREADCRUMB_GAP_RE.search(h)
    if not m:
        return False
    return bool(re.search(r'margin-top:\s*80px', m.group(0)))

def _fix_breadcrumb_gap(h):
    def repl(m):
        block = m.group(0)
        new_block = re.sub(r'margin-top:\s*80px', lambda mm: mm.group(0).replace('80px', '16px'), block, count=1)
        return new_block + '@media(min-width:1024px){.breadcrumb-wrapper{margin-top:40px}}'
    return _BREADCRUMB_GAP_RE.subn(repl, h, count=1)


# ── aggregateRating self-serving en el JSON-LD de las 32 páginas de servicios/<slug>/
#    (SEO/SCHEMA, REGLAS.md: "NO aggregateRating/Review self-serving"; política ya aplicada
#    a blog 0/11 y colonias 0/642). Las 32 declaran ratingValue "4.8"/reviewCount "150" sin
#    ningún nodo "@type":"Review" en la página. index.html SÍ lo conserva (6 Review reales),
#    así que el detector exige ausencia TOTAL de Review en la página entera para no tocarla
#    JAMÁS — eso también excluye de forma natural (sin mirar la ruta) a servicios/index.html
#    y servicios/electricista-colonias-culiacan/index.html, que no declaran aggregateRating.
#    Cirugía de texto sobre el propio objeto "aggregateRating": {...} (nunca tiene llaves
#    anidadas: solo @type/ratingValue/reviewCount) en vez de reserializar el JSON-LD completo,
#    para no arrastrar diffs de formato en el resto de campos (priceRange/telephone/areaServed/
#    geo intactos). No depende de si el bloque es @graph o array plano: el patrón solo mira el
#    nodo, no el wrapper, así que maneja ambas formas del sitio por igual. Quita la coma que
#    antecede al campo (caso real, 32/32: siempre precedido por "priceRange"/"openingHours");
#    si algún día fuera el PRIMER campo del nodo (sin coma antes), el patrón de reserva quita
#    la coma que lo SIGUE en su lugar, para nunca dejar una coma colgante. ──
_AGGRATING_REVIEW_RE = re.compile(r'"@type"\s*:\s*"Review"')
_AGGRATING_LEAD_RE = re.compile(r',\s*"aggregateRating"\s*:\s*\{[^{}]*\}')
_AGGRATING_FIRST_RE = re.compile(r'"aggregateRating"\s*:\s*\{[^{}]*\}\s*,\s*')

def _det_jsonld_aggregaterating_servicios(h):
    return ('aggregateRating' in h) and not _AGGRATING_REVIEW_RE.search(h)

def _fix_jsonld_aggregaterating_servicios(h):
    h2, n = _AGGRATING_LEAD_RE.subn('', h, count=1)
    if not n:
        h2, n = _AGGRATING_FIRST_RE.subn('', h, count=1)
    return h2, n


# ── JSON-LD Electrician.name con sufijo " - <Colonia>" en las 642 páginas de colonia
#    (servicios/electricista-colonias-culiacan/*/index.html, NUNCA el hub) → "Electricista
#    Culiacán Pro" a secas: un mismo negocio/teléfono presentado con 642 nombres distintos
#    diluye la entidad; la zona ya vive en areaServed.name (p.ej. "Tres Ríos, Culiacán").
#    Cirugía de texto SOLO dentro de <script type="application/ld+json">...</script> (nunca
#    toca copy visible fuera del script); maneja @graph (639) y array plano (3) por igual
#    porque el patrón mira el propio campo "name", no el wrapper. La home y los 32 servicios
#    ya declaran "Electricista Culiacán Pro" sin sufijo (33/33) y no calzan el patrón. ──
_JSONLD_SCRIPT_RE = re.compile(r'(<script[^>]+application/ld\+json[^>]*>)(.*?)(</script>)', re.S)
_COLONIA_NAME_SUFFIX_RE = re.compile(r'("name"\s*:\s*")Electricista Culiacán Pro - [^"]+(")')

def _det_jsonld_name_colonia(h):
    for m in _JSONLD_SCRIPT_RE.finditer(h):
        if _COLONIA_NAME_SUFFIX_RE.search(m.group(2)):
            return True
    return False

def _fix_jsonld_name_colonia(h):
    total = [0]
    def repl_script(m):
        body, n = _COLONIA_NAME_SUFFIX_RE.subn(r'\1Electricista Culiacán Pro\2', m.group(2))
        total[0] += n
        return m.group(1) + body + m.group(3)
    h2 = _JSONLD_SCRIPT_RE.sub(repl_script, h)
    return h2, total[0]


# ── logo-alt-acento (bk-015c4cc4): alt del logo del header sin tilde ("Culiacan") en 32
#    páginas de servicio → "Culiacán" (consistencia NAP con index.html). Literal exacto para
#    no tocar "Culiacan" en URLs/href/title/otros atributos. ──
def _det_logo_alt_acento(h):
    return 'alt="Electricista Culiacan Pro - Logo"' in h

def _fix_logo_alt_acento(h):
    return h.replace('alt="Electricista Culiacan Pro - Logo"', 'alt="Electricista Culiacán Pro - Logo"'), \
        h.count('alt="Electricista Culiacan Pro - Logo"')


# ── colonia-jsonld-business-id (2026-09-25): las 29 colonias INDEXABLES declaran el nodo
#    Electrician con name+url propios de la colonia en vez de unirse a la entidad única del
#    sitio (home + 32 servicios + 11 blogs + resto: "@id":"https://electricistaculiacanpro.mx/#business",
#    "url":"https://electricistaculiacanpro.mx/") → mismo @id/url que el resto de indexables;
#    areaServed/telephone/address/openingHoursSpecification y el BreadcrumbList quedan
#    intactos (la URL propia de la colonia ya vive en el BreadcrumbList). El regex exige el
#    segmento electricista-colonias-culiacan/<slug>/ en la url, así que NUNCA calza el hub
#    (su propia url no tiene slug tras ese directorio) ni las páginas de servicio (otra
#    ruta); es_noindex(h) excluye las 612 colonias NOINDEX que comparten el mismo literal.
#    Maneja @graph y array plano por igual (el patrón mira el nodo, no el wrapper).
#    Idempotente: tras el fix la url deja de tener el segmento de colonia → el detector da 0. ──
_COLONIA_BIZ_ID_RE = re.compile(
    r'"@type":\s*"Electrician",\s*"name":\s*"Electricista Culiacán Pro",\s*'
    r'"url":\s*"https://electricistaculiacanpro\.mx/servicios/electricista-colonias-culiacan/[a-z0-9-]+/"'
)
_COLONIA_BIZ_ID_REPL = ('"@type": "Electrician", "@id": "https://electricistaculiacanpro.mx/#business", '
                         '"name": "Electricista Culiacán Pro", "url": "https://electricistaculiacanpro.mx/"')

def _det_colonia_jsonld_business_id(h):
    return (not es_noindex(h)) and bool(_COLONIA_BIZ_ID_RE.search(h))

def _fix_colonia_jsonld_business_id(h):
    return _COLONIA_BIZ_ID_RE.subn(_COLONIA_BIZ_ID_REPL, h)


# ── colonia-hero-cta-directo (2026-09-28): las 29 colonias INDEXABLES tienen en el hero un
#    único botón "Solicitar Atención Inmediata" que solo ancla a #contacto (el primer botón real
#    de WhatsApp queda a ~6200px en móvil). Se reemplaza por el par de botones directos del hero
#    de la home (WhatsApp btn-primary + Llamar btn-secondary, bloque copiado byte a byte de
#    index.html). ÚNICA diferencia con la home: el href de WhatsApp es el del botón wa.me de la
#    sección #contacto de ESA página (su ?text= nombra la colonia). Scope: indexables (las 613
#    noindex quedan intactas). Idempotente: tras el fix el literal desaparece → det False. ──
_HERO_CTA_LITERAL = '<a href="#contacto" class="btn-primary">Solicitar Atención Inmediata</a>'
_HERO_CTA_BLOCK = '''<div style="display: flex; gap: 1rem; flex-wrap: wrap; justify-content: center; margin-top: 2rem;">
                    <a href="@@WA@@"
                       class="btn-primary hover-lift"
                       target="_blank" rel="noopener noreferrer"
                       style="display: inline-flex; align-items: center; gap: 0.5rem;">
                        <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor" width="20" height="20">
                            <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z"/>
                        </svg>
                        <span><strong>WhatsApp:</strong> 667 478 7021</span>
                    </a>
                    <a href="tel:+526674787021"
                       class="btn-secondary hover-lift"
                       style="display: inline-flex; align-items: center; gap: 0.5rem; background: #fff; color: #C2410C; border: 2px solid #C2410C; padding: 15px 32px; border-radius: 14px; text-decoration: none; font-weight: 700; min-height: 48px;">
                        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="20" height="20">
                            <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/>
                        </svg>
                        <span><strong>Llamar:</strong> 667 478 7021</span>
                    </a>
                </div>'''
_HERO_CTA_SECTION_RE = re.compile(r'id="contacto".*?</section>', re.S)
_HERO_CTA_WA_RE = re.compile(r'href="(https://wa\.me/526674787021\?text=[^"]*)"')

def _hero_cta_wa(h):
    m = _HERO_CTA_SECTION_RE.search(h)
    if not m:
        return None
    hrefs = _HERO_CTA_WA_RE.findall(m.group(0))
    return hrefs[0] if len(hrefs) == 1 else None

def _det_colonia_hero_cta_directo(h):
    return ((not es_noindex(h)) and h.count(_HERO_CTA_LITERAL) == 1
            and _hero_cta_wa(h) is not None)

def _fix_colonia_hero_cta_directo(h):
    if not _det_colonia_hero_cta_directo(h):
        return h, 0
    block = _HERO_CTA_BLOCK.replace('@@WA@@', _hero_cta_wa(h))
    return h.replace(_HERO_CTA_LITERAL, block, 1), 1


# ── enlaces tel:/wa.me/mailto: del bloque "Información de Contacto" de servicios/blogs:
#    inline sin min-height → 20 px de alto en móvil (tap-target < 44px, bk-103ef582).
#    SCOPE ESTRECHO: solo el segmento entre `<!-- Información de Contacto -->` y el siguiente
#    `<!-- Formulario de Contacto -->`; si falta alguno de los dos, no se toca nada. ──
_CW_START = "<!-- Información de Contacto -->"
_CW_END = "<!-- Formulario de Contacto -->"
_CW_ANCHOR = re.compile(r'(<a\s+href="(?:tel:|https://wa\.me/|mailto:)[^"]*"[^>]*?\sstyle=")([^"]*)(")')
_CW_ADD = ";display:inline-flex;align-items:center;min-height:44px"

def _cw_segment(h):
    i = h.find(_CW_START)
    if i < 0:
        return None
    j = h.find(_CW_END, i + len(_CW_START))
    if j < 0:
        return None
    return i, j

def _det_contacto_widget_tap44(h):
    seg = _cw_segment(h)
    if not seg:
        return False
    return any("min-height" not in m.group(2) for m in _CW_ANCHOR.finditer(h[seg[0]:seg[1]]))

def _fix_contacto_widget_tap44(h):
    seg = _cw_segment(h)
    if not seg:
        return h, 0
    cnt = [0]
    def rep(m):
        if "min-height" in m.group(2):
            return m.group(0)
        cnt[0] += 1
        return m.group(1) + m.group(2).rstrip().rstrip(";") + _CW_ADD + m.group(3)
    new = _CW_ANCHOR.sub(rep, h[seg[0]:seg[1]])
    if not cnt[0]:
        return h, 0
    return h[:seg[0]] + new + h[seg[1]:], cnt[0]


# ── mininav-pie-tap44: los 6 enlaces del mini-nav del pie (`<!-- Mini Nav -->` hasta el primer
#    `</nav>`) miden 19 px de alto → inline-flex centrado, min 44x44 (bk-3c351732).
#    SCOPE ESTRECHO: solo ese segmento; si falta el comentario o el `</nav>`, no se toca nada. ──
_MN_START = "<!-- Mini Nav -->"
_MN_END = "</nav>"
_MN_ANCHOR = re.compile(r'(<a\s+href="[^"]*"\s+style=")([^"]*)(")')
_MN_ADD = ";display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px"

def _mn_segment(h):
    i = h.find(_MN_START)
    if i < 0:
        return None
    j = h.find(_MN_END, i + len(_MN_START))
    if j < 0:
        return None
    return i, j

def _det_mininav_pie_tap44(h):
    seg = _mn_segment(h)
    if not seg:
        return False
    return any("min-height" not in m.group(2) for m in _MN_ANCHOR.finditer(h[seg[0]:seg[1]]))

def _fix_mininav_pie_tap44(h):
    seg = _mn_segment(h)
    if not seg:
        return h, 0
    cnt = [0]
    def rep(m):
        if "min-height" in m.group(2):
            return m.group(0)
        cnt[0] += 1
        return m.group(1) + m.group(2).rstrip().rstrip(";") + _MN_ADD + m.group(3)
    new = _MN_ANCHOR.sub(rep, h[seg[0]:seg[1]])
    if not cnt[0]:
        return h, 0
    return h[:seg[0]] + new + h[seg[1]:], cnt[0]


# ── certificacion-propia-a-norma (ronda 16-dic, OVERCLAIM-CFE / OVERCLAIM-NOM-TITLE): el
#    negocio afirmaba certificación propia → «a norma NOM-001-SEDE». 13 servicios (frase del
#    beneficio de garantía) + benefit «Certificados/Profesionales» de las colonias INDEXABLES;
#    las colonias noindex no se tocan. ──
LIT_SERV = 'Todos nuestros electricistas cuentan con certificación profesional y conocimiento de normas CFE vigentes.'
NEW_SERV = 'Nuestros electricistas trabajan a norma NOM-001-SEDE y conocen los requisitos vigentes de CFE.'
LIT_COL = '<div class="benefit-icon">✅</div><h3>Certificados</h3><p>Profesionales</p>'
NEW_COL = '<div class="benefit-icon">✅</div><h3>A norma</h3><p>NOM-001-SEDE</p>'

def _det_certificacion_propia(h):
    return (LIT_SERV in h) or (LIT_COL in h and not es_noindex(h))

def _fix_certificacion_propia(h):
    n = h.count(LIT_SERV)
    h = h.replace(LIT_SERV, NEW_SERV)
    if not es_noindex(h):
        n += h.count(LIT_COL)
        h = h.replace(LIT_COL, NEW_COL)
    return h, n


FIXERS = [
    ("faq-item-details-class", "<details> de FAQ con el mismo estilo inline que .faq-item pero sin la clase → pierde el tap-target móvil de 48px del <summary> (revisor-móvil mov-002/bk-9dc9f9ac)",
     "mecanico", _det_faq_item_details, _fix_faq_item_details),
    ("gradient-brand-inline", "--gradient-brand duplicado en el <style> crítico inline (44 páginas) con el mismo contraste insuficiente que el asset fixer gradient-brand-contrast → mismos tonos #C2410C→#7C2D12",
     "mecanico", _det_gradient_brand_inline, _fix_gradient_brand_inline),
    ("gradient-btn-primary-inline", ".btn-primary con el gradiente naranja viejo hardcodeado DIRECTO (sin variable --gradient-brand) en el <style> crítico inline, 2-stop o 3-stop (695 páginas) → mismos tonos aprobados #C2410C→#7C2D12",
     "mecanico", _det_gradient_btn_inline, _fix_gradient_btn_inline),
    ("hero-preload-avif", "preload del hero en WebP sin type= mientras el <picture> pinta AVIF primero (doble descarga en el LCP, 32-34 páginas de servicio) → preload a los .avif ya existentes + type=\"image/avif\"",
     "mecanico", _det_hero_preload_avif, _fix_hero_preload_avif),
    ("meta-keywords-remove", "<meta name=keywords> en páginas indexables (peso muerto, Google lo ignora desde 2009, expone keywords a competidores) → se elimina (scope: solo indexables)",
     "mecanico", _det_meta_keywords, _fix_meta_keywords),
    ("llamar-btn-contrast", "botón secundario \"Llamar\" del hero con style inline #E36414 (3.44:1, falla WCAG AA) → #C2410C (5.18:1), 33 páginas",
     "mecanico", _det_llamar_btn_contrast, _fix_llamar_btn_contrast),
    ("colonias-cercanas-noindex", "bloque \"Colonias Cercanas\" de las 642 páginas de colonia enlaza a 2 destinos NOINDEX (chapultepec, lomas-del-boulevard, 644/638 enlaces entrantes desperdiciados) → 2 colonias indexables reales, con auto-exclusión si la propia página es el destino",
     "mecanico", _det_colonias_cercanas_noindex, _fix_colonias_cercanas_noindex),
    ("navlink-ancla-servicios-contacto", "nav-link con href=\"/#servicios\"/\"/#contacto\" (ancla de scroll a la home, no cuenta como enlace interno para Google) → URL real \"/servicios/\"/\"/contacto/\", replicando el fix ya aplicado en index.html",
     "mecanico", _det_navlink_ancla, _fix_navlink_ancla),
    ("cta-emergencia-p-color", "<p> del bloque 'CTA de Emergencias' sin color explícito → hereda gris de baja legibilidad (2.42:1) en vez del blanco que el diseño pretendía → color:#fff explícito",
     "mecanico", _det_cta_emergencia_p_color, _fix_cta_emergencia_p_color),
    ("cta-emergencia-btn-teal", "botón <a class=btn-primary> del bloque 'CTA de Emergencias' con background:#22c55e (reservado para el flotante de WhatsApp, 2.28:1) → #075E54 teal de marca (7.67:1)",
     "mecanico", _det_cta_emergencia_btn, _fix_cta_emergencia_btn),
    ("brand-light-text-contrast", "var(--brand-light) #F97316 usado como color de texto en spans 'Ver más →' (2.66-2.80:1, nunca alcanza 4.5:1) → #C2410C literal (5.0-5.2:1); estas páginas no declaran --brand-dark en su :root",
     "mecanico", _det_brand_light_text, _fix_brand_light_text),
    ("brand-text-contrast-inline", "var(--brand)/#E36414 como color de TEXTO en atributos style= (3.27-3.44:1 sobre fondo claro, falla AA) → #C2410C literal (≥4.9:1); solo la propiedad color, nunca background/border",
     "mecanico", _det_brand_text_inline, _fix_brand_text_inline),
    ("blog-menu-aria-expanded", "IIFE inline del menú móvil de blogs solo hace classList.toggle('active') sin aria-expanded/body.menu-open (lector de pantalla siempre anuncia 'contraído', fondo sigue scrolleando) → envuelve la llamada replicando main.js, detectando el nombre real de la variable",
     "mecanico", _det_blog_menu_aria, _fix_blog_menu_aria),
    ("table-wrapper-floating-btn-margin", ".table-wrapper{padding-right:76px} no saca la tabla de precios de debajo de los botones flotantes en móvil (el recorte de overflow-x:auto ocurre en el borde de padding) → margin-right:76px;padding-right:0",
     "mecanico", _det_table_wrapper_margin, _fix_table_wrapper_margin),
    ("og-url", "og:url faltante en página indexable → copia el canonical (scope: solo indexables)",
     "mecanico", _det_ogurl, _fix_ogurl),
    ("twitter-url", "twitter:url faltante en página indexable → copia el canonical, insertado tras la última etiqueta twitter:* (o og:url, o antes del canonical) (scope: solo indexables)",
     "mecanico", _det_twitterurl, _fix_twitterurl),
    ("breadcrumb-taptarget-contrast", "'.breadcrumb-link' inline sin min-height:44px y/o color #E36414 de bajo contraste → +tap-target 44px + color #C2410C (paridad con el patrón ya aplicado 2026-07-06)",
     "mecanico", _det_breadcrumb_taptarget, _fix_breadcrumb_taptarget),
    ("theme-color", "theme-color placeholder #0066cc → color de marca " + BRAND_THEME,
     "mecanico", _det_theme, _fix_theme),
    ("email", "email contaminado con 'plomero' → " + CORRECT_EMAIL,
     "mecanico", _det_email, _fix_email),
    ("meta-robots", "página indexable sin <meta name=robots> → añade el estándar index,follow (scope: indexables)",
     "mecanico", _det_robots, _fix_robots),
    ("color-off-brand", "color off-brand (azul-no-marca/morado/rojo/verde decorativo) → paleta de marca; azul→#1e40af, rojo→#C2410C, verde→#22c55e; conserva azul de marca/WhatsApp/Google",
     "mecanico", _det_color, _fix_color),
    ("star-color-inline", "tercer tono latente #FBBF24 de .rating-stars en el <style>/style inline → #B45309 (paridad con styles*.css, WCAG AA)",
     "mecanico", _det_star, _fix_star),
    ("svg-aria-float", "svg decorativo sin aria-hidden dentro de <a class=floating-btn aria-label=…> → aria-hidden=true (patrón de la home)",
     "mecanico", _det_svg_float, _fix_svg_float),
    ("skip-link", "página sin skip-link → réplica exacta del de la home tras <body> + regla :focus en el CSS crítico + ancla en el primer main/section tras el header",
     "mecanico", _det_skiplink, _fix_skiplink),
    ("service-cta-critical-css", ".whatsapp-cta-button/.service-cta usados en el markup pero sin su regla en el <style> crítico inline (33 páginas: index.html + 32 servicios) → apenda las reglas reales de styles.css (sin :hover) antes del </style>",
     "mecanico", _det_service_cta_critical, _fix_service_cta_critical),
    ("maps-iframe-title", "iframe de Google Maps sin title (nombre accesible) → title=\"Mapa de ubicación en Culiacán\"",
     "mecanico", _det_maps_iframe, _fix_maps_iframe),
    ("gtm-iframe-title", "iframe noscript de Google Tag Manager sin title (nombre accesible) → title=\"Google Tag Manager\"",
     "mecanico", _det_gtm_iframe, _fix_gtm_iframe),
    ("colonia-logo-optimizado", "header <img> de colonia con el logo sin optimizar (29KB) → variante optimizada logo-256w.webp (10.4KB), paridad con las demás colonias (scope: solo servicios/electricista-colonias-culiacan/*, path de 3 niveles)",
     "mecanico", _det_colonia_logo, _fix_colonia_logo),
    ("skiplink-focus-important", "'.skip-link:focus{top:0;...}' pierde ante el top:-40px inline del <a> (el control nunca entra al viewport) → top:0 !important",
     "mecanico", _det_skiplink_focus_important, _fix_skiplink_focus_important),
    ("hero-white-on-white", "<p style=\"color: #fff\">Atendemos AHORA...</p> invisible sobre .hero-content{background:#fff} en móvil → class=hero-atendemos-ahora + regla responsive en el CSS (oscuro solo bajo @media max-width:768px, blanco en escritorio)",
     "mecanico", _det_hero_white_text, _fix_hero_white_text),
    ("font-dedup", "@font-face inline apunta a inter-500/600.woff2 o montserrat-700.woff2 (copias byte-a-byte de inter-400/montserrat-800) → consolida la URL, evita descarga repetida",
     "mecanico", _det_font_dedup, _fix_font_dedup),
    ("footer-contacto-privacidad", "footer sin enlace a /contacto/ ni /privacidad/ (páginas huérfanas) → añade ambos junto a Términos, mismo estilo",
     "mecanico", _det_footer_contacto_privacidad, _fix_footer_contacto_privacidad),
    ("exit-popup-whatsapp-contrast", "botón <a id=exit-popup-whatsapp> del popup de salida con background:#22c55e inline (blanco sobre verde = 2.28:1, falla WCAG AA) → #075E54 teal de marca (7.67:1); NO toca el botón flotante de WhatsApp ni .eta-dot (su #22c55e es legítimo)",
     "mecanico", _det_exit_popup_wa_contrast, _fix_exit_popup_wa_contrast),
    ("svg-aria-hidden-cta", "svg decorativo sin aria-hidden dentro de <a>/<button> con nombre accesible de TEXTO visible (WhatsApp/Llamar del hero, exit-popup, whatsapp-cta-box) → aria-hidden=true; excluye floating-btn (ya cubierto por svg-aria-float) e iconos sin texto (necesitan aria-label, no se tocan)",
     "mecanico", _det_svg_cta, _fix_svg_cta),
    ("rating-divider-aria-hidden", "span.rating-divider ('·' del badge de reseñas, bajo contraste 1.33:1 pero decorativo) sin aria-hidden → aria-hidden=true",
     "mecanico", _det_rating_divider, _fix_rating_divider),
    ("colonia-breadcrumb-visible", "página de colonia (bk-c8e7857e/bk-11769dce) con BreadcrumbList en JSON-LD pero sin ningún <a> visible al hub (noindex,follow SÍ transmite rastreo) → barra visible Inicio›Colonias›<Nombre> extraída del propio JSON-LD (@graph/array plano/pretty-printed) + CSS de emergencia-24-7 + hero padding-top 100px→40px",
     "mecanico", _det_colonia_breadcrumb_visible, _fix_colonia_breadcrumb_visible),
    ("enlace-emergencia-servicios", "página de servicio (30/32, bk-b08aec58) cuyo bloque \"Servicios de Electricista en Culiacán\" (grid de tarjetas) no enlaza /servicios/emergencia-24-7/ (mayor intención comercial del sitio) → añade una tarjeta más al final del grid, clonando la estructura de las vecinas, con copy propio de emergencia",
     "mecanico", _det_enlace_emergencia_servicios, _fix_enlace_emergencia_servicios),
    ("colonia-hero-sizes", "página de colonia (642, bk-360e9303) con sizes=\"100vw\" en los <source> del <picture class=\"hero-background\"> mientras el <link rel=preload> del mismo hero ya declara imagesizes con los breakpoints reales → copia ese imagesizes (leído de la propia página) a los sizes del <picture>, evitando la doble descarga de variantes del hero",
     "mecanico", _det_colonia_hero_sizes, _fix_colonia_hero_sizes),
    ("breadcrumb-gap-nav", "franja vacía entre el nav fijo y el breadcrumb (674 páginas: 32 servicios + 642 colonias) por .breadcrumb-wrapper{margin-top:80px} heredado de la plantilla hermana → 16px + @media(min-width:1024px){margin-top:40px}, pegando el breadcrumb al nav sin solaparlo",
     "mecanico", _det_breadcrumb_gap, _fix_breadcrumb_gap),
    ("jsonld-aggregaterating-servicios", "aggregateRating self-serving (ratingValue 4.8/reviewCount 150) en el JSON-LD de servicios/<slug>/ sin ningún nodo Review en la página (32 páginas) → elimina el campo; conserva index.html (6 Review reales) e intacto priceRange/telephone/areaServed/geo; maneja @graph y array plano por igual",
     "mecanico", _det_jsonld_aggregaterating_servicios, _fix_jsonld_aggregaterating_servicios),
    ("jsonld-name-colonia", "JSON-LD Electrician.name con sufijo ' - <Colonia>' en colonias → 'Electricista Culiacán Pro' (entidad única; la zona vive en areaServed)",
     "mecanico", _det_jsonld_name_colonia, _fix_jsonld_name_colonia),
    ("logo-alt-acento", "alt del logo del header sin tilde 'Electricista Culiacan Pro - Logo' (32 páginas de servicio, bk-015c4cc4) → 'Electricista Culiacán Pro - Logo' (consistencia NAP con index.html); literal exacto, no toca 'Culiacan' en URLs/href/title",
     "mecanico", _det_logo_alt_acento, _fix_logo_alt_acento),
    ("colonia-jsonld-business-id", "nodo Electrician de las 29 colonias INDEXABLES con name+url propios de la colonia en vez de la entidad única del sitio → mismo @id (#business) y url raíz que home/servicios/blog; areaServed/telephone/address/openingHoursSpecification/BreadcrumbList intactos; excluye las 612 colonias NOINDEX (mismo literal) vía es_noindex(h)",
     "mecanico", _det_colonia_jsonld_business_id, _fix_colonia_jsonld_business_id),
    ("colonia-hero-cta-directo", "hero de las 29 colonias INDEXABLES con un solo botón 'Solicitar Atención Inmediata' que ancla a #contacto (primer WhatsApp real a ~6200px en móvil) → par de botones directos WhatsApp (btn-primary) + Llamar (btn-secondary) copiado byte a byte del hero de la home; único cambio: el href de WhatsApp es el del botón wa.me de #contacto de esa página; excluye las 613 colonias NOINDEX",
     "mecanico", _det_colonia_hero_cta_directo, _fix_colonia_hero_cta_directo),
    ("contacto-widget-tap44", "enlaces tel/wa.me/mailto del bloque 'Información de Contacto' de 30 páginas a 20 px de alto → display:inline-flex;align-items:center;min-height:44px (bk-103ef582)",
     "mecanico", _det_contacto_widget_tap44, _fix_contacto_widget_tap44),
    ("mininav-pie-tap44", "enlaces del mini-nav del pie de 30 páginas a 19 px de alto → display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px (bk-3c351732)",
     "mecanico", _det_mininav_pie_tap44, _fix_mininav_pie_tap44),
    ("certificacion-propia-a-norma", "el negocio afirmaba certificación propia ('cuentan con certificación profesional' en 13 servicios; benefit 'Certificados/Profesionales' en 33 colonias INDEXABLES) → 'a norma NOM-001-SEDE' (REGLAS OVERCLAIM-CFE / ronda 16-dic); excluye las 606 colonias NOINDEX vía es_noindex(h)",
     "mecanico", _det_certificacion_propia, _fix_certificacion_propia),
]


# ──────────────────── ASSET FIXERS (CSS/JS COMPARTIDO, no por página) ────────────────────
# Operan UNA vez sobre los assets compartidos (los 3 CSS) en vez de por página HTML. Cuando
# tocan CSS, bumpean el ?v= en las páginas que lo referencian + CACHE_VERSION de sw.js — el CSS
# se sirve `immutable`, así que cambiar el contenido NO basta: hay que cambiar la URL (el ?v=).
# Riesgo mecánico → auto, sin límite.
CSS_FILES = ["styles.css", "styles.min.css", "styles.7f293647.css"]
SW_FILE = "sw.js"

# Selectores interactivos que DEBEN ser tap-target ≥44px en móvil. Ampliar cuando un revisor a11y
# encuentre uno nuevo. El electricista usa `.breadcrumb-link`; se incluye el del hermano por si acaso.
TAP_SELECTORS = [".breadcrumb-link", ".breadcrumb-item a"]


def _bump_sw():
    """Sube CACHE_VERSION 'vN' → 'vN+1' en sw.js (cache-busting de 1 archivo)."""
    p = os.path.join(ROOT, SW_FILE)
    try:
        s = open(p, encoding="utf-8").read()
    except Exception:
        return 0
    def repl(m):
        return "%s%d%s" % (m.group(1), int(m.group(2)) + 1, m.group(3))
    nuevo, n = re.subn(r"(CACHE_VERSION\s*=\s*['\"]v)(\d+)(['\"])", repl, s, count=1)
    if n:
        open(p, "w", encoding="utf-8").write(nuevo)
    return n


def _bump_css_version_html(version):
    """Sube el token `styles*.css?v=…` a `version` en TODAS las páginas HTML **y en el
    precache de sw.js** (llevaba la URL ?v= vieja hardcodeada → el SW nuevo precacheaba
    CSS stale aunque CACHE_VERSION subiera). OBLIGATORIO al cambiar un CSS: se sirve
    `immutable`. Acepta tokens de 8-12 dígitos (fecha o fecha+hora). Devuelve
    (páginas tocadas, fallos de escritura)."""
    n_files, fallos = 0, 0
    targets = sorted(set(glob.glob(os.path.join(ROOT, "**", "*.html"), recursive=True)))
    targets.append(os.path.join(ROOT, SW_FILE))
    for p in targets:
        if "/node_modules/" in p or "/.git/" in p:
            continue
        # el token de cache NO respeta CUARENTENA: check 40 exige el mismo ?v= en todas las páginas (bk-02768d84)
        try:
            s = open(p, encoding="utf-8").read()
        except Exception:
            continue
        s2, k = re.subn(r'(styles[\w.]*\.css\?v=)\d{8,12}', r'\g<1>' + version, s)
        if k and s2 != s:
            try:
                open(p, "w", encoding="utf-8").write(s2)
                n_files += 1
            except Exception:
                fallos += 1
    return n_files, fallos


# Estado del cache-busting: hash de los 3 CSS registrado DESPUÉS del último bump exitoso.
# Si al arrancar difiere, un cambio de CSS quedó SIN bump (fixer muerto a medias) → se
# repara aquí mismo. Sin esto, CSS viejo cacheado 1 año sin ningún sensor.
BUMP_STATE = os.path.join(ROOT, ".pipeline", "css-bump-state.json")
JS_BUMP_STATE = os.path.join(ROOT, ".pipeline", "js-bump-state.json")

def _css_hash():
    import hashlib
    hh = hashlib.sha256()
    for css_name in CSS_FILES:
        try:
            hh.update(open(os.path.join(ROOT, css_name), "rb").read())
        except Exception:
            hh.update(b"(ausente)")
    return hh.hexdigest()

def _token_version():
    """Token ?v= nuevo: fecha (AAAAMMDD); si las páginas YA traen el de hoy, fecha+hora
    (AAAAMMDDHHMM) para que el segundo cambio del día también rompa el cache."""
    hoy = datetime.date.today().strftime("%Y%m%d")
    try:
        home = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        if re.search(r'styles[\w.]*\.css\?v=' + hoy + r'(?!\d)', home):
            return datetime.datetime.now().strftime("%Y%m%d%H%M")
    except Exception:
        pass
    return hoy

def _do_full_bump(motivo):
    """Bump completo (?v= en páginas+sw + CACHE_VERSION) y registro del estado."""
    version = _token_version()
    np, nf = _bump_css_version_html(version)
    print("  ✅ ?v=%s bumpeado en %d archivo(s)%s [%s]" % (
        version, np, (" · ⚠️ %d fallo(s) de escritura" % nf) if nf else "", motivo))
    nb = _bump_sw()
    print("  ✅ %s → CACHE_VERSION +1" % SW_FILE if nb else "  ⚠️  no pude bumpear %s" % SW_FILE)
    ok = (nf == 0 and nb > 0)
    if ok:
        import json as _json
        try:
            open(BUMP_STATE, "w", encoding="utf-8").write(
                _json.dumps({"css_sha256": _css_hash(), "token": version,
                             "fecha": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
        except Exception:
            print("  ⚠️  no pude escribir %s (el auto-reparo del próximo run re-bumpeará)" % BUMP_STATE)
    return ok


# ── Mismo mecanismo de cache-busting + auto-reparo que el CSS (líneas arriba), pero para
#    main.min.js (bk-1b42fc8d, versionado 2026-07-25: el JS servido no tenía ningún
#    cache-busting bajo Cache-Control immutable). Sin este sensor, un cambio futuro de
#    main.min.js sin re-versionar ?v= se serviría obsoleto a usuarios con cache viva
#    hasta 30 días, en silencio — hallazgo del verificador 2026-07-25 sobre esta misma
#    corrida (el token se leía en cmd_verify pero nada lo escribía tras un cambio real). ──
def _js_hash():
    import hashlib
    try:
        return hashlib.sha256(open(os.path.join(ROOT, "main.min.js"), "rb").read()).hexdigest()
    except Exception:
        return None

def _token_version_js():
    hoy = datetime.date.today().strftime("%Y%m%d")
    try:
        home = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        if re.search(r'main\.min\.js\?v=' + hoy + r'(?!\d)', home):
            return datetime.datetime.now().strftime("%Y%m%d%H%M")
    except Exception:
        pass
    return hoy

def _bump_js_version_html(version):
    """Sube el token `main.min.js?v=…` a `version` en TODAS las páginas HTML y en el
    precache de sw.js. Espeja _bump_css_version_html. Devuelve (páginas tocadas, fallos)."""
    n_files, fallos = 0, 0
    targets = sorted(set(glob.glob(os.path.join(ROOT, "**", "*.html"), recursive=True)))
    targets.append(os.path.join(ROOT, SW_FILE))
    for p in targets:
        if "/node_modules/" in p or "/.git/" in p:
            continue
        # el token de cache NO respeta CUARENTENA: check 40 exige el mismo ?v= en todas las páginas (bk-02768d84)
        try:
            s = open(p, encoding="utf-8").read()
        except Exception:
            continue
        s2, k = re.subn(r'(main\.min\.js\?v=)\d{8,12}', r'\g<1>' + version, s)
        if k and s2 != s:
            try:
                open(p, "w", encoding="utf-8").write(s2)
                n_files += 1
            except Exception:
                fallos += 1
    return n_files, fallos

def _do_full_js_bump(motivo):
    version = _token_version_js()
    np, nf = _bump_js_version_html(version)
    print("  ✅ main.min.js?v=%s bumpeado en %d archivo(s)%s [%s]" % (
        version, np, (" · ⚠️ %d fallo(s) de escritura" % nf) if nf else "", motivo))
    ok = (nf == 0)
    if ok:
        import json as _json
        try:
            open(JS_BUMP_STATE, "w", encoding="utf-8").write(
                _json.dumps({"js_sha256": _js_hash(), "token": version,
                             "fecha": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
        except Exception:
            print("  ⚠️  no pude escribir %s (el auto-reparo del próximo run re-bumpeará)" % JS_BUMP_STATE)
    return ok

def _check_js_bump(apply):
    """AUTO-REPARO: si el hash de main.min.js difiere del registrado tras el último bump,
    cambió sin re-versionar ?v= → se re-bumpea aunque hoy no haya nada más que arreglar."""
    import json as _json
    try:
        estado = _json.loads(open(JS_BUMP_STATE, encoding="utf-8").read())
    except Exception:
        estado = None
    if estado and estado.get("js_sha256") and estado["js_sha256"] != _js_hash():
        if apply:
            print("JS asset: ⚠️ main.min.js cambió SIN bump registrado (corrida anterior muerta a medias) → re-bump:")
            return _do_full_js_bump("auto-reparo")
        else:
            print("JS asset: ⚠️ main.min.js difiere del último bump registrado — con --apply se auto-repara (re-bump).")
    elif apply and estado is None:
        try:
            open(JS_BUMP_STATE, "w", encoding="utf-8").write(
                _json.dumps({"js_sha256": _js_hash(), "token": "(baseline)",
                             "fecha": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
            print("JS asset: línea base de bump registrada (%s)." % os.path.relpath(JS_BUMP_STATE, ROOT))
        except Exception:
            pass
    return True


def _fix_tap_target(css):
    """Garantiza min-height:44px + inline-flex centrado en cada TAP_SELECTORS. Idempotente.
    Solo toca reglas STANDALONE (inicio o tras `}`), nunca un selector embebido en un grupo."""
    n = 0
    for sel in TAP_SELECTORS:
        pat = re.compile(r"(^|\})(" + re.escape(sel) + r")\{([^}]*)\}", re.M)
        m = pat.search(css)
        if not m:
            continue
        decl = m.group(3)
        if "min-height:44px" in decl.replace(" ", ""):
            continue
        nuevo = decl
        if "display:inline-flex" not in nuevo.replace(" ", ""):
            nuevo = re.sub(r"display:\s*inline-block", "display:inline-flex;align-items:center", nuevo)
            if "display:inline-flex" not in nuevo.replace(" ", ""):
                nuevo = "display:inline-flex;align-items:center;" + nuevo
        nuevo = "min-height:44px;" + nuevo
        css = css[:m.start()] + m.group(1) + sel + "{" + nuevo + "}" + css[m.end():]
        n += 1
    return css, n


# ── contraste .nav-link (HISTORIAL a11y-nav-link-contraste-20260714): #f97316 sobre el nav
#    scrolled/menú móvil (fondo casi-blanco) da ~2.9:1, falla WCAG AA. El CSS crítico inline
#    de index.html ya usa el color correcto #C2410C (~5.2:1); alinear la hoja externa. ──
_NAVLINK_COLOR = re.compile(r'([.\w-]*nav-link[.\w-]*\{[^}]*?)color:#f97316', re.I)

def _fix_navlink_contrast(css):
    return _NAVLINK_COLOR.subn(r'\g<1>color:#C2410C', css)


# ── contraste texto var(--brand) #E36414 sobre fondo claro (~3.44:1, falla WCAG AA 4.5:1) en
#    5 selectores de texto normal (revisor-a11y 2026-07-16): usar var(--brand-dark) #C2410C
#    (~5.18:1), YA es la variable de marca establecida (no se introduce color nuevo). NO toca
#    .btn-primary (fondo del CTA principal, cambio de marca site-wide → pendiente humano). ──
_TEXT_CONTRAST_SELECTORS = [
    r"\.read-more",
    r"\.blog-content \.read-more",
    r"\.faq-item h3",
    r"\.emergency-action",
    r"\.pricing-table td:last-child",
    r"\.pricing-note a",
]

def _fix_text_contrast_brand_dark(css):
    n = 0
    for sel in _TEXT_CONTRAST_SELECTORS:
        pat = re.compile(r"(" + sel + r"\{[^}]*?)color:var\(--brand\)(?!-)")
        css, k = pat.subn(r"\g<1>color:var(--brand-dark)", css)
        n += k
    return css, n


# ── contraste del borde de .contact-form input/textarea (var(--border) #E2E8F0 sobre blanco
#    ~1.23:1, falla WCAG 1.4.11 non-text contrast ≥3:1) — revisor-a11y 2026-07-16. Solo el
#    borde por defecto de estos 2 campos; NO se toca la variable --border global (se usa en
#    otros divisores de menor énfasis donde el cambio no aplica). ──
_FORM_BORDER = re.compile(
    r"(\.contact-form input,\.contact-form textarea\{padding:12px;)border:1px solid var\(--border\)"
)

def _fix_form_border_contrast(css):
    return _FORM_BORDER.subn(r"\g<1>border:1px solid #94A3B8", css)


# ── contraste .nav-link:hover (revisor-a11y 2026-07-24): color:#ea580c !important sobre fondo
#    claro da ~3.56:1, falla WCAG AA 4.5:1 (texto 20px/600 no califica como "grande"). Es una
#    regla DISTINTA de nav-link-contrast (esa apunta a #f97316 en el estado base/menú móvil);
#    #ea580c solo aparece en el :hover del nav desktop. Mismo color de reemplazo ya establecido
#    (#C2410C, ~5.18:1). ──
_NAVLINK_HOVER_COLOR = re.compile(r'(\.nav-link:hover\{)color:#ea580c')

def _fix_navlink_hover_contrast(css):
    return _NAVLINK_HOVER_COLOR.subn(r'\g<1>color:#C2410C', css)


# ── tap-target .read-more (HISTORIAL movil-tap-target-secundario-20260714, pendiente desde
#    esa fecha): ~186x27px medido en vivo, bajo el mínimo 44px de WCAG 2.5.8/2.5.5 (aunque
#    pasa el mínimo AA de 24px). index.html ya trae este mismo min-height:44px en su CSS
#    crítico inline para #lista-servicios-seo; aquí se replica para .read-more en la hoja
#    externa (afecta tarjetas de blog/noticias). NO toca color (ya migrado a --brand-dark
#    por text-contrast-brand-dark) — solo agrega las 3 declaraciones de tap-target. ──
_READMORE_TAPTARGET = re.compile(r'(\.(?:blog-content \.)?read-more\{)(?!display:inline-flex)')

def _fix_readmore_taptarget(css):
    return _READMORE_TAPTARGET.subn(r'\g<1>display:inline-flex;align-items:center;min-height:44px;', css)


# ── foco de teclado ANULADO en el formulario de leads (revisor-a11y a11y-002, 2026-07-26):
#    .contact-form input:focus,.contact-form textarea:focus{outline:none;...} apaga el anillo
#    de foco global :focus-visible (WCAG 2.4.7) en los 3 campos del ÚNICO formulario de
#    conversión del sitio; solo queda un cambio de borde ~1.49:1 (falla WCAG 2.4.11 ≥3:1). ──
_FORM_FOCUS_OUTLINE = re.compile(
    r'(\.contact-form input:focus,\.contact-form textarea:focus\{)outline:none;'
)

def _fix_form_focus_outline(css):
    return _FORM_FOCUS_OUTLINE.subn(r'\g<1>outline:3px solid #C2410C;outline-offset:2px;', css)


# ── contraste del CTA de WhatsApp (revisor-a11y a11y-003, 2026-07-26): texto blanco sobre el
#    primer stop del gradient (#25D366) da 1.98:1 (h3) / 1.84:1 (p) — el peor contraste medido
#    en el sitio. CORRECCIÓN (verificador, misma corrida): la 1ª versión solo cambió el primer
#    stop a #075E54 y dejó #128C7E en el segundo — blanco sobre #128C7E da 4.14:1, sigue bajo
#    4.5:1 para texto normal (el <p> del bloque cae justo en esa zona del gradiente). Se usa
#    un color SÓLIDO (mismo teal de marca #075E54, contrato 2026-06-21, ya aprobado para el
#    mismo propósito en .hero-availability): blanco sobre #075E54 = 7.67:1 en TODO el box,
#    sin depender de en qué punto del gradiente caiga cada línea de texto. NO se toca el botón
#    flotante de WhatsApp (#25d366 sigue legítimo ahí). ──
_WHATSAPP_CTA_GRADIENT = re.compile(
    r'(\.whatsapp-cta-box\{[^}]*background:)linear-gradient\(135deg,#25D366 0%,#128C7E 100%\)'
)
_WHATSAPP_CTA_GRADIENT_PARTIAL = re.compile(
    r'(\.whatsapp-cta-box\{[^}]*background:)linear-gradient\(135deg,#075E54 0%,#128C7E 100%\)'
)

def _fix_whatsapp_cta_contrast(css):
    css, n1 = _WHATSAPP_CTA_GRADIENT.subn(r'\g<1>#075E54', css)
    css, n2 = _WHATSAPP_CTA_GRADIENT_PARTIAL.subn(r'\g<1>#075E54', css)
    return css, n1 + n2


# ── contraparte responsive de hero-white-on-white (corrección 2026-07-26, ver nota arriba):
#    .hero-atendemos-ahora debe quedar OSCURO solo bajo el mismo @media(max-width:768px) que
#    pone .hero-content{background:#fff}; en escritorio conserva el color:#fff inline (correcto
#    sobre el overlay oscuro de la foto). Se inserta la regla junto a .hero-content dentro del
#    MISMO bloque @media para no crear un @media nuevo. ──
_HERO_CONTENT_MOBILE = re.compile(
    r'(\.hero-content\{padding:1\.25rem !important;margin:0 auto 0\.5rem auto !important;'
    r'background:#fff !important;[^}]*\})'
)

def _fix_hero_atendemos_css(css):
    if ".hero-atendemos-ahora" in css:
        return css, 0
    return _HERO_CONTENT_MOBILE.subn(r'\g<1>.hero-atendemos-ahora{color:#475569 !important}', css)


def _fix_font_dedup_css(css):
    n = 0
    for old, new in _FONT_DEDUP_MAP:
        css, k = re.subn(re.escape(old), new, css)
        n += k
    return css, n


# ── contraste del CTA principal .btn-primary (revisor-a11y a11y-001, 2026-08-01): texto blanco
#    sobre --gradient-brand (linear-gradient(135deg,#F97316 0%,#E36414 100%)) da 2.80:1/3.44:1 en
#    cada stop, ninguno alcanza 4.5:1 AA para texto normal — es el botón de conversión de ~690
#    páginas (WhatsApp, Enviar Cotización, Reseñas). Oscurecido a los DOS tonos ya aprobados por
#    contrato de marca (CLAUDE.md, REGLAS.md 2026-07-27): #C2410C (5.18:1) → #7C2D12 (9.37:1), sin
#    introducir ningún color nuevo. También decorativo (::before/::after, .step-number con texto
#    blanco): mejora, no rompe nada, ninguno depende del tono claro. ──
_GRADIENT_BRAND = re.compile(r'--gradient-brand:linear-gradient\(135deg,#F97316 0%,#E36414 100%\)')

def _fix_gradient_brand_contrast(css):
    return _GRADIENT_BRAND.subn('--gradient-brand:linear-gradient(135deg,#C2410C 0%,#7C2D12 100%)', css)


ASSET_FIXERS = [
    ("tap-target-44",
     "tap target <44px en selectores interactivos compartidos (migas) → min-height:44px en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_tap_target),
    ("nav-link-contrast",
     "contraste .nav-link #f97316 (~2.9:1, falla WCAG AA) → #C2410C (~5.2:1, paridad con el inline de index.html) en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_navlink_contrast),
    ("text-contrast-brand-dark",
     "contraste de texto var(--brand) #E36414 (~3.44:1, falla WCAG AA) en .read-more/.faq-item h3/.emergency-action/.pricing-table/.pricing-note → var(--brand-dark) #C2410C (~5.18:1) en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_text_contrast_brand_dark),
    ("form-border-contrast",
     "borde de .contact-form input/textarea var(--border) #E2E8F0 (~1.23:1, falla WCAG 1.4.11) → #94A3B8 (~3.1:1) en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_form_border_contrast),
    ("navlink-hover-contrast",
     "contraste .nav-link:hover #ea580c (~3.56:1, falla WCAG AA) → #C2410C (~5.18:1) en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_navlink_hover_contrast),
    ("readmore-taptarget",
     "tap target .read-more/.blog-content .read-more ~186x27px (<44px, WCAG 2.5.8) → +display:inline-flex;align-items:center;min-height:44px en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_readmore_taptarget),
    ("form-focus-outline",
     "foco de teclado anulado en .contact-form input/textarea (outline:none, WCAG 2.4.7/2.4.11) → outline:3px solid #C2410C en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_form_focus_outline),
    ("whatsapp-cta-contrast",
     "contraste del CTA de WhatsApp (~1.98:1 blanco sobre #25D366, falla WCAG AA) → #075E54 teal de marca (~7.4:1) en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_whatsapp_cta_contrast),
    ("font-dedup-css",
     "@font-face de los 3 CSS apunta a inter-500/600.woff2 o montserrat-700.woff2 (copias byte-a-byte) → consolida la URL en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_font_dedup_css),
    ("hero-atendemos-ahora-css",
     "contraparte responsive de hero-white-on-white: .hero-atendemos-ahora oscuro SOLO bajo @media(max-width:768px) (en escritorio el <p> inline sigue #fff, correcto sobre el overlay del hero) en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_hero_atendemos_css),
    ("gradient-brand-contrast",
     "contraste de .btn-primary (~690 páginas, texto blanco sobre --gradient-brand #F97316→#E36414, 2.80-3.44:1, falla WCAG AA) → #C2410C→#7C2D12 (5.18-9.37:1), tonos ya aprobados por contrato de marca, en los 3 CSS + bump ?v=/sw.js",
     "mecanico", _fix_gradient_brand_contrast),
]


def cmd_run_assets(apply, solo=None):
    """Corre los ASSET_FIXERS sobre los 3 CSS; si alguno toca CSS y se aplica, corre el bump
    completo. AUTO-REPARO previo: si el hash de los CSS difiere del registrado tras el último
    bump (fixer muerto a medias), se re-bumpea aunque hoy no haya nada que arreglar.
    Devuelve (total, bump_fallido)."""
    fixers = [f for f in ASSET_FIXERS if (solo is None or f[0] == solo)]
    if not fixers:
        return 0, False
    bump_fallido = False

    import json as _json
    try:
        estado = _json.loads(open(BUMP_STATE, encoding="utf-8").read())
    except Exception:
        estado = None
    if estado and estado.get("css_sha256") and estado["css_sha256"] != _css_hash():
        if apply:
            print("ASSET fixers: ⚠️ los CSS cambiaron SIN bump registrado (corrida anterior muerta a medias) → re-bump:")
            if not _do_full_bump("auto-reparo"):
                bump_fallido = True
        else:
            print("ASSET fixers: ⚠️ los CSS difieren del último bump registrado — con --apply se auto-repara (re-bump).")

    total, css_tocado, lineas = 0, False, []
    for fid, _, _, fix in fixers:
        for css_name in CSS_FILES:
            p = os.path.join(ROOT, css_name)
            try:
                s = open(p, encoding="utf-8").read()
            except Exception:
                continue
            s2, n = fix(s)
            if n:
                total += n
                css_tocado = True
                if apply:
                    open(p, "w", encoding="utf-8").write(s2)
                lineas.append("  %s %s → %s×%d%s" % (
                    "✅" if apply else "○", css_name, fid, n, "" if apply else " (dry-run)"))
    if lineas:
        print("ASSET fixers (CSS compartido):")
        for ln in lineas:
            print(ln)
        if css_tocado and apply:
            if not _do_full_bump("fix aplicado"):
                bump_fallido = True
        elif css_tocado:
            print("  (con --apply: bumpea ?v= en las páginas + sw.js — necesario por el cache immutable)")
    elif apply and estado is None:
        # Primer run con el estado nuevo: registrar la línea base sin bumpear nada.
        try:
            open(BUMP_STATE, "w", encoding="utf-8").write(
                _json.dumps({"css_sha256": _css_hash(), "token": "(baseline)",
                             "fecha": datetime.datetime.now().isoformat(timespec="seconds")}) + "\n")
            print("ASSET fixers: línea base de bump registrada (%s)." % os.path.relpath(BUMP_STATE, ROOT))
        except Exception:
            pass
    return total, bump_fallido


def paginas_default():
    pats = [
        "index.html",
        "*/index.html",                        # secciones top-level (contacto, precios, blog…)
        "servicios/*/index.html",
        "servicios/*/*/index.html",            # colonias bajo cualquier subdir de servicios
        "blog/*/index.html",
    ]
    out = []
    for p in pats:
        out += glob.glob(os.path.join(ROOT, p))
    return sorted(set(out))


def cmd_list():
    print("Auto-fixers registrados (todos riesgo MECÁNICO → auto, sin límite):")
    print(" PÁGINA (HTML, por archivo):")
    for fid, desc, riesgo, _, _ in FIXERS:
        print("  • %-14s %s" % (fid, desc))
    print(" ASSET (CSS/JS compartido, una vez + bump ?v=/sw.js):")
    for fid, desc, riesgo, _ in ASSET_FIXERS:
        print("  • %-14s %s" % (fid, desc))
    print("\nBorrar huérfanos: .pipeline/limpiar-huerfanos.py (no vive aquí: es borrado, no edición).")


def cmd_run(args):
    apply = "--apply" in args
    solo = args[args.index("--solo") + 1] if "--solo" in args else None
    paths = [a for a in args if not a.startswith("--") and a != solo]
    full_run = not paths   # sin rutas explícitas → barrido de todo el sitio
    if not paths:
        paths = paginas_default()
    fixers = [f for f in FIXERS if (solo is None or f[0] == solo)]
    asset_ids = {f[0] for f in ASSET_FIXERS}

    total = 0
    saltadas = 0
    for p in paths:
        if os.path.relpath(p, ROOT) in CUARENTENA:
            saltadas += 1
            continue
        try:
            h = open(p, encoding="utf-8").read()
        except Exception:
            continue
        orig = h
        aplicados = []
        for fid, _, _, det, fix in fixers:
            if det(h):
                h2, n = fix(h)
                if n:
                    h = h2
                    aplicados.append("%s×%d" % (fid, n))
        if aplicados:
            total += 1
            rel = os.path.relpath(p, ROOT)
            if apply and h != orig:
                with open(p, "w", encoding="utf-8") as f:
                    f.write(h)
                print("  ✅ %s → %s" % (rel, ", ".join(aplicados)))
            else:
                print("  ○ %s → %s (dry-run)" % (rel, ", ".join(aplicados)))

    print("")
    if saltadas:
        print("⏸  %d página(s) en CUARENTENA saltadas (contenido delgado preexistente; ver backlog)." % saltadas)
    if total == 0:
        print("✅ Nada que arreglar: el sitio ya está limpio para estos fixers.")
    else:
        print("%s %d página(s) con fix mecánico%s." % (
            "✅ Arregladas" if apply else "○ Arreglaría", total, "" if apply else " (corre con --apply)"))

    # ASSET fixers (CSS compartido): en barrido completo, o si --solo nombra uno de asset.
    if full_run or (solo in asset_ids):
        _, bump_fallido = cmd_run_assets(apply, solo=solo if solo in asset_ids else None)
        if bump_fallido:
            # Exit ≠ 0: un CSS cambiado sin bump completo es un estado inconsistente que
            # el orquestador DEBE ver (antes solo se imprimía un ⚠️ y exit 0).
            print("❌ bump de cache-busting INCOMPLETO — revisar antes de publicar.")
            sys.exit(1)
    if full_run:
        if not _check_js_bump(apply):
            print("❌ bump de cache-busting de JS INCOMPLETO — revisar antes de publicar.")
            sys.exit(1)


def cmd_verify(args):
    """LOTE MECÁNICO VERIFICADO (candado de FASE 8): certifica qué archivos HTML del diff
    vs --base fueron producidos ÍNTEGRAMENTE por los FIXERS registrados. Para cada HTML
    cambiado: toma su contenido en el ref base, le aplica SOLO los fixers (mismo orden que
    `run`) y exige igualdad BYTE A BYTE con el working tree; además exige idempotencia
    (ningún detector debe seguir disparando sobre el resultado). Un archivo que no calza
    es edición LIBRE: no invalida el lote, pero cuenta contra el cap de 18.
    Salida: JSON {mecanicos, libres, archivos_libres} + exit 0 (exit 2 solo si git falla)."""
    import json as _json
    import subprocess
    base = args[args.index("--base") + 1] if "--base" in args else "main"

    # Token del último bump de ASSET fixers (?v= en las páginas + sw.js). Un ASSET fixer
    # (p.ej. tap-target-44, nav-link-contrast) toca el CSS compartido y por cache immutable
    # obliga a re-versionar ?v= en TODAS las páginas — eso es mecánico también, pero cmd_run
    # solo reconstruye los FIXERS por página, así que sin esto CUALQUIER bump site-wide
    # marcaría el lote entero como "libre" (bug real, detectado 2026-07-14: 691/691 libres
    # tras un bump limpio). Se aplica la MISMA sustitución de _bump_css_version_html al
    # reconstruido antes de comparar byte a byte.
    _bump_token = None
    try:
        _bump_token = _json.loads(open(BUMP_STATE, encoding="utf-8").read()).get("token")
    except Exception:
        pass
    # Mismo mecanismo que el bump de CSS, pero para main.min.js (bk-1b42fc8d, versionado
    # 2026-07-25: el JS servido no tenía cache-busting bajo Cache-Control immutable).
    _js_bump_token = None
    try:
        _js_bump_token = _json.loads(open(JS_BUMP_STATE, encoding="utf-8").read()).get("token")
    except Exception:
        pass

    def _git(*a):
        return subprocess.run(["git"] + list(a), capture_output=True, cwd=ROOT)

    diff = _git("diff", "--name-only", base, "--")
    if diff.returncode != 0:
        print("❌ git diff falló: %s" % diff.stderr.decode("utf-8", "replace").strip()); sys.exit(2)
    cambiados = [f for f in diff.stdout.decode("utf-8").splitlines() if f.strip()]
    html = [f for f in cambiados if f.endswith(".html")]
    no_html = [f for f in cambiados if not f.endswith(".html")]

    mecanicos, libres = [], []
    for rel in html:
        show = _git("show", "%s:%s" % (base, rel))
        if show.returncode != 0:
            libres.append((rel, "nuevo en el diff (no existe en %s)" % base)); continue
        try:
            h = show.stdout.decode("utf-8")
            actual = open(os.path.join(ROOT, rel), encoding="utf-8").read()
        except Exception as e:
            libres.append((rel, "ilegible: %s" % e)); continue
        en_cuarentena = rel in CUARENTENA
        if not en_cuarentena:
            for fid, _, _, det, fix in FIXERS:
                if det(h):
                    h2, n = fix(h)
                    if n:
                        h = h2
        if _bump_token and re.search(r'styles[\w.]*\.css\?v=\d{8,12}', h):
            h = re.sub(r'(styles[\w.]*\.css\?v=)\d{8,12}', r'\g<1>' + _bump_token, h)
        if _js_bump_token and re.search(r'main\.min\.js\?v=\d{8,12}', h):
            h = re.sub(r'(main\.min\.js\?v=)\d{8,12}', r'\g<1>' + _js_bump_token, h)
        elif _js_bump_token and re.search(r'main\.min\.js"', h) and re.search(r'main\.min\.js\?v=\d{8,12}', actual):
            h = re.sub(r'main\.min\.js"', 'main.min.js?v=' + _js_bump_token + '"', h)
        if h != actual:
            libres.append((rel, "no equivale a base+fixers (hay edición manual)")); continue
        residuo = [] if en_cuarentena else [
            fid for fid, _, _, det, fix in FIXERS if det(actual) and fix(actual)[1]]
        if residuo:
            libres.append((rel, "no idempotente: %s sigue disparando" % ",".join(residuo))); continue
        mecanicos.append(rel)

    for rel, motivo in libres:
        print("  ✋ LIBRE  %s — %s" % (rel, motivo))
    if no_html:
        print("  ℹ️  fuera del lote (no HTML, los juzga el candado normal): %s" % ", ".join(no_html))
    print(_json.dumps({"base": base, "mecanicos": len(mecanicos), "libres": len(libres),
                       "archivos_libres": [r for r, _ in libres], "no_html": no_html},
                      ensure_ascii=False))


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__); sys.exit(0)
    cmd = sys.argv[1]
    if cmd == "list":
        cmd_list()
    elif cmd == "run":
        cmd_run(sys.argv[2:])
    elif cmd == "verify":
        cmd_verify(sys.argv[2:])
    else:
        print("comando desconocido: %s" % cmd); sys.exit(2)


if __name__ == "__main__":
    main()
