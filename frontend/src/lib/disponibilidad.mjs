// "Disponible en la tienda" (campo `activo` del producto) y logística por
// proveedor en el panel. Funciones puras: las usan las pantallas del panel y
// los tests (src/lib/disponibilidad.test.mjs).

export const PLAZOS_ENTREGA = [
  { valor: "inmediato", texto: "Entrega inmediata" },
  { valor: "mismo_dia", texto: "Mismo día" },
  { valor: "dia_siguiente", texto: "Día siguiente" },
];

// Override por producto ("" = el de su proveedor).
export const PLAZOS_PRODUCTO = [
  { valor: "", texto: "El del proveedor" },
  { valor: "inmediato", texto: "En Tandil: entrega inmediata" },
  { valor: "dia_siguiente", texto: "Llega al día siguiente" },
  { valor: "mismo_dia", texto: "Llega el mismo día" },
];

export function textoPlazo(valor) {
  return PLAZOS_ENTREGA.find((p) => p.valor === valor)?.texto || "—";
}

export function estaEnTienda(producto) {
  return producto?.activo !== false;
}

export const ACCIONES_TIENDA = {
  agregar: { accion: "mostrar", titulo: "Agregar a la tienda", verbo: "agregar a la tienda", hecho: "Se agregaron", hechoUno: "Se agregó" },
  sacar: { accion: "ocultar", titulo: "Sacar de la tienda", verbo: "sacar de la tienda", hecho: "Se sacaron", hechoUno: "Se sacó" },
};

const MOTIVO_POR_DEFECTO = {
  agregar: "Agregar a la tienda (panel de productos)",
  sacar: "Sacar de la tienda (panel de productos)",
};

// ¿Hay algún filtro que acote los productos? (sin filtro no se permite el masivo).
export function hayFiltroTienda(filtros = {}, codigos = []) {
  if (Array.isArray(codigos) && codigos.length) return true;
  return ["buscar", "categoria", "subcategoria", "marca", "proveedor", "venta"].some(
    (c) => String(filtros?.[c] ?? "").trim() !== "",
  ) || Boolean(filtros?.sin_sku);
}

// Cuerpo para POST /productos/estado-masivo. Con selección, sólo los códigos
// elegidos; si no, los filtros de la tabla.
export function cuerpoTienda(filtros = {}, { accion, codigos = [], dryRun = true, motivo = "" } = {}) {
  const definicion = ACCIONES_TIENDA[accion];
  if (!definicion) throw new Error("Acción inválida");
  const cuerpo = { accion: definicion.accion, dry_run: Boolean(dryRun) };
  const elegidos = (Array.isArray(codigos) ? codigos : []).map((c) => String(c).trim()).filter(Boolean);
  if (elegidos.length) {
    cuerpo.codigos = Array.from(new Set(elegidos));
  } else {
    const mapa = { categoria: "categoria", subcategoria: "rubro", marca: "marca", proveedor: "proveedor", buscar: "texto", venta: "venta" };
    for (const [origen, destino] of Object.entries(mapa)) {
      const valor = String(filtros?.[origen] ?? "").trim();
      if (valor) cuerpo[destino] = valor;
    }
    if (filtros?.sin_sku) cuerpo.sin_sku = true;
  }
  if (!dryRun) cuerpo.motivo = String(motivo || "").trim() || MOTIVO_POR_DEFECTO[accion];
  return cuerpo;
}

function cantidad(n) {
  return Number(n || 0).toLocaleString("es-AR");
}

// Texto de confirmación con el conteo de la vista previa.
export function confirmacionTienda(respuesta, accion, { seleccion = 0 } = {}) {
  const definicion = ACCIONES_TIENDA[accion];
  const afectados = Number(respuesta?.afectados || 0);
  const ya = Number(respuesta?.ya_estaban || 0);
  const origen = seleccion ? `de los ${cantidad(seleccion)} seleccionados` : "con los filtros actuales";
  if (!afectados) {
    return { puede: false, texto: `No hay productos para ${definicion.verbo} ${origen}${ya ? ` (${cantidad(ya)} ya estaban así)` : ""}.` };
  }
  const plural = afectados === 1 ? "producto" : "productos";
  const extra = ya ? ` ${cantidad(ya)} ya estaban así y no cambian.` : "";
  const nota = accion === "sacar"
    ? " No se borran: siguen en el panel (filtro «No disponibles») y los podés volver a agregar."
    : " Se ven en la tienda con el precio y la venta que ya tienen (los de solo consulta siguen como consulta).";
  return { puede: true, texto: `Vas a ${definicion.verbo} ${cantidad(afectados)} ${plural} ${origen}.${extra}${nota}` };
}

