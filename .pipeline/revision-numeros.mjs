#!/usr/bin/env node
// Revisión de números del sitio (Héctor, 20-dic-2026): correr SIEMPRE antes de darle
// visitas / WhatsApp / llamadas a Héctor. Junta Search Console + GA4 y marca ALERTA en lo
// que no cuadra. Solo lectura. Uso:  node .pipeline/revision-numeros.mjs [dias=30]
// Por qué existe: del 28-nov al 2-dic-2026 GA4 contó 0 visitas mientras Google mandaba
// 104 clics, y nadie se enteró: el dominio había vencido y el sitio no abría. Reglas: REGLAS.md «revision-numeros-20261220».
import { google } from '/Users/openclaw/gsc-mcp/node_modules/googleapis/build/src/index.js';
import { readFileSync } from 'fs';
import { execSync } from 'child_process';

const DOMINIO = process.env.SITIO || 'electricistaculiacanpro.mx'; // SITIO=plomeroculiacanpro.mx para otro sitio de sites.json
const CIUDAD = 'Culiacan';
const DIAS = Number(process.argv[2] || 30);
const D = '/Users/openclaw/gsc-mcp/';
const sitio = JSON.parse(readFileSync(D + 'sites.json'))[DOMINIO];
const cs = JSON.parse(readFileSync(D + 'client_secret.json')); const { client_id, client_secret } = cs.installed || cs.web;
const auth = new google.auth.OAuth2(client_id, client_secret, 'http://localhost:3847/oauth2callback');
auth.setCredentials(JSON.parse(readFileSync(D + 'gsc-token.json')));
const ga = google.analyticsdata({ version: 'v1beta', auth });
const sc = google.searchconsole({ version: 'v1', auth });
const PROP = 'properties/' + sitio.ga4;

const iso = d => d.toLocaleDateString('en-CA', { timeZone: 'America/Mazatlan' }); // fecha de Culiacán, no UTC
const haceDias = n => { const d = new Date(); d.setDate(d.getDate() - n); return iso(d); };
const FIN = haceDias(0), INI = haceDias(DIAS - 1);
const INI_ANT = haceDias(2 * DIAS - 1), FIN_ANT = haceDias(DIAS);
const alertas = [], avisos = [];
const ALERTA = t => { alertas.push(t); console.log('  🔴 ALERTA: ' + t); };
const AVISO = t => { avisos.push(t); console.log('  🟡 ' + t); };
const pct = (a, b) => b ? Math.round(100 * a / b) : 0;

const F = (campo, valor) => ({ filter: { fieldName: campo, stringFilter: { value: valor, matchType: 'EXACT' } } });
async function GA(dims, mets, filtros = [], ini = INI, fin = FIN) {
  const fs = [F('hostName', DOMINIO), ...filtros];
  const r = await ga.properties.runReport({ property: PROP, requestBody: {
    dateRanges: [{ startDate: ini, endDate: fin }],
    dimensions: dims.map(name => ({ name })), metrics: mets.map(name => ({ name })),
    dimensionFilter: fs.length === 1 ? fs[0] : { andGroup: { expressions: fs } },
    metricAggregations: ['TOTAL'], limit: 1000 } });
  const filas = (r.data.rows || []).map(x => ({ d: (x.dimensionValues || []).map(v => v.value), m: (x.metricValues || []).map(v => +v.value) }));
  return { filas, total: (r.data.totals?.[0]?.metricValues || []).map(v => +v.value) };
}
async function GSC(dims, ini, fin) {
  const r = await sc.searchanalytics.query({ siteUrl: sitio.property, requestBody: { startDate: ini, endDate: fin, dimensions: dims, rowLimit: 25000 } });
  return r.data.rows || [];
}
const LEAD = [F('eventName', 'generate_lead')];

console.log(`\n=== Revisión de números ${DOMINIO} · ${INI} a ${FIN} (${DIAS} días) ===\n`);

