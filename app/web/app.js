'use strict';
const $ = s => document.querySelector(s);
const esc = t => String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Cada visitante tiene su propio espacio (en la demo); en la versión de escritorio el servidor lo ignora
let espacio = '';
try { espacio = localStorage.getItem('expediente-espacio') || ''; } catch { /* sin almacenamiento */ }
if (!/^[a-f0-9]{32}$/.test(espacio)) {
  espacio = [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');
  try { localStorage.setItem('expediente-espacio', espacio); } catch { /* sin almacenamiento */ }
}
const H = { 'X-Espacio': espacio };

async function api(url, opciones = {}) {
  const res = await fetch(url, { ...opciones, headers: { ...H, ...(opciones.headers || {}) } });
  if (!res.ok) {
    let msg = `Error ${res.status}`;
    try { msg = (await res.json()).detail || msg; } catch { /* sin detalle */ }
    throw new Error(msg);
  }
  return res;
}
const json = async (url, op) => (await api(url, op)).json();

function muestraError(m) { const e = $('#error'); e.textContent = m; e.hidden = !m; if (m) e.scrollIntoView({ behavior: 'smooth', block: 'center' }); }
function cargando(on, txt = 'Leyendo documentos…') { $('#cargando').hidden = !on; $('#cargando-txt').textContent = txt; }

const ESTADO = {
  lista: ['b-ok', 'Lista para exportar'], sin_pagar: ['b-err', 'Pedimento sin pagar'], sin_pedimento: ['b-err', 'Sin pedimento'],
  falta_factura: ['b-warn', 'Falta la factura'], pago_dudoso: ['b-warn', 'Revisar el pago'],
  pagado: ['b-ok', 'Pagado'], dudoso: ['b-warn', 'Pago por revisar'],
};
const badge = k => { const [c, t] = ESTADO[k] || ['b-info', k]; return `<span class="badge ${c}">${esc(t)}</span>`; };
const NIVEL = { error: 'b-err', advertencia: 'b-warn', info: 'b-info' };
const NIVEL_TXT = { error: 'Error', advertencia: 'Revisar', info: 'Nota' };
const PAISES = { USA: 'Estados Unidos', MEX: 'México', ITA: 'Italia', NOR: 'Noruega', GBR: 'Reino Unido', CHN: 'China', DEU: 'Alemania',
  FRA: 'Francia', CAN: 'Canadá', BRA: 'Brasil', ARG: 'Argentina', COL: 'Colombia', VEN: 'Venezuela', ECU: 'Ecuador', PER: 'Perú',
  SAU: 'Arabia Saudita', ARE: 'Emiratos Árabes Unidos', NLD: 'Países Bajos', ESP: 'España', TTO: 'Trinidad y Tobago', SGP: 'Singapur', KOR: 'Corea del Sur' };
const pais = c => (c ? `${c} · ${PAISES[c] || ''}`.replace(/ · $/, '') : '');
const archivoUrl = (id, hoja, descargar) => `/api/documentos/${id}/archivo?espacio=${espacio}${descargar ? '&descargar=true' : ''}${hoja ? `#page=${hoja}` : ''}`;

// ---------------------------------------------------------------- vistas
let vista = 'buscar';
// Solo muestra u oculta secciones; no vuelve a pedir datos (si lo hiciera, se haría un ciclo con pintaTotales)
function pintaVista() {
  const v = vista;
  document.querySelectorAll('.tabs-principal button').forEach(b => b.setAttribute('aria-selected', b.dataset.vista === v));
  ['buscar', 'documentos', 'envio'].forEach(x => { $(`#vista-${x}`).hidden = x !== v || (x === 'buscar' && totales.herramientas === 0 && !hayDocs); });
  $('#inicio').hidden = !(v === 'buscar' && !hayDocs);
}
function irA(v) {
  vista = v;
  pintaVista();
  if (v === 'documentos') cargaDocumentos();
  if (v === 'envio') pintaEnvio();
  muestraError('');
}
document.querySelectorAll('.tabs-principal button').forEach(b => b.addEventListener('click', () => irA(b.dataset.vista)));
document.querySelectorAll('[data-ir]').forEach(b => b.addEventListener('click', () => irA(b.dataset.ir)));

let totales = { herramientas: 0, pedimentos: 0, facturas: 0, estados: {}, paises: [], tipos: [] };
let hayDocs = false;

function pintaTotales(t) {
  totales = t;
  hayDocs = t.pedimentos + t.facturas > 0;
  $('#c-docs').textContent = t.pedimentos + t.facturas;
  const e = t.estados || {};
  const k = [
    ['', t.herramientas, 'Herramientas'],
    ['lista', e.lista || 0, 'Listas para exportar'],
    ['sin_pagar', e.sin_pagar || 0, 'Con pedimento sin pagar'],
    ['sin_pedimento', e.sin_pedimento || 0, 'Sin pedimento'],
    ['falta_factura', (e.falta_factura || 0) + (e.pago_dudoso || 0), 'Falta factura o revisar pago'],
  ];
  $('#kpis').innerHTML = k.map(([f, n, txt]) => `<button type="button" class="kpi" data-estado="${f}"><span class="n">${n}</span><span class="t">${txt}</span></button>`).join('');
  $('#kpis').querySelectorAll('.kpi').forEach(b => b.addEventListener('click', () => { $('#f-estado').value = b.dataset.estado; buscar(); }));
  const opciones = (sel, lista, fmt) => {
    const v = $(sel).value;
    $(sel).innerHTML = '<option value="">Todos</option>' + lista.map(x => `<option value="${esc(x)}">${esc(fmt(x))}</option>`).join('');
    $(sel).value = lista.includes(v) ? v : '';
  };
  opciones('#f-pais', t.paises || [], pais);
  opciones('#f-tipo', t.tipos || [], x => x);
  pintaVista();
}

// ---------------------------------------------------------------- buscar
let resultados = [];
async function buscar() {
  const p = new URLSearchParams({ q: $('#q').value.trim(), pais: $('#f-pais').value, estado: $('#f-estado').value, tipo: $('#f-tipo').value });
  try {
    const r = await json(`/api/buscar?${p}`);
    resultados = r.resultados;
    if (r.totales.herramientas !== totales.herramientas) pintaTotales(r.totales);
    pintaResultados();
  } catch (e) { muestraError(e.message); }
}
let temporizador;
$('#q').addEventListener('input', () => { clearTimeout(temporizador); temporizador = setTimeout(buscar, 250); });
$('#form-buscar').addEventListener('submit', e => { e.preventDefault(); buscar(); });
['#f-pais', '#f-estado', '#f-tipo'].forEach(s => $(s).addEventListener('change', buscar));
$('#ejemplos').querySelectorAll('[data-q]').forEach(b => b.addEventListener('click', () => { $('#q').value = b.dataset.q; buscar(); }));

function filaHerramienta(h, i) {
  const enEnvio = envio.includes(h.clave);
  return `<tr class="abre" tabindex="0" data-clave="${esc(h.clave)}" data-i="${i}">
    <td class="mono nw"><strong>${esc(h.serie)}</strong><br><span class="s">P/N ${esc(h.parte || '—')}</span></td>
    <td>${esc(h.tipo || '')} ${esc(h.medida || '')}<br><span class="s">${esc(h.descripcion)}</span></td>
    <td class="nw">${esc(pais(h.pais_origen) || '—')}</td>
    <td class="mono nw">${esc(h.htc_mx || '—')}${h.nico ? `<br><span class="s">NICO ${esc(h.nico)}</span>` : ''}</td>
    <td class="mono nw">${esc(h.pedimento || '—')}<br><span class="s">Factura ${esc(h.factura || '—')}</span></td>
    <td>${badge(h.estado)}${h.alertas ? `<br><span class="s">${h.alertas} ${h.alertas === 1 ? 'alerta' : 'alertas'}</span>` : ''}</td>
    <td><button type="button" class="btn mini" data-envio="${esc(h.clave)}">${enEnvio ? '✓ En envío' : '+ Envío'}</button></td></tr>`;
}
const CABEZA = '<thead><tr><th>Serie</th><th>Herramienta</th><th>País de origen</th><th>HTC (MX)</th><th>Pedimento / factura</th><th>Estado</th><th></th></tr></thead>';

function enlazaFilas(cont, lista) {
  cont.querySelectorAll('tr.abre').forEach(tr => {
    tr.addEventListener('click', e => { if (!e.target.closest('button')) abreFicha(tr.dataset.clave); });
    tr.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target === tr) abreFicha(tr.dataset.clave); });
  });
  cont.querySelectorAll('[data-envio]').forEach(b => b.addEventListener('click', () => { alternaEnvio(b.dataset.envio); b.textContent = envio.includes(b.dataset.envio) ? '✓ En envío' : '+ Envío'; }));
}

