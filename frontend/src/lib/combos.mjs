// Opciones de compra (combos) de las "Ofertas del día".
// Funciones puras: se usan en el inicio, el carrito, el pedido y el panel.
import { formatearPrecio } from "./tienda.mjs";

export const MAXIMO_OPCIONES = 10;
export const MAXIMO_ITEMS = 10;
export const LARGO_MAXIMO_NOMBRE = 80;

export function esCombo(item) {
  return Boolean(item) && (item.tipo === "combo" || String(item.codigo || "").startsWith("combo-"));
}

export function textoBotonComprar(opcion) {
  const precio = formatearPrecio(opcion?.precio);
  return precio ? `Comprar · ${precio}` : "Comprar";
}

// "1 x Grasa + 1 x Pistola" → para mostrar debajo del nombre del combo.
export function detalleItems(items = []) {
  return (Array.isArray(items) ? items : [])
    .map((item) => `${item.cantidad || 1} x ${item.nombre || item.codigo}`)
    .join(" + ");
}

export function fechaCorta(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  return m ? `${m[3]}/${m[2]}` : "";
}

export function opcionesPublicas(oferta) {
  return (Array.isArray(oferta?.opciones) ? oferta.opciones : []).filter(
    (opcion) => opcion && opcion.id && Number(opcion.precio) > 0
  );
}

export function mensajeWhatsAppOferta(oferta, opcion = null) {
  const titulo = oferta?.titulo || "la oferta del día";
  const lineas = [`Hola, quiero consultar por ${titulo}.`];
  if (opcion) {
    lineas.push(`Opción: ${opcion.nombre} (${formatearPrecio(opcion.precio)})`);
    const detalle = detalleItems(opcion.items);
    if (detalle) lineas.push(`Incluye: ${detalle}`);
  }
  return lineas.join("\n");
}

// Línea de WhatsApp para un ítem del carrito (combo o producto suelto).
export function lineaWhatsAppItem(item) {
  if (esCombo(item)) {
    const detalle = detalleItems(item.componentes);
    return `• ${item.cantidad} x ${item.nombre}${detalle ? ` (${detalle})` : ""}: ${formatearPrecio(item.subtotal)}`;
  }
  return `• ${item.cantidad} x ${item.nombre} (código ${item.codigo}): ${formatearPrecio(item.subtotal)}`;
}

// ---------------------------------------------------------------------------
// Pedido: agrupa los renglones que vinieron de un combo.
// ---------------------------------------------------------------------------

export function separarItemsPedido(pedido) {
  const items = Array.isArray(pedido?.items) ? pedido.items : [];
  const combos = Array.isArray(pedido?.combos) ? pedido.combos : [];
  return {
    combos,
    sueltos: items.filter((item) => !item?.combo),
    renglonesCombo: items.filter((item) => item?.combo),
  };
}

// ---------------------------------------------------------------------------
// Panel: formulario de opciones de compra.
// ---------------------------------------------------------------------------

export function opcionVacia() {
  return { id: null, nombre: "", precio: "", hasta: "", items: [] };
}

export function opcionesDesdeServidor(opciones = []) {
  return (Array.isArray(opciones) ? opciones : []).map((opcion) => ({
    id: opcion.id || null,
    nombre: opcion.nombre || "",
    precio: opcion.precio == null ? "" : String(opcion.precio),
    hasta: opcion.hasta || "",
    items: (opcion.items || []).map((item) => ({
      codigo: item.codigo,
      nombre: item.nombre || "",
      cantidad: String(item.cantidad || 1),
      existe: item.existe !== false,
      solo_consulta: Boolean(item.solo_consulta),
    })),
  }));
}

// Acepta "379.900", "379900", "$ 379.900,50".
export function leerPrecio(texto) {
  let valor = String(texto ?? "").replace(/[^\d.,]/g, "");
  if (!valor) return NaN;
  if (valor.includes(",")) {
    valor = valor.replace(/\./g, "").replace(",", ".");
  } else if (/^\d{1,3}(\.\d{3})+$/.test(valor)) {
    valor = valor.replace(/\./g, "");
  }
  return Number(valor);
}

export function validarOpciones(opciones = []) {
  if (opciones.length > MAXIMO_OPCIONES) return `Una oferta admite hasta ${MAXIMO_OPCIONES} opciones de compra.`;
  for (let i = 0; i < opciones.length; i += 1) {
    const opcion = opciones[i];
    const nombre = String(opcion.nombre || "").trim();
    if (!nombre) return `Poné un nombre a la opción ${i + 1} (por ejemplo "Combo 1: grasa + pistola").`;
    if (nombre.length > LARGO_MAXIMO_NOMBRE) return `El nombre de la opción ${i + 1} es muy largo.`;
    if (!opcion.items?.length) return `Agregá al menos un producto a "${nombre}".`;
    if (opcion.items.length > MAXIMO_ITEMS) return `"${nombre}" admite hasta ${MAXIMO_ITEMS} productos.`;
    for (const item of opcion.items) {
      const cantidad = Number(item.cantidad);
      if (!Number.isInteger(cantidad) || cantidad < 1 || cantidad > 999) {
        return `Revisá la cantidad de ${item.codigo} en "${nombre}".`;
      }
    }
    const precio = leerPrecio(opcion.precio);
    if (!Number.isFinite(precio) || precio <= 0) return `Poné el precio final de "${nombre}".`;
    if (opcion.hasta && !/^\d{4}-\d{2}-\d{2}$/.test(opcion.hasta)) return `Revisá la fecha de "${nombre}".`;
  }
  return "";
}

export function cuerpoOpciones(opciones = []) {
  return {
    opciones: opciones.map((opcion) => ({
      ...(opcion.id ? { id: opcion.id } : {}),
      nombre: String(opcion.nombre || "").trim(),
      precio: leerPrecio(opcion.precio),
      hasta: opcion.hasta || null,
      items: opcion.items.map((item) => ({ codigo: item.codigo, cantidad: Number(item.cantidad) })),
    })),
  };
}

export function agregarItemAOpcion(opcion, producto) {
  if (!producto?.codigo) return opcion;
  const existente = opcion.items.find((item) => item.codigo === producto.codigo);
  if (existente) {
    return {
      ...opcion,
      items: opcion.items.map((item) =>
        item.codigo === producto.codigo ? { ...item, cantidad: String(Number(item.cantidad || 0) + 1) } : item
      ),
    };
  }
  return {
    ...opcion,
    items: [
      ...opcion.items,
      {
        codigo: producto.codigo,
        nombre: producto.nombre || "",
        cantidad: "1",
        existe: true,
        solo_consulta: producto.venta_habilitada === false || producto.solo_consulta === true,
      },
    ],
  };
}