export function resumenTienda(respuesta, accion) {
  const definicion = ACCIONES_TIENDA[accion];
  const n = Number(respuesta?.modificados ?? respuesta?.afectados ?? 0);
  const destino = accion === "sacar" ? "de la tienda" : "a la tienda";
  return `${n === 1 ? definicion.hechoUno : definicion.hecho} ${cantidad(n)} ${n === 1 ? "producto" : "productos"} ${destino}.`;
}

// ---------------------------------------------------------------------------
// Logística por proveedor (panel → Proveedores)
// ---------------------------------------------------------------------------

export function horaValida(hora) {
  const texto = String(hora ?? "").trim();
  if (!texto) return true;
  const m = /^(\d{1,2}):(\d{2})$/.exec(texto);
  return Boolean(m) && Number(m[1]) <= 23 && Number(m[2]) <= 59;
}

// "15.000" / "15000" / "15000,50" / 15000 -> número (NaN si no se entiende).
export function numeroPesos(valor) {
  if (typeof valor === "number") return valor;
  const texto = String(valor ?? "").trim().replace(/\$/g, "").replace(/\s/g, "");
  if (!texto) return 0;
  if (/^\d{1,3}(\.\d{3})+(,\d+)?$/.test(texto)) return Number(texto.replace(/\./g, "").replace(",", "."));
  return Number(texto.replace(",", "."));
}

export function proveedorLogisticaVacio(nombre = "") {
  return { proveedor: nombre, alias: [], ciudad: "", hora_corte: "", plazo: "dia_siguiente", texto_cliente: "", flete_bulto: 0, notas: "" };
}

// Valida y arma el cuerpo de PUT /logistica/admin. Devuelve { error } o { cuerpo }.
export function cuerpoLogistica(proveedores = [], feriadosTexto = "") {
  const vistos = new Set();
  const lista = [];
  for (const p of Array.isArray(proveedores) ? proveedores : []) {
    const nombre = String(p?.proveedor ?? "").trim();
    if (nombre.length < 2) return { error: "Cada proveedor necesita un nombre." };
    const clave = nombre.toLowerCase();
    if (vistos.has(clave)) return { error: `El proveedor ${nombre} está repetido.` };
    vistos.add(clave);
    if (!PLAZOS_ENTREGA.some((x) => x.valor === p.plazo)) return { error: `Elegí el plazo de ${nombre}.` };
    if (!horaValida(p.hora_corte)) return { error: `La hora de corte de ${nombre} tiene que ser HH:MM (ej.: 12:00).` };
    const flete = numeroPesos(p.flete_bulto);
    if (!Number.isFinite(flete) || flete < 0) return { error: `El flete por bulto de ${nombre} no es válido.` };
    const alias = Array.isArray(p.alias) ? p.alias : String(p.alias ?? "").split(",");
    lista.push({
      proveedor: nombre,
      alias: alias.map((a) => String(a).trim()).filter(Boolean),
      ciudad: String(p.ciudad ?? "").trim(),
      hora_corte: String(p.hora_corte ?? "").trim(),
      plazo: p.plazo,
      texto_cliente: String(p.texto_cliente ?? "").trim(),
      flete_bulto: flete,
      notas: String(p.notas ?? "").trim(),
    });
  }
  const feriados = String(feriadosTexto || "").split(/[\s,;]+/).map((f) => f.trim()).filter(Boolean);
  const mala = feriados.find((f) => !/^\d{4}-\d{2}-\d{2}$/.test(f));
  if (mala) return { error: `La fecha "${mala}" no es válida (usá AAAA-MM-DD).` };
  return { cuerpo: { proveedores: lista, feriados_extra: feriados } };
}