function pintaResultados() {
  const MAX = 300;
  $('#tabla').innerHTML = CABEZA + `<tbody>${resultados.slice(0, MAX).map(filaHerramienta).join('')}</tbody>`;
  enlazaFilas($('#tabla'), resultados);
  $('#vacio').hidden = resultados.length > 0;
  const q = $('#q').value.trim();
  $('#conteo').textContent = `${resultados.length} ${resultados.length === 1 ? 'herramienta' : 'herramientas'}${q ? ` para "${q}"` : ''}`;
  $('#btn-agregar-todas').hidden = resultados.length < 2;
}
$('#btn-agregar-todas').addEventListener('click', () => { resultados.forEach(h => { if (!envio.includes(h.clave)) envio.push(h.clave); }); guardaEnvio(); pintaResultados(); });

// Lista pegada
$('#btn-lista-abre').addEventListener('click', () => { $('#lista-pegar').hidden = false; $('#lista-texto').focus(); });
$('#btn-lista-cierra').addEventListener('click', () => { $('#lista-pegar').hidden = true; $('#res-lista').hidden = true; });
$('#btn-lista').addEventListener('click', async () => {
  try {
    const r = await json('/api/buscar-lista', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ texto: $('#lista-texto').value }) });
    const encontradas = r.resultados.filter(x => x.resultado === 'encontrada');
    const RES = { encontrada: ['b-ok', 'Encontrada'], varias: ['b-warn', 'Varias coinciden'], no_encontrada: ['b-err', 'No está cargada'] };
    $('#res-lista').hidden = false;
    $('#res-lista').innerHTML = `<div class="barra-res"><span>${encontradas.length} de ${r.resultados.length} encontradas</span>
      <button class="btn mini primario" type="button" id="lista-al-envio"${encontradas.length ? '' : ' disabled'}>Agregar las encontradas al envío</button></div>
      <div class="tabla-wrap"><table><thead><tr><th>Buscado</th><th>Resultado</th><th>Serie</th><th>Pedimento</th><th>Estado</th></tr></thead><tbody>
      ${r.resultados.map(x => { const h = x.herramientas[0]; const [c, t] = RES[x.resultado];
        return `<tr${h ? ` class="abre" tabindex="0" data-clave="${esc(h.clave)}"` : ''}><td class="mono">${esc(x.buscado)}</td><td><span class="badge ${c}">${t}</span>${x.resultado === 'varias' ? `<br><span class="s">${x.herramientas.length} posibles: ${x.herramientas.slice(0, 4).map(y => esc(y.serie)).join(', ')}</span>` : ''}</td>
        <td class="mono">${h ? esc(h.serie) : '—'}</td><td class="mono">${h ? esc(h.pedimento || '—') : '—'}</td><td>${h ? badge(h.estado) : ''}</td></tr>`; }).join('')}
      </tbody></table></div>`;
    enlazaFilas($('#res-lista'));
    $('#lista-al-envio').addEventListener('click', () => { encontradas.forEach(x => { const c = x.herramientas[0].clave; if (!envio.includes(c)) envio.push(c); }); guardaEnvio(); pintaResultados(); irA('envio'); });
  } catch (e) { muestraError(e.message); }
});

