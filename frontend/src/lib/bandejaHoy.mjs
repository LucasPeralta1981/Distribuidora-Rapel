// Bandeja "Hoy" y ficha de pedido del admin (admin-hoy). Funciones puras: se
// prueban con `npm test`. Las reglas de estado son las del servidor
// (services/estado_pedido_service.py): acá sólo se decide qué botón mostrar.

const mayus = (valor) => String(valor ?? "").trim().toUpperCase();

export const GRUPOS_HOY = [
  { id: "nuevos", titulo: "Nuevos", ayuda: "Llegaron y todavía no los miraste", color: "sky" },
  { id: "para_preparar", titulo: "Para preparar", ayuda: "Pagados, falta que salgan", color: "emerald" },
  { id: "por_cobrar", titulo: "Por cobrar", ayuda: "Todavía no pagaron", color: "amber" },
  { id: "para_entregar", titulo: "Para entregar o retirar", ayuda: "Despachados o listos para retirar", color: "violet" },
];

// Primer grupo con pedidos (para abrir la bandeja en algo útil).
export function grupoInicial(grupos) {
  const conPedidos = GRUPOS_HOY.find((g) => Number(grupos?.[g.id]?.total) > 0);
  return conPedidos ? conPedidos.id : GRUPOS_HOY[0].id;
}

export function idCorto(id) {
  return String(id ?? "").slice(-8).toUpperCase();
}

export function textoAntiguedad(horas) {
  if (horas === null || horas === undefined || horas === "") return "";
  const h = Number(horas);
  if (!Number.isFinite(h) || h < 0) return "";
  if (h < 1) return "recién";
  if (h < 24) return `hace ${Math.floor(h)} h`;
  const dias = Math.floor(h / 24);
  return dias === 1 ? "hace 1 día" : `hace ${dias} días`;
}

// Cuánto apura cobrar: más de 3 días, alta; más de 1 día, media.
export function urgenciaCobro(horas) {
  const h = horas === null || horas === undefined ? NaN : Number(horas);
  if (!Number.isFinite(h)) return "baja";
  if (h >= 72) return "alta";
  if (h >= 24) return "media";
  return "baja";
}

export function tipoCliente(tipo) {
  return mayus(tipo) === "B2B" ? "Taller/Comercio" : "Particular";
}

export function esRetiro(pedido) {
  return mayus(pedido?.tipo_entrega) !== "ENVIO";
}

export function textoEntrega(pedido) {
  if (esRetiro(pedido)) return "Retira en el local";
  const direccion = String(pedido?.direccion_envio ?? "").trim();
  return direccion ? `Envío a ${direccion}` : "Envío a domicilio";
}

export function textoPago(estadoPago) {
  switch (mayus(estadoPago)) {
    case "APROBADO": return "Pagado";
    case "RECHAZADO": return "Pago rechazado";
    case "DEVUELTO": return "Pago devuelto";
    case "EN_REVISION": return "Pago en revisión";
    case "CUENTA_CORRIENTE": return "A cuenta corriente";
    default: return "Sin pagar";
  }
}

export function textoMedioPago(medio) {
  switch (mayus(medio)) {
    case "EFECTIVO": return "Efectivo";
    case "TRANSFERENCIA": return "Transferencia";
    case "MERCADOPAGO": case "MERCADO_PAGO": return "Mercado Pago";
    case "TARJETA": return "Tarjeta";
    case "CUENTA_CORRIENTE": return "Cuenta corriente";
    case "OTRO": return "Otro";
    default: return medio ? String(medio) : "—";
  }
}

export const MEDIOS_COBRO = [
  ["EFECTIVO", "Efectivo"],
  ["TRANSFERENCIA", "Transferencia"],
  ["MERCADOPAGO", "Mercado Pago"],
  ["TARJETA", "Tarjeta"],
  ["OTRO", "Otro"],
];

// Detalle que se propone al cobrar (el servidor pide 5 letras como mínimo).
export function detallePagoSugerido(medio) {
  return `Cobrado en ${textoMedioPago(medio).toLowerCase()}`;
}