// 0. Dominio por vencer. CAUSA REAL del hueco 28-nov→2-dic-2026: el dominio venció el
// 22-nov (registrado 22-nov-2025 por 1 año), GoDaddy lo estacionó y se renovó el 3-dic.
// Google siguió mandando clics a un sitio que no abría. Avisar con 60 días de margen.
console.log('0. ¿Dominio y certificado del electricista y del plomero de Culiacán al día?');
function vence(dom) {
  try {
    const w = execSync(`whois ${dom}`, { encoding: 'utf8', timeout: 20000 });
    const m = w.match(/(?:Expiration Date|Registry Expiry Date):\s*(\d{4}-\d{2}-\d{2})/i);
    if (m) return m[1];
  } catch {}
  try { // .info y otros sin whois útil: RDAP
    const j = JSON.parse(execSync(`curl -sL --max-time 15 https://rdap.org/domain/${dom}`, { encoding: 'utf8' }));
    const e = (j.events || []).find(x => x.eventAction === 'expiration'); if (e) return e.eventDate.slice(0, 10);
  } catch {}
  return null;
}
// Héctor 20-dic-2026: «solo me importan el plomero y el electricista de Culiacán». No revisar otros dominios.
const todosDom = ['electricistaculiacanpro.mx', 'plomeroculiacanpro.mx'];
for (const dom of todosDom) {
  const f = vence(dom);
  if (!f) { AVISO(`${dom}: no pude leer cuándo vence. Revisarlo a mano.`); continue; }
  const dias = Math.round((new Date(f) - new Date()) / 864e5);
  if (dias < 60) ALERTA(`${dom} vence el ${f} (en ${dias} días). Héctor debe renovarlo (GoDaddy/Cloudflare) o prender la renovación automática; si vence, el sitio deja de abrir.`);
  else console.log(`  ✅ ${dom.padEnd(30)} vence ${f} (${dias} días)`);
}
// 0b. Certificado https: el 4-dic-2026 venció el de plomeromazatlanpro.mx (GitHub Pages no lo
// renovó) y el sitio mostró «no seguro» 16 días sin que nadie lo viera.
for (const dom of todosDom) {
  try {
    const o = execSync(`echo | openssl s_client -connect ${dom}:443 -servername ${dom} 2>/dev/null | openssl x509 -noout -enddate`, { encoding: 'utf8', timeout: 20000 });
    const f = new Date(o.split('=')[1]); const dias = Math.round((f - new Date()) / 864e5);
    if (dias < 0) ALERTA(`${dom}: el certificado https VENCIÓ hace ${-dias} días; el sitio sale «no seguro».`);
    else if (dias < 10) ALERTA(`${dom}: el certificado https vence en ${dias} días y no se ha renovado solo.`);
  } catch { AVISO(`${dom}: no pude leer el certificado https (¿el sitio no abre?).`); }
}

if (!sitio.ga4) { console.log(`\n${DOMINIO} no tiene GA4 en sites.json: solo se revisan dominios.`); process.exit(0); }