// ---------------------------------------------------------------- ficha
const dlgFicha = $('#ficha');
const copiar = (valor, etiqueta) => valor ? `<button type="button" class="btn mini" data-copia="${esc(valor)}" aria-label="Copiar ${esc(etiqueta)}">Copiar</button>` : '';

async function abreFicha(clave) {
  try {
    const h = await json(`/api/herramientas/${encodeURIComponent(clave)}`);
    const de = h.datos_envio, b = h.barrena || {}, ped = h.pedimento || h.pedimentos[0], fac = h.factura;
    const enEnvio = envio.includes(h.clave);
    $('#ficha-sub').textContent = `${h.pedimentos.length} pedimento(s) · ${h.facturas.length} factura(s)`;
    $('#ficha-cuerpo').innerHTML = `
      <div class="ficha-cab"><div><p class="kicker">${esc(b.tipo || 'Herramienta')} ${esc(b.medida_texto || '')}</p>
        <h3 id="ficha-titulo" class="mono">${esc(h.serie)}</h3><p class="sub">P/N ${esc(h.parte || '—')} · ${esc(h.descripcion)}</p></div>
        <div>${badge(h.estado)}<div class="botones"><button class="btn ${enEnvio ? '' : 'primario'}" type="button" id="ficha-envio">${enEnvio ? '✓ Está en el envío' : '+ Agregar al envío'}</button></div></div></div>
      <div class="sec"><h4>Para el sistema de envíos</h4><div class="envio-datos">
        <div class="dato-copiar"><span class="et">País de origen</span><span class="v">${esc(pais(de.pais_origen) || '—')} ${copiar(de.pais_origen, 'país de origen')}</span><span class="f">Fuente: ${esc(de.pais_origen_fuente || '—')}</span></div>
        <div class="dato-copiar"><span class="et">HTC México (fracción arancelaria)</span><span class="v mono">${esc(de.htc_mx || '—')}${de.nico ? `<small>&nbsp;NICO ${esc(de.nico)}</small>` : ''} ${copiar(de.htc_mx, 'HTC')}</span><span class="f">Del pedimento${de.nico ? ` · completo: ${esc(de.htc_mx)}.${esc(de.nico)}` : ''}</span></div>
        <div class="dato-copiar"><span class="et">HTS en la factura</span><span class="v mono">${esc(de.hts_factura || '—')} ${copiar(de.hts_factura, 'HTS')}</span><span class="f">Código del país que factura (puede ser distinto al mexicano)</span></div>
      </div></div>
      ${h.revisiones.length ? `<div class="sec"><h4>Qué revisar</h4><ul class="revisiones">${h.revisiones.map(r => `<li><span class="badge ${NIVEL[r.nivel]}">${NIVEL_TXT[r.nivel]}</span><span>${esc(r.texto)}</span></li>`).join('')}</ul></div>` : ''}
      <div class="sec"><h4>Documentos</h4><div class="docs-2">
        ${ped ? `<div class="doc"><h5>Pedimento ${esc(ped.numero)}</h5>${badge(ped.estado_pago)}
          <dl class="kv"><dt>Hoja y partida</dt><dd>Hoja ${ped.hoja}, partida ${ped.sec}</dd><dt>Fecha de pago</dt><dd>${esc(ped.fecha_pago || '—')}</dd>
          <dt>Clave</dt><dd>${esc(ped.clave)}</dd><dt>Factura que cita</dt><dd class="mono">${esc(ped.factura || '—')}</dd></dl>
          <div class="botones"><a class="btn mini" href="${archivoUrl(ped.doc_id, ped.hoja)}" target="_blank" rel="noopener">Abrir en la hoja ${ped.hoja}</a>
          <button class="btn mini" type="button" data-explica="${ped.doc_id}" data-partida="${ped.sec}">Ver explicado</button>
          <a class="btn mini" href="${archivoUrl(ped.doc_id, 0, true)}">Descargar</a>
          ${ped.ocr ? `<a class="btn mini" href="/api/documentos/${ped.doc_id}/pdf-con-texto?espacio=${espacio}">PDF con texto</a>` : ''}</div></div>`
        : '<div class="doc"><h5>Pedimento</h5><p class="sub">No hay pedimento cargado con esta serie.</p></div>'}
        ${fac ? `<div class="doc"><h5>Factura ${esc(fac.numero)}</h5>
          <dl class="kv"><dt>Fecha</dt><dd>${esc(fac.fecha || '—')}</dd><dt>Renglón</dt><dd>${fac.renglon} (hoja ${fac.hoja})</dd>
          <dt>País de origen</dt><dd>${esc(pais(fac.pais_origen) || '—')}</dd>
          ${fac.ruta ? `<dt>Ruta (prefijo)</dt><dd>${esc(fac.ruta.prefijo)}: de ${esc(pais(fac.ruta.desde))} a ${esc(pais(fac.ruta.hacia))}</dd>` : ''}</dl>
          <div class="botones"><a class="btn mini" href="${archivoUrl(fac.doc_id, fac.hoja)}" target="_blank" rel="noopener">Abrir</a>
          <a class="btn mini" href="${archivoUrl(fac.doc_id, 0, true)}">Descargar</a>
          ${fac.ocr ? `<a class="btn mini" href="/api/documentos/${fac.doc_id}/pdf-con-texto?espacio=${espacio}">PDF con texto</a>` : ''}</div></div>`
        : '<div class="doc"><h5>Factura</h5><p class="sub">No hay factura cargada para esta herramienta.</p></div>'}
      </div></div>
      ${(b.modelo || b.iadc) ? `<div class="sec"><h4>La barrena</h4><dl class="kv">
        ${b.medida_texto ? `<dt>Diámetro</dt><dd>${esc(b.medida_texto)}</dd>` : ''}
        ${b.modelo ? `<dt>Modelo ${esc(b.modelo.codigo)}</dt><dd>${esc(b.modelo.explicacion)}</dd>` : ''}
        ${b.iadc ? `<dt>IADC ${esc(b.iadc.codigo)}</dt><dd>${esc(b.iadc.explicacion)}</dd>` : ''}</dl></div>` : ''}
      ${(h.pedimentos.length + h.facturas.length) > 2 ? `<div class="sec"><h4>Todas sus apariciones</h4><div class="tabla-wrap"><table>
        <thead><tr><th>Documento</th><th>Número</th><th>Hoja</th><th>Estado</th></tr></thead><tbody>
        ${h.pedimentos.map(p => `<tr><td>Pedimento</td><td class="mono">${esc(p.numero)}</td><td>${p.hoja} · partida ${p.sec}</td><td>${badge(p.estado_pago)}</td></tr>`).join('')}
        ${h.facturas.map(f => `<tr><td>Factura</td><td class="mono">${esc(f.numero)}</td><td>${f.hoja} · renglón ${f.renglon}</td><td></td></tr>`).join('')}
        </tbody></table></div></div>` : ''}`;
    $('#ficha-envio').addEventListener('click', e => { alternaEnvio(h.clave); e.target.textContent = envio.includes(h.clave) ? '✓ Está en el envío' : '+ Agregar al envío'; e.target.classList.toggle('primario', !envio.includes(h.clave)); pintaResultados(); });
    enlazaCopiar($('#ficha-cuerpo'));
    $('#ficha-cuerpo').querySelectorAll('[data-explica]').forEach(x => x.addEventListener('click', () => abreExplicado(x.dataset.explica, Number(x.dataset.partida))));
    if (!dlgFicha.open) dlgFicha.showModal();
    $('#ficha-cuerpo').scrollTop = 0;
  } catch (e) { muestraError(e.message); }
}

