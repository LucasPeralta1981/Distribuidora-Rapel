// Plazos de entrega para la tienda, calculados con la hora actual de Argentina.
//
// El backend manda en cada producto `entrega = { plazo, hora_corte, texto,
// inmediata }` (nunca el flete ni otros datos internos). Acá se arma el texto
// para el cliente: "Pedí antes de las 12 h y llega hoy a la tarde", "Llega
// mañana", etc. Días hábiles: de lunes a sábado, sin domingos ni feriados
// nacionales (lista de abajo + los extra que se carguen en el panel, que
// llegan por GET /logistica/publica).

export const ZONA_ARGENTINA = "America/Argentina/Buenos_Aires";

// Misma lista que backend/services/entrega_service.py (Ley 27.399).
export const FERIADOS_NACIONALES = [
  "2026-01-01", "2026-02-16", "2026-02-17", "2026-03-24", "2026-04-02", "2026-04-03",
  "2026-05-01", "2026-05-25", "2026-06-15", "2026-06-20", "2026-07-09", "2026-08-17",
  "2026-10-12", "2026-11-23", "2026-12-08", "2026-12-25",
  "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-24", "2027-03-26", "2027-04-02",
  "2027-05-01", "2027-05-25", "2027-06-20", "2027-06-21", "2027-07-09", "2027-08-16",
  "2027-10-11", "2027-11-20", "2027-12-08", "2027-12-25",
];

const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const PLAZOS = new Set(["inmediato", "mismo_dia", "dia_siguiente"]);

// Fecha (AAAA-MM-DD) y minutos del día en Argentina para un instante.
export function momentoArgentina(ahora = new Date()) {
  const partes = {};
  const formato = new Intl.DateTimeFormat("en-CA", {
    timeZone: ZONA_ARGENTINA,
    year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  });
  for (const p of formato.formatToParts(ahora instanceof Date ? ahora : new Date(ahora))) partes[p.type] = p.value;
  const hora = Number(partes.hour) % 24;
  return { fecha: `${partes.year}-${partes.month}-${partes.day}`, minutos: hora * 60 + Number(partes.minute) };
}

function aFecha(iso) {
  const [a, m, d] = String(iso).split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, d));
}

function aIso(fecha) {
  return fecha.toISOString().slice(0, 10);
}

export function sumarDias(iso, dias) {
  const fecha = aFecha(iso);
  fecha.setUTCDate(fecha.getUTCDate() + dias);
  return aIso(fecha);
}

export function diaSemana(iso) {
  return aFecha(iso).getUTCDay();
}

export function esHabil(iso, feriados = FERIADOS_NACIONALES) {
  return diaSemana(iso) !== 0 && !new Set(feriados).has(iso);
}

export function siguienteHabil(iso, feriados = FERIADOS_NACIONALES) {
  let fecha = sumarDias(iso, 1);
  for (let i = 0; i < 30 && !esHabil(fecha, feriados); i += 1) fecha = sumarDias(fecha, 1);
  return fecha;
}