// 1. Contador ciego: días con clics de Google pero (casi) sin visitas orgánicas en GA4
console.log('1. ¿El contador contó todos los días? (clics de Google vs visitas de Google en GA4)');
const gscDia = await GSC(['date'], INI, FIN);
const gaDia = await GA(['date', 'sessionDefaultChannelGroup'], ['sessions']);
const org = {}, todas = {};
for (const f of gaDia.filas) { const d = f.d[0].replace(/(\d{4})(\d\d)(\d\d)/, '$1-$2-$3'); todas[d] = (todas[d] || 0) + f.m[0]; if (f.d[1] === 'Organic Search') org[d] = (org[d] || 0) + f.m[0]; }
const ciegos = gscDia.filter(x => x.clicks >= 5 && (org[x.keys[0]] || 0) < 0.3 * x.clicks);
const clicsPerdidos = ciegos.reduce((s, x) => s + x.clicks, 0);
if (ciegos.length) ALERTA(`${ciegos.length} día(s) con el contador ciego: ${ciegos.map(x => `${x.keys[0].slice(5)} (Google ${x.clicks} clics, GA4 ${org[x.keys[0]] || 0})`).join(', ')}. Faltan ~${clicsPerdidos} visitas de Google en los números. Primero revisar si el SITIO ABRÍA esos días (dominio vencido, Netlify), luego GTM/GA4.`);
else console.log('  ✅ Todos los días con clics de Google tienen visitas en GA4.');
const ultGsc = gscDia.map(x => x.keys[0]).sort().pop();
console.log(`  (Search Console trae datos hasta ${ultGsc}; los últimos 2-3 días no se pueden comparar todavía)`);

// 2. Visitas por canal + tráfico que parece robot
console.log('\n2. Visitas por canal');
const canal = await GA(['sessionDefaultChannelGroup'], ['sessions', 'totalUsers', 'bounceRate', 'averageSessionDuration']);
const leadCanal = await GA(['sessionDefaultChannelGroup'], ['eventCount', 'totalUsers'], LEAD);
const lc = Object.fromEntries(leadCanal.filas.map(f => [f.d[0], f.m[1]]));
for (const f of canal.filas.sort((a, b) => b.m[0] - a.m[0])) {
  console.log(`  ${f.d[0].padEnd(16)} ${String(f.m[0]).padStart(4)} visitas · ${String(f.m[1]).padStart(4)} personas · rebote ${Math.round(100 * f.m[2])} % · contactaron ${lc[f.d[0]] || 0} personas`);
  if (f.d[0] === 'Direct' && f.m[2] > 0.8 && f.m[0] >= 30) AVISO(`Las visitas directas (${f.m[0]}) rebotan ${Math.round(100 * f.m[2])} %: muchas parecen robots o vistas de prueba. No sumarlas como clientes; reportar aparte las de Google.`);
}
console.log(`  TOTAL ${canal.total[0]} visitas · ${canal.total[1]} personas`);
const vals = Object.values(todas).sort((a, b) => a - b); const mediana = vals[Math.floor(vals.length / 2)] || 0;
const dRebote = await GA(['date'], ['sessions', 'bounceRate']);
const picos = dRebote.filas.filter(f => f.m[0] > 2 * mediana && f.m[1] > 0.75);
if (picos.length) AVISO(`Día(s) con un pico de visitas que se van sin hacer nada (posibles robots): ${picos.map(f => `${f.d[0].slice(4, 6)}-${f.d[0].slice(6)} ${f.m[0]} visitas, rebote ${Math.round(100 * f.m[1])} %`).join(', ')} (lo normal es ~${mediana}/día).`);
const host = await ga.properties.runReport({ property: PROP, requestBody: { dateRanges: [{ startDate: INI, endDate: FIN }], dimensions: [{ name: 'hostName' }], metrics: [{ name: 'sessions' }] } });
const otros = (host.data.rows || []).filter(x => x.dimensionValues[0].value !== DOMINIO && +x.metricValues[0].value >= 5);
if (otros.length) AVISO('Visitas contadas en otro dominio (revisar redirección): ' + otros.map(x => x.dimensionValues[0].value + ' ' + x.metricValues[0].value).join(', '));