function enlazaCopiar(cont) {
  cont.querySelectorAll('[data-copia]').forEach(b => b.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(b.dataset.copia); b.textContent = 'Copiado'; setTimeout(() => { b.textContent = 'Copiar'; }, 1500); } catch { /* sin permiso */ }
  }));
}
document.querySelectorAll('[data-cierra]').forEach(b => b.addEventListener('click', () => b.closest('dialog').close()));
document.querySelectorAll('dialog').forEach(d => d.addEventListener('click', e => { if (e.target === d) d.close(); }));

// ---------------------------------------------------------------- pedimento explicado
async function abreExplicado(id, partida) {
  try {
    const p = await json(`/api/pedimentos/${id}/explicado`);
    const fila = c => `<tr><td><strong>${esc(c.campo)}</strong><div class="que">${esc(c.que_es)}</div></td><td class="mono">${esc(c.valor) || '—'}</td><td>${esc(c.significa)}</td></tr>`;
    const din = v => (v == null ? '' : `$${Number(v).toLocaleString('es-MX')}`);
    $('#exp-cuerpo').innerHTML = `
      <div class="ficha-cab"><div><p class="kicker">Pedimento ${p.ocr ? '· escaneado, leído con OCR' : ''}</p><h3 id="exp-titulo" class="mono">${esc(p.numero || '(sin número)')}</h3>
        <p class="sub">${esc(p.archivo)} · ${p.paginas} ${p.paginas === 1 ? 'hoja' : 'hojas'} · ${p.partidas.length} partidas</p></div>
        <div>${badge(p.estado_pago)}<div class="botones"><a class="btn mini" href="${archivoUrl(p.doc_id)}" target="_blank" rel="noopener">Abrir original</a></div></div></div>
      ${p.faltantes.length ? `<p class="sub" style="margin-top:10px">No se pudo leer: ${esc(p.faltantes.join(', '))}. Revísalo en el original.</p>` : ''}
      <div class="sec"><h4>Datos generales</h4><div class="tabla-wrap"><table><thead><tr><th>Dato</th><th>Valor</th><th>Qué significa</th></tr></thead><tbody>${p.encabezado.map(fila).join('')}</tbody></table></div></div>
      ${p.liquidacion.length ? `<div class="sec"><h4>Cuadro de liquidación (impuestos)</h4><div class="tabla-wrap"><table><thead><tr><th>Concepto</th><th>Forma de pago</th><th>Importe</th></tr></thead><tbody>
        ${p.liquidacion.map(l => `<tr><td><strong>${esc(l.concepto)}</strong> · ${esc(l.nombre)}</td><td>${esc(l.fp)} · ${esc(l.forma_pago)}</td><td class="nw">${din(l.importe)}</td></tr>`).join('')}
        <tr><td><strong>Total</strong></td><td>Pagado en efectivo: ${din(p.total_efectivo)}</td><td class="nw"><strong>${din(p.total)}</strong></td></tr></tbody></table></div></div>` : ''}
      ${p.facturas.length ? `<div class="sec"><h4>Facturas que ampara</h4><div class="tabla-wrap"><table><thead><tr><th>Factura</th><th>Fecha</th><th>Incoterm</th><th>Moneda</th><th>Valor en dólares</th></tr></thead><tbody>
        ${p.facturas.map(f => `<tr><td class="mono">${esc(f.numero)}</td><td>${esc(f.fecha)}</td><td><strong>${esc(f.incoterm)}</strong><div class="que">${esc(f.incoterm_significa)}</div></td><td>${esc(f.moneda)}</td><td class="nw">$${Number(f.valor_dolares || 0).toLocaleString('es-MX', { minimumFractionDigits: 2 })}</td></tr>`).join('')}</tbody></table></div></div>` : ''}
      <div class="sec"><h4>Partidas (cada herramienta)</h4>
        ${p.partidas.map(pa => `<details class="partida" id="partida-${pa.sec}"${pa.sec === partida ? ' open' : ''}><summary>Partida ${pa.sec} · <span class="mono">${esc(pa.serie || 'sin serie')}</span> · ${esc(pa.descripcion)} <span class="s">(hoja ${pa.hoja})</span></summary><div>
          <dl class="kv"><dt>Serie</dt><dd class="mono">${esc(pa.serie || '—')}</dd><dt>Número de parte</dt><dd class="mono">${esc(pa.parte || '—')}</dd><dt>Factura</dt><dd class="mono">${esc(pa.factura || '—')}</dd>
          ${pa.barrena && pa.barrena.modelo ? `<dt>Modelo ${esc(pa.barrena.modelo.codigo)}</dt><dd>${esc(pa.barrena.modelo.explicacion)}</dd>` : ''}
          ${pa.barrena && pa.barrena.iadc ? `<dt>IADC ${esc(pa.barrena.iadc.codigo)}</dt><dd>${esc(pa.barrena.iadc.explicacion)}</dd>` : ''}</dl>
          <div class="tabla-wrap" style="margin-top:8px"><table><thead><tr><th>Dato</th><th>Valor</th><th>Qué significa</th></tr></thead><tbody>${pa.campos.map(fila).join('')}
          ${pa.contribuciones.map(c => `<tr><td><strong>${esc(c.concepto)}</strong> · ${esc(c.nombre)}</td><td class="mono">Tasa ${c.tasa}% · F.P. ${esc(c.fp)}</td><td>${din(c.importe)} ${c.forma_pago ? `· ${esc(c.forma_pago)}` : ''}</td></tr>`).join('')}</tbody></table></div>
        </div></details>`).join('')}
      </div>`;
    const dlg = $('#explicado');
    if (!dlg.open) dlg.showModal();
    const objetivo = partida && $(`#partida-${partida}`);
    if (objetivo) setTimeout(() => objetivo.scrollIntoView({ block: 'start' }), 50); else $('#exp-cuerpo').scrollTop = 0;
  } catch (e) { muestraError(e.message); }
}