// "12:00" -> 720 ; "" o inválida -> null (sin hora de corte).
export function minutosDeHora(hora) {
  const m = /^(\d{1,2}):(\d{2})$/.exec(String(hora || "").trim());
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

// "12:00" -> "12 h" ; "11:30" -> "11:30 h"
export function horaLegible(hora) {
  const minutos = minutosDeHora(hora);
  if (minutos === null) return "";
  const h = Math.floor(minutos / 60);
  const m = minutos % 60;
  return m ? `${h}:${String(m).padStart(2, "0")} h` : `${h} h`;
}

// "hoy", "mañana" o "el lunes 4/1".
export function nombreDia(iso, hoy) {
  if (iso === hoy) return "hoy";
  if (iso === sumarDias(hoy, 1)) return "mañana";
  const fecha = aFecha(iso);
  return `el ${DIAS[fecha.getUTCDay()]} ${fecha.getUTCDate()}/${fecha.getUTCMonth() + 1}`;
}

function conTexto(base, texto) {
  const extra = String(texto || "").trim();
  return extra ? `${base} ${extra}` : base;
}

function mayuscula(texto) {
  return texto ? texto[0].toUpperCase() + texto.slice(1) : texto;
}

// Resultado: { tipo: "inmediato"|"hoy"|"manana"|"fecha", llegada, titulo, detalle }
// o null si no hay plazo (se coordina por WhatsApp).
export function calcularEntrega(entrega, { ahora = new Date(), feriados = FERIADOS_NACIONALES } = {}) {
  if (!entrega || !PLAZOS.has(entrega.plazo)) return null;
  const { fecha: hoy, minutos } = momentoArgentina(ahora);
  if (entrega.plazo === "inmediato" || entrega.inmediata) {
    return { tipo: "inmediato", llegada: hoy, titulo: "Entrega inmediata", detalle: "Lo tenemos disponible: entrega inmediata." };
  }
  const corte = minutosDeHora(entrega.hora_corte);
  const hoyHabil = esHabil(hoy, feriados);
  const aTiempo = hoyHabil && (corte === null || minutos < corte);
  const textoCorte = horaLegible(entrega.hora_corte);

  let llegada;
  if (entrega.plazo === "mismo_dia") {
    llegada = aTiempo ? hoy : siguienteHabil(hoy, feriados);
  } else {
    const diaPedido = aTiempo ? hoy : siguienteHabil(hoy, feriados);
    llegada = siguienteHabil(diaPedido, feriados);
  }
  const dia = nombreDia(llegada, hoy);
  const tipo = dia === "hoy" ? "hoy" : dia === "mañana" ? "manana" : "fecha";
  const titulo = conTexto(`Llega ${dia}`, entrega.texto);

  let detalle;
  if (aTiempo && textoCorte) {
    detalle = conTexto(`Pedí antes de las ${textoCorte} y llega ${dia}`, entrega.texto) + ".";
  } else if (hoyHabil && textoCorte) {
    detalle = conTexto(`Pedido después de las ${textoCorte}: llega ${dia}`, entrega.texto) + ".";
  } else {
    detalle = `${titulo}.`;
  }
  return { tipo, llegada, titulo, detalle };
}

// Para la tarjeta: sólo se muestra "Entrega inmediata" (stock propio o plazo inmediato).
export function entregaInmediata(producto) {
  if (!producto || producto.venta_habilitada === false || producto.solo_consulta) return false;
  return Boolean(producto.entrega?.inmediata) || Number(producto.stock) > 0;
}

// Resumen del carrito: el plazo del artículo que más tarda.
export function resumenEntregaCarrito(items = [], opciones = {}) {
  let peor = null;
  let sinPlazo = 0;
  let conPlazo = 0;
  for (const item of Array.isArray(items) ? items : []) {
    if (!item || item.no_disponible || item.componentes) continue;
    const calculo = calcularEntrega(item.entrega, opciones);
    if (!calculo) {
      sinPlazo += 1;
      continue;
    }
    conPlazo += 1;
    if (!peor || calculo.llegada > peor.llegada) peor = calculo;
  }
  if (!conPlazo) return null;
  const titulo = conPlazo > 1 || sinPlazo
    ? (peor.tipo === "inmediato" ? "Entrega inmediata" : `Todo ${peor.titulo.charAt(0).toLowerCase()}${peor.titulo.slice(1)}`)
    : peor.titulo;
  return {
    ...peor,
    titulo: mayuscula(titulo),
    aviso: sinPlazo ? "Algunos artículos se coordinan por WhatsApp." : "",
  };
}

export function feriadosDesdeRespuesta(datos) {
  const lista = Array.isArray(datos?.feriados) ? datos.feriados : [];
  const validas = lista.filter((f) => /^\d{4}-\d{2}-\d{2}$/.test(String(f)));
  return Array.from(new Set([...FERIADOS_NACIONALES, ...validas])).sort();
}