// 3. Contactos: personas únicas, por botón, Culiacán vs fuera, repetidos
console.log('\n3. Contactos (toques a WhatsApp / llamar — NO son mensajes recibidos)');
const lTot = await GA([], ['eventCount', 'totalUsers'], LEAD);
const lMet = await GA(['customEvent:metodo'], ['eventCount', 'totalUsers'], LEAD);
for (const f of lMet.filas) console.log(`  ${f.d[0].padEnd(10)} ${f.m[0]} toques · ${f.m[1]} personas`);
console.log(`  TOTAL ${lTot.total[0]} toques · ${lTot.total[1]} personas distintas`);
const lCiu = await GA(['city', 'region'], ['eventCount', 'totalUsers'], LEAD);
const loc = lCiu.filas.filter(f => f.d[0] === CIUDAD).reduce((s, f) => s + f.m[1], 0);
const sin = lCiu.filas.filter(f => f.d[0] !== CIUDAD && f.d[1] === 'Sinaloa').reduce((s, f) => s + f.m[1], 0);
const fuera = lCiu.filas.filter(f => f.d[1] !== 'Sinaloa').reduce((s, f) => s + f.m[1], 0);
console.log(`  De Culiacán: ${loc} personas · resto de Sinaloa: ${sin} · fuera de Sinaloa: ${fuera}`);
if (fuera > loc) AVISO(`Contactan más personas de fuera de Sinaloa (${fuera}) que de Culiacán (${loc}): hay páginas trayendo gente que no es cliente. Ver punto 5.`);
for (const f of lCiu.filas.filter(f => f.m[1] && f.m[0] / f.m[1] >= 5)) AVISO(`${f.d[0]}: ${f.m[1]} persona(s) tocaron ${f.m[0]} veces (repetidos; contar personas, no toques).`);
const lAnt = await GA([], ['eventCount', 'totalUsers'], LEAD, INI_ANT, FIN_ANT);
const cambioL = pct(lTot.total[1] - lAnt.total[1], lAnt.total[1]);
console.log(`  Periodo anterior (${INI_ANT} a ${FIN_ANT}): ${lAnt.total[1]} personas → ${cambioL >= 0 ? '+' : ''}${cambioL} %`);
if (lAnt.total[1] >= 10 && cambioL <= -25 && !ciegos.length) ALERTA(`Los contactos bajaron ${cambioL} % contra el periodo anterior.`);

// 4. Botones que dejaron de contar / tendencia de Google
console.log('\n4. Últimos 7 días vs 7 anteriores');
const s7 = await GA([], ['sessions'], [], haceDias(6), FIN), l7 = await GA([], ['eventCount'], LEAD, haceDias(6), FIN);
console.log(`  GA4 últimos 7 días: ${s7.total[0]} visitas, ${l7.total[0]} toques a botones`);
if (s7.total[0] >= 50 && !l7.total[0]) ALERTA('Hay visitas pero CERO toques a WhatsApp/llamar en 7 días: los botones pudieron dejar de contar (revisar Tag Manager y el sitio en el celular).');
const g = await GSC(['date'], haceDias(16), FIN);
const ord = g.sort((a, b) => a.keys[0].localeCompare(b.keys[0])); const u = ord.slice(-7), p = ord.slice(-14, -7);
const sum = (a, k) => a.reduce((s, x) => s + x[k], 0);
if (u.length === 7 && p.length === 7) {
  const cc = pct(sum(u, 'clicks') - sum(p, 'clicks'), sum(p, 'clicks')), ci = pct(sum(u, 'impressions') - sum(p, 'impressions'), sum(p, 'impressions'));
  console.log(`  Google (${u[0].keys[0].slice(5)} a ${u[6].keys[0].slice(5)}): ${sum(u, 'clicks')} clics (${cc >= 0 ? '+' : ''}${cc} %), ${sum(u, 'impressions')} apariciones (${ci >= 0 ? '+' : ''}${ci} %)`);
  if (cc <= -25 || ci <= -25) ALERTA(`Google bajó fuerte la última semana (clics ${cc} %, apariciones ${ci} %). Revisar qué búsquedas y páginas cayeron antes de tocar nada.`);
}