// ---------------------------------------------------------------- documentos
async function subir(archivos) {
  const lista = [...archivos];
  if (!lista.length) return;
  irA('documentos');
  $('#progreso').innerHTML = lista.map((a, i) => `<li id="p-${i}"><span class="badge b-info">En espera</span> ${esc(a.name)}</li>`).join('');
  cargando(true);
  // De uno en uno, para mostrar el avance (los escaneados tardan más por el OCR)
  for (const [i, a] of lista.entries()) {
    $(`#p-${i}`).innerHTML = `<span class="badge b-info">Leyendo…</span> ${esc(a.name)}`;
    cargando(true, `Leyendo ${i + 1} de ${lista.length}: ${a.name}`);
    const fd = new FormData();
    fd.append('archivos', a);
    try {
      const r = await json('/api/documentos', { method: 'POST', body: fd });
      $(`#p-${i}`).innerHTML = r.resultados.map(x => `<span class="badge ${x.estado === 'ok' ? 'b-ok' : x.estado === 'repetido' ? 'b-info' : 'b-err'}">${x.estado === 'ok' ? (x.ocr_paginas ? 'Leído con OCR' : 'Leído') : x.estado === 'repetido' ? 'Ya estaba' : 'Error'}</span> ${esc(x.archivo)} <span class="s">${esc(x.mensaje || '')}</span>`).join('<br>') || `${esc(a.name)}: sin documentos válidos`;
      pintaTotales(r.totales);
    } catch (e) { $(`#p-${i}`).innerHTML = `<span class="badge b-err">Error</span> ${esc(a.name)} <span class="s">${esc(e.message)}</span>`; }
  }
  cargando(false);
  cargaDocumentos();
  buscar();
}
const zona = $('#zona');
zona.addEventListener('click', () => $('#archivos').click());
zona.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('#archivos').click(); } });
$('#archivos').addEventListener('change', e => { subir(e.target.files); e.target.value = ''; });
['dragenter', 'dragover'].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.add('sobre'); }));
['dragleave', 'drop'].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.remove('sobre'); }));
zona.addEventListener('drop', e => subir(e.dataTransfer.files));
document.addEventListener('dragover', e => e.preventDefault());
document.addEventListener('drop', e => { if (!zona.contains(e.target)) { e.preventDefault(); if (e.dataTransfer.files.length) subir(e.dataTransfer.files); } });

