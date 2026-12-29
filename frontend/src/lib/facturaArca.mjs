// Factura electrónica ARCA (ex AFIP) en el panel de pedidos.
// Las reglas espejan backend/services/arca_service.py: el servidor vuelve a
// validar todo; esto sólo guía el formulario.

export const MENSAJE_SIN_CONFIGURAR = "Falta configurar ARCA";

export const CONDICIONES_RECEPTOR = [
  ["CONSUMIDOR_FINAL", "Consumidor final"],
  ["RESPONSABLE_INSCRIPTO", "IVA Responsable Inscripto"],
  ["MONOTRIBUTO", "Responsable Monotributo"],
  ["EXENTO", "IVA Sujeto Exento"],
  ["NO_CATEGORIZADO", "Sujeto no categorizado"],
  ["MONOTRIBUTO_SOCIAL", "Monotributista social"],
  ["NO_ALCANZADO", "IVA no alcanzado"],
  ["MONOTRIBUTO_PROMOVIDO", "Monotributo trabajador independiente promovido"],
];

export const DOC_TIPOS = [
  ["SIN_IDENTIFICAR", "Sin identificar"],
  ["DNI", "DNI"],
  ["CUIT", "CUIT"],
  ["CUIL", "CUIL"],
];

const RECEPTORES_FACTURA_A = new Set(["RESPONSABLE_INSCRIPTO", "MONOTRIBUTO", "MONOTRIBUTO_SOCIAL", "MONOTRIBUTO_PROMOVIDO"]);

export const soloDigitos = (valor) => String(valor ?? "").replace(/\D/g, "");

export function cuitValido(cuit) {
  const d = soloDigitos(cuit);
  if (d.length !== 11) return false;
  const pesos = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2];
  const resto = pesos.reduce((suma, p, i) => suma + p * Number(d[i]), 0) % 11;
  const verificador = resto === 0 ? 0 : resto === 1 ? 9 : 11 - resto;
  return verificador === Number(d[10]);
}

// A/B si el emisor es responsable inscripto; C si es monotributista o exento.
export function letraFactura(condicionEmisor, condicionReceptor) {
  if (condicionEmisor === "RESPONSABLE_INSCRIPTO") return RECEPTORES_FACTURA_A.has(condicionReceptor) ? "A" : "B";
  if (condicionEmisor === "MONOTRIBUTO" || condicionEmisor === "EXENTO") return "C";
  return "";
}

// Devuelve el primer problema del formulario o "" si está bien.
export function problemaReceptor(letra, { condicion_iva_receptor: condicion, doc_tipo: docTipo, doc_nro: docNro } = {}) {
  const numero = soloDigitos(docNro);
  if (letra === "A" && docTipo !== "CUIT") return "La factura A requiere el CUIT del cliente.";
  if ((docTipo === "CUIT" || docTipo === "CUIL") && !cuitValido(numero)) return "El CUIT/CUIL no es válido.";
  if (docTipo === "DNI" && (numero.length < 6 || numero.length > 9)) return "El DNI no es válido.";
  if (docTipo === "SIN_IDENTIFICAR" && condicion !== "CONSUMIDOR_FINAL") return "Sólo un consumidor final puede quedar sin identificar.";
  if (condicion !== "CONSUMIDOR_FINAL" && docTipo !== "CUIT" && docTipo !== "CUIL") return "Para esa condición frente al IVA hace falta el CUIT.";
  return "";
}

export function facturaEmitida(pedido) {
  const arca = pedido?.arca;
  return Boolean(arca && arca.estado === "EMITIDA" && arca.cae);
}

export function pendienteDeVerificar(pedido) {
  return pedido?.arca?.estado === "VERIFICAR";
}

// El botón aparece en pedidos pagados (no cancelados) que todavía no tienen CAE.
export function puedeFacturarArca(pedido) {
  if (!pedido || facturaEmitida(pedido)) return false;
  const pago = String(pedido.estado_pago || "").toUpperCase();
  // Venta a cuenta corriente: se factura aunque se cobre después.
  return (pago === "APROBADO" || pago === "CUENTA_CORRIENTE") && String(pedido.estado || "").toUpperCase() !== "CANCELADO";
}

export function textoFacturaArca(pedido) {
  if (!facturaEmitida(pedido)) return "";
  const { letra = "", numero_fiscal: numero = "" } = pedido.arca;
  return `Factura ${letra} ${numero}`.replace(/\s+/g, " ").trim();
}

export function textoEstadoArca(estado) {
  if (!estado) return "";
  if (!estado.configurado) return MENSAJE_SIN_CONFIGURAR;
  const ambiente = estado.produccion ? "Producción" : "Homologación (pruebas)";
  return `ARCA listo · ${ambiente} · Punto de venta ${estado.punto_venta}`;
}

// AAAAMMDD -> DD/MM/AAAA
export function fechaArca(aaaammdd) {
  const d = soloDigitos(aaaammdd);
  return d.length === 8 ? `${d.slice(6)}/${d.slice(4, 6)}/${d.slice(0, 4)}` : String(aaaammdd || "");
}