// 5. Páginas: dónde entran y si contactan
console.log('\n5. Páginas de entrada desde Google (visitas → personas que contactan)');
const pv = await GA(['landingPage'], ['sessions'], [F('sessionDefaultChannelGroup', 'Organic Search')]);
const pl = await GA(['landingPage'], ['totalUsers'], [...LEAD, F('sessionDefaultChannelGroup', 'Organic Search')]);
const plm = Object.fromEntries(pl.filas.map(f => [f.d[0], f.m[0]]));
const top = pv.filas.sort((a, b) => b.m[0] - a.m[0]);
for (const f of top.slice(0, 12)) console.log(`  ${String(f.m[0]).padStart(4)} visitas → ${plm[f.d[0]] || 0} contactan  ${f.d[0]}`);
const ceros = top.filter(f => f.m[0] >= 15 && !plm[f.d[0]]);
if (ceros.length) AVISO('Páginas con 15+ visitas de Google y nadie contactó: ' + ceros.map(f => `${f.d[0]} (${f.m[0]})`).join(', ') + '. Revisar si la gente es de otra ciudad o si el botón no se ve.');

// 6. Qué botón funciona
console.log('\n6. Desde qué botón contactan');
const ub = await GA(['customEvent:ubicacion'], ['eventCount', 'totalUsers'], LEAD);
for (const f of ub.filas.sort((a, b) => b.m[1] - a.m[1]).slice(0, 8)) console.log(`  ${f.d[0].padEnd(28)} ${f.m[1]} personas`);

// 7. Cuándo contactan (para contestar rápido)
console.log('\n7. Días y horas con más contactos');
const dh = await GA(['dayOfWeekName'], ['totalUsers'], LEAD), hh = await GA(['hour'], ['totalUsers'], LEAD);
const DS = { Monday: 'lunes', Tuesday: 'martes', Wednesday: 'miércoles', Thursday: 'jueves', Friday: 'viernes', Saturday: 'sábado', Sunday: 'domingo' };
console.log('  Días: ' + dh.filas.sort((a, b) => b.m[0] - a.m[0]).slice(0, 3).map(f => `${DS[f.d[0]] || f.d[0]} ${f.m[0]}`).join(' · '));
console.log('  Horas: ' + hh.filas.sort((a, b) => b.m[0] - a.m[0]).slice(0, 4).map(f => `${f.d[0]}:00 ${f.m[0]}`).join(' · '));

// 8. Velocidad real en celulares de la gente
console.log('\n8. Velocidad real (web_vital)');
const wv = await GA(['customEvent:metrica', 'customEvent:rating'], ['eventCount'], [F('eventName', 'web_vital')]);
const met = {};
for (const f of wv.filas) { const m = (met[f.d[0]] ||= { t: 0, poor: 0 }); m.t += f.m[0]; if (f.d[1] === 'poor') m.poor += f.m[0]; }
for (const [k, m] of Object.entries(met)) { if (m.t < 20) continue; const pp = pct(m.poor, m.t); console.log(`  ${k.padEnd(5)} ${pp} % lento (de ${m.t})`); if (pp > 25) ALERTA(`${k}: ${pp} % de las visitas la ven lenta.`); }

// 9. Search Console: sitemaps con errores
console.log('\n9. Sitemaps en Search Console');
const sm = (await google.webmasters({ version: 'v3', auth }).sitemaps.list({ siteUrl: sitio.property })).data.sitemap || [];
for (const s of sm) { console.log(`  ${s.path.replace(sitio.baseUrl, '')} · leído ${s.lastDownloaded?.slice(0, 10)} · errores ${s.errors} · avisos ${s.warnings}`); if (+s.errors) ALERTA(`El sitemap ${s.path} tiene ${s.errors} errores.`); }

console.log(`\n=== Resumen: ${alertas.length} alerta(s), ${avisos.length} aviso(s) ===`);
console.log('Falta lo que solo Héctor sabe: preguntarle cuántos WhatsApp y llamadas le LLEGARON de verdad y compararlo con «personas de Culiacán» del punto 3.');