async function cargaEjemplo() {
  cargando(true, 'Cargando pedimentos y facturas de ejemplo…');
  try {
    const r = await json('/api/ejemplo', { method: 'POST' });
    pintaTotales(r.totales);
    irA('buscar');
    $('#q').value = '';
    await buscar();
  } catch (e) { muestraError(e.message); } finally { cargando(false); }
}
$('#btn-ejemplo').addEventListener('click', cargaEjemplo);
$('#btn-ejemplo-2').addEventListener('click', cargaEjemplo);

async function cargaDocumentos() {
  try {
    const r = await json('/api/documentos');
    pintaTotales(r.totales);
    $('#tabla-ped').innerHTML = `<thead><tr><th>Pedimento</th><th>Pago</th><th>Partidas</th><th>Facturas que ampara</th><th>Archivo</th><th></th></tr></thead><tbody>${
      r.pedimentos.map(p => `<tr><td class="mono nw"><strong>${esc(p.numero || '(sin número)')}</strong><br><span class="s">Clave ${esc(p.clave)} · entrada ${esc(p.fecha_entrada || '—')}</span></td>
        <td>${badge(p.estado_pago)}<br><span class="s">${p.estado_pago === 'pagado' ? 'pagado el ' + esc(p.fecha_pago) : esc((p.motivos || [])[0] || 'sin fecha de pago')}</span>${(p.motivos || []).length > 1 && p.estado_pago !== 'pagado' ? `<br><span class="s" title="${esc(p.motivos.slice(1).join(' '))}">y ${p.motivos.length - 1} motivo${p.motivos.length > 2 ? 's' : ''} más</span>` : ''}</td><td>${p.partidas}</td>
        <td>${p.facturas.map(f => `<span class="badge ${f.cargada ? 'b-ok' : 'b-err'}" title="${f.cargada ? 'Cargada' : 'Falta cargarla'}">${esc(f.numero)}</span>`).join(' ') || '—'}</td>
        <td>${esc(p.archivo)}<br><span class="s">${p.paginas} ${p.paginas === 1 ? 'hoja' : 'hojas'}${p.ocr ? ' · escaneado' : ''}</span></td>
        <td class="nw"><button class="btn mini" type="button" data-explica="${p.doc_id}">Explicado</button> <a class="btn mini" href="${archivoUrl(p.doc_id)}" target="_blank" rel="noopener">Abrir</a>
          ${p.ocr ? `<a class="btn mini" href="/api/documentos/${p.doc_id}/pdf-con-texto?espacio=${espacio}">PDF con texto</a>` : ''} <button class="btn mini peligro" type="button" data-borra="${p.doc_id}">Borrar</button></td></tr>`).join('')
      || '<tr><td colspan="6" class="s">Todavía no hay pedimentos.</td></tr>'}</tbody>`;
    const otros = r.documentos.filter(d => d.tipo !== 'pedimento');
    $('#tabla-fac').innerHTML = `<thead><tr><th>Documento</th><th>Tipo</th><th>Herramientas</th><th>Archivo</th><th></th></tr></thead><tbody>${
      otros.map(d => `<tr><td class="mono nw"><strong>${esc(d.numero || '—')}</strong></td><td>${d.tipo === 'factura' ? 'Factura' : '<span class="badge b-warn">No reconocido</span>'}</td><td>${d.elementos}</td>
        <td>${esc(d.nombre)}<br><span class="s">${d.paginas} ${d.paginas === 1 ? 'hoja' : 'hojas'}${d.ocr_paginas ? ' · leído con OCR' : ''}</span></td>
        <td class="nw"><a class="btn mini" href="${archivoUrl(d.id)}" target="_blank" rel="noopener">Abrir</a>
        ${d.ocr_paginas ? `<a class="btn mini" href="/api/documentos/${d.id}/pdf-con-texto?espacio=${espacio}">PDF con texto</a>` : ''} <button class="btn mini peligro" type="button" data-borra="${d.id}">Borrar</button></td></tr>`).join('')
      || '<tr><td colspan="5" class="s">Todavía no hay facturas.</td></tr>'}</tbody>`;
    document.querySelectorAll('#vista-documentos [data-explica]').forEach(b => b.addEventListener('click', () => abreExplicado(b.dataset.explica)));
    document.querySelectorAll('#vista-documentos [data-borra]').forEach(b => b.addEventListener('click', async () => {
      if (!window.confirm('¿Borrar este documento?')) return;
      try { await api(`/api/documentos/${b.dataset.borra}`, { method: 'DELETE' }); cargaDocumentos(); buscar(); } catch (e) { muestraError(e.message); }
    }));
  } catch (e) { muestraError(e.message); }
}
$('#btn-borrar-todo').addEventListener('click', async () => {
  if (!window.confirm('¿Borrar TODOS tus documentos? No se puede deshacer.')) return;
  try { await api('/api/documentos', { method: 'DELETE' }); envio = []; guardaEnvio(); $('#progreso').innerHTML = ''; await cargaDocumentos(); buscar(); } catch (e) { muestraError(e.message); }
});