// Acciones rápidas disponibles, en el orden en que se muestran.
export function accionesPedido(pedido) {
  const estado = mayus(pedido?.estado) || "PENDIENTE";
  const pago = mayus(pedido?.estado_pago) || "PENDIENTE";
  if (estado === "CANCELADO" || estado === "RECHAZADO") return [];
  const acciones = [];
  // A cuenta corriente: se cobra desde Cuentas corrientes (imputando pagos).
  if (pago !== "APROBADO" && pago !== "DEVUELTO" && pago !== "CUENTA_CORRIENTE") acciones.push("cobrar");
  if (estado === "PENDIENTE" || estado === "PAGADO") acciones.push("preparar");
  if (estado === "PREPARANDO") acciones.push("despachar");
  if (estado === "DESPACHADO") acciones.push("entregar");
  return acciones;
}

export function etiquetaAccion(accion, pedido) {
  const retiro = esRetiro(pedido);
  switch (accion) {
    case "cobrar": return "Cobrado";
    case "preparar": return "Preparar";
    case "despachar": return retiro ? "Listo para retirar" : "Despachar";
    case "entregar": return retiro ? "Retirado" : "Entregado";
    default: return accion;
  }
}

export function mensajeAccion(accion, pedido) {
  const n = `#${idCorto(pedido?._id)}`;
  switch (accion) {
    case "cobrar": return `Pago del pedido ${n} registrado.`;
    case "preparar": return `Pedido ${n} en preparación.`;
    case "despachar": return esRetiro(pedido) ? `Pedido ${n} listo para retirar.` : `Pedido ${n} despachado.`;
    case "entregar": return `Pedido ${n} entregado.`;
    default: return "Listo.";
  }
}

export const RUTA_ACCION = {
  preparar: (id) => `/admin/pedido/${encodeURIComponent(id)}/preparar`,
  despachar: (id) => `/admin/pedido/${encodeURIComponent(id)}/despachar`,
  entregar: (id) => `/admin/pedido/${encodeURIComponent(id)}/entregar`,
  cobrar: (id) => `/admin/pedido/${encodeURIComponent(id)}/registrar-pago`,
};

export function rutaFichaPedido(id) {
  return `/admin/pedidos/${encodeURIComponent(String(id ?? ""))}`;
}

// Teléfono argentino -> número para wa.me ("" si no alcanza para un número).
// 2494 318727, 0249 15 431-8727, +54 9 249 431 8727 -> 5492494318727.
export function numeroWhatsApp(telefono) {
  let d = String(telefono ?? "").replace(/\D/g, "");
  if (!d) return "";
  if (d.startsWith("00")) d = d.slice(2);
  if (d.startsWith("54")) {
    d = d.slice(2);
    if (d.startsWith("9")) d = d.slice(1);
  }
  if (d.startsWith("0")) d = d.slice(1);
  // Saca el 15 de celular después del código de área (2, 3 o 4 dígitos).
  if (d.length === 12) {
    for (const largo of [4, 3, 2]) {
      if (d.slice(largo, largo + 2) === "15") {
        d = d.slice(0, largo) + d.slice(largo + 2);
        break;
      }
    }
  }
  if (d.length !== 10) return d.length >= 11 && d.length <= 15 ? d : "";
  return `549${d}`;
}

export function whatsappCliente(telefono, texto = "") {
  const numero = numeroWhatsApp(telefono);
  if (!numero) return "";
  return `https://wa.me/${numero}${texto ? `?text=${encodeURIComponent(texto)}` : ""}`;
}

export function mensajeWhatsAppPedido(pedido, nombre = "") {
  const saludo = nombre ? `Hola ${String(nombre).split(" ")[0]}` : "Hola";
  return `${saludo}, te escribimos de R.A.P.E.L por tu pedido #${idCorto(pedido?._id)}.`;
}

// Clientes con una solicitud de Taller/Comercio pendiente, la más vieja primero.
export function solicitudesPendientes(clientes) {
  return (Array.isArray(clientes) ? clientes : [])
    .filter((c) => mayus(c?.solicitud_mayorista?.estado) === "PENDIENTE" && mayus(c?.tipo) !== "B2B")
    .sort((a, b) => String(a.solicitud_mayorista.fecha ?? "").localeCompare(String(b.solicitud_mayorista.fecha ?? "")));
}

export function pesosAr(valor) {
  return `$${Number(valor || 0).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}