// ---------------------------------------------------------------- mi envío
let envio = [];
try { envio = JSON.parse(localStorage.getItem(`envio-${espacio}`) || '[]'); } catch { envio = []; }
const fotos = {};      // clave → File[]
let otros = [];        // File[]
const DOCS_BASE = ['Pedimento pagado', 'Factura', 'Fotos de la herramienta'];
const DOCS_PAIS_INICIAL = { VEN: ['TCC (permiso del cliente o proveedor)'] };
let docsPais = DOCS_PAIS_INICIAL;
try { docsPais = JSON.parse(localStorage.getItem('docs-por-pais') || 'null') || DOCS_PAIS_INICIAL; } catch { /* valores iniciales */ }
let marcados = {};

function guardaEnvio() {
  try { localStorage.setItem(`envio-${espacio}`, JSON.stringify(envio)); } catch { /* sin almacenamiento */ }
  $('#c-envio').textContent = envio.length;
}
function alternaEnvio(clave) {
  envio = envio.includes(clave) ? envio.filter(c => c !== clave) : [...envio, clave];
  guardaEnvio();
}

$('#e-pais').innerHTML = '<option value="">Elige el país destino</option>' + Object.entries(PAISES).filter(([c]) => c !== 'MEX')
  .sort((a, b) => a[1].localeCompare(b[1], 'es')).map(([c, n]) => `<option value="${c}">${n}</option>`).join('');
$('#e-pais').addEventListener('change', pintaChecklist);

function pintaChecklist() {
  const p = $('#e-pais').value;
  const extra = docsPais[p] || [];
  const herramientas = envioDatos;
  const listas = herramientas.filter(h => h.estado === 'lista').length;
  const conFactura = herramientas.filter(h => h.factura).length;
  const conFotos = herramientas.filter(h => (fotos[h.clave] || []).length).length;
  const n = herramientas.length;
  const fila = (ok, txt, detalle) => `<div class="item"><span class="badge ${ok ? 'b-ok' : 'b-warn'}">${ok ? 'Completo' : 'Falta'}</span> ${esc(txt)} <span class="s">${esc(detalle)}</span></div>`;
  $('#checklist').innerHTML = `<h4>Documentos del envío${p ? ` a ${esc(PAISES[p])}` : ''}</h4>
    ${fila(n && listas === n, DOCS_BASE[0], `${listas} de ${n} herramientas con pedimento pagado`)}
    ${fila(n && conFactura === n, DOCS_BASE[1], `${conFactura} de ${n} con factura`)}
    ${fila(n && conFotos === n, DOCS_BASE[2], `${conFotos} de ${n} con fotos`)}
    ${extra.map((d, i) => `<div class="item"><label><input type="checkbox" data-marca="${esc(d)}"${marcados[d] ? ' checked' : ''}> ${esc(d)}</label>
      <span class="s">(adjúntalo abajo en "otros documentos")</span> <button type="button" class="enlace" data-quita="${i}">quitar</button></div>`).join('')}
    ${p ? `<div class="agregar"><input type="text" id="nuevo-doc" placeholder="Agregar un documento que pide ${esc(PAISES[p])}"><button class="btn mini" type="button" id="btn-nuevo-doc">Agregar</button></div>
      <span class="s">La lista de documentos por país la defines tú y se guarda en este navegador.</span>` : '<span class="s">Elige el país destino para ver los documentos que pide.</span>'}`;
  $('#checklist').querySelectorAll('[data-marca]').forEach(c => c.addEventListener('change', () => { marcados[c.dataset.marca] = c.checked; }));
  $('#checklist').querySelectorAll('[data-quita]').forEach(b => b.addEventListener('click', () => { docsPais[p] = extra.filter((_, i) => i !== Number(b.dataset.quita)); guardaDocsPais(); pintaChecklist(); }));
  const nuevo = $('#btn-nuevo-doc');
  if (nuevo) nuevo.addEventListener('click', () => { const v = $('#nuevo-doc').value.trim(); if (!v) return; docsPais[p] = [...extra, v]; guardaDocsPais(); pintaChecklist(); });
}
function guardaDocsPais() { try { localStorage.setItem('docs-por-pais', JSON.stringify(docsPais)); } catch { /* sin almacenamiento */ } }

let envioDatos = [];
async function pintaEnvio() {
  guardaEnvio();
  envioDatos = [];
  for (const c of envio) {
    try { const h = await json(`/api/herramientas/${encodeURIComponent(c)}`); envioDatos.push(h.resumen); } catch { /* ya no está cargada */ }
  }
  $('#envio-vacio').hidden = envioDatos.length > 0;
  $('#tabla-envio').innerHTML = envioDatos.length ? `<thead><tr><th>Serie</th><th>Herramienta</th><th>País de origen</th><th>HTC</th><th>Pedimento / factura</th><th>Estado</th><th>Fotos</th><th></th></tr></thead><tbody>${
    envioDatos.map(h => `<tr class="abre" tabindex="0" data-clave="${esc(h.clave)}"><td class="mono nw"><strong>${esc(h.serie)}</strong><br><span class="s">P/N ${esc(h.parte)}</span></td>
      <td>${esc(h.tipo)} ${esc(h.medida)}<br><span class="s">${esc(h.modelo)} ${esc(h.iadc)}</span></td><td class="nw">${esc(pais(h.pais_origen) || '—')}</td>
      <td class="mono nw">${esc(h.htc_mx || '—')}</td><td class="mono nw">${esc(h.pedimento || '—')}<br><span class="s">${esc(h.factura || 'sin factura')}</span></td><td>${badge(h.estado)}</td>
      <td class="fotos-celda"><input type="file" accept="image/*" multiple data-fotos="${esc(h.clave)}" aria-label="Fotos de ${esc(h.serie)}"><br><span class="s">${(fotos[h.clave] || []).length} foto(s)</span></td>
      <td><button class="btn mini" type="button" data-quitar="${esc(h.clave)}">Quitar</button></td></tr>`).join('')}</tbody>` : '';
  $('#tabla-envio').querySelectorAll('tr.abre').forEach(tr => tr.addEventListener('click', e => { if (!e.target.closest('button, input')) abreFicha(tr.dataset.clave); }));
  $('#tabla-envio').querySelectorAll('[data-quitar]').forEach(b => b.addEventListener('click', () => { alternaEnvio(b.dataset.quitar); pintaEnvio(); }));
  $('#tabla-envio').querySelectorAll('[data-fotos]').forEach(inp => inp.addEventListener('change', () => { fotos[inp.dataset.fotos] = [...inp.files]; inp.parentElement.querySelector('.s').textContent = `${inp.files.length} foto(s)`; pintaChecklist(); }));
  pintaChecklist();
  ['#btn-excel', '#btn-zip', '#btn-vaciar'].forEach(s => { $(s).disabled = !envioDatos.length; });
}
$('#otros').addEventListener('change', e => { otros = [...otros, ...e.target.files]; e.target.value = ''; pintaOtros(); });
function pintaOtros() {
  $('#lista-otros').innerHTML = otros.map((f, i) => `<li>${esc(f.name)} <button type="button" class="enlace" data-otro="${i}">quitar</button></li>`).join('');
  $('#lista-otros').querySelectorAll('[data-otro]').forEach(b => b.addEventListener('click', () => { otros.splice(Number(b.dataset.otro), 1); pintaOtros(); }));
}
$('#btn-vaciar').addEventListener('click', () => { envio = []; guardaEnvio(); pintaEnvio(); });

function datosEnvio() {
  return { claves: envioDatos.map(h => h.clave), pais_destino: $('#e-pais').value, clave_col: $('#e-clave').value, notas: $('#e-notas').value };
}
async function descarga(res, porDefecto) {
  const cd = res.headers.get('Content-Disposition') || '';
  const m = cd.match(/filename\*=UTF-8''([^;]+)/i);
  const blob = await res.blob();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = m ? decodeURIComponent(m[1]) : porDefecto;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
$('#btn-excel').addEventListener('click', async () => {
  try { await descarga(await api('/api/envio/excel', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(datosEnvio()) }), 'Revision envio.xlsx'); }
  catch (e) { muestraError(e.message); }
});
$('#btn-zip').addEventListener('click', async () => {
  const pendientes = envioDatos.filter(h => h.estado !== 'lista');
  if (pendientes.length && !window.confirm(`${pendientes.length} herramienta(s) no están listas (sin pedimento pagado o sin factura). ¿Descargar el expediente de todos modos?`)) return;
  const fd = new FormData();
  fd.append('envio', JSON.stringify(datosEnvio()));
  Object.entries(fotos).forEach(([clave, lista]) => { if (envio.includes(clave)) lista.forEach(f => fd.append(`foto:${envioDatos.find(h => h.clave === clave)?.serie || clave}`, f)); });
  otros.forEach(f => fd.append('otro', f));
  cargando(true, 'Armando el expediente…');
  try { await descarga(await api('/api/envio/expediente', { method: 'POST', body: fd }), 'Expediente.zip'); }
  catch (e) { muestraError(e.message); } finally { cargando(false); }
});

// ---------------------------------------------------------------- arranque
(async () => {
  guardaEnvio();
  try {
    const cfg = await json('/api/config');
    if (cfg.modo === 'local') {
      $('#kicker').textContent = 'Versión de escritorio · Comercio exterior';
      $('#aviso-modo').innerHTML = 'Versión de escritorio: los documentos se leen y se guardan <strong>en esta computadora</strong>; no se suben a internet.';
    }
    if (!cfg.ocr) $('#aviso-modo').innerHTML += ' <strong>Aviso:</strong> el OCR no está disponible, así que los documentos escaneados no se podrán leer.';
  } catch { /* sigue */ }
  try {
    const r = await json('/api/buscar');
    resultados = r.resultados;
    pintaTotales(r.totales);
    pintaResultados();
  } catch (e) { muestraError(e.message); }
})();
