// Cuenta corriente (admin-hoy). Funciones puras: se prueban con `npm test`.
// El servidor valida todo; acá sólo se arman textos y se chequean formularios.

import { leerImporte } from "./gastos.mjs";

export const MEDIOS_COBRANZA = [
  ["EFECTIVO", "Efectivo"],
  ["TRANSFERENCIA", "Transferencia"],
  ["MERCADOPAGO", "Mercado Pago"],
  ["TARJETA", "Tarjeta"],
  ["CHEQUE", "Cheque"],
  ["OTRO", "Otro"],
];

export const PLAZO_POR_DEFECTO = 30;

const num = (v) => {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
};

export function pesos(valor) {
  const n = num(valor);
  const texto = Math.abs(n).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${n < 0 ? "-" : ""}$${texto}`;
}

// Saldo con palabras: "Debe $X", "A favor $X" o "Al día".
export function textoSaldo(saldo) {
  const n = num(saldo);
  if (n > 0.004) return `Debe ${pesos(n)}`;
  if (n < -0.004) return `A favor ${pesos(-n)}`;
  return "Al día";
}

export function estadoCuenta(cuenta) {
  if (!cuenta) return { texto: "Sin cuenta", color: "bg-slate-100 text-slate-600" };
  if (num(cuenta.vencido) > 0) return { texto: "Con vencidos", color: "bg-red-100 text-red-800" };
  if (cuenta.habilitada) return { texto: "Activa", color: "bg-emerald-100 text-emerald-800" };
  if (cuenta.marcada) return { texto: "Activa sin crédito", color: "bg-amber-100 text-amber-800" };
  return { texto: "Pausada", color: "bg-slate-200 text-slate-700" };
}

export function textoVencimiento(fila) {
  if (!fila) return "";
  const dias = Math.max(0, Math.trunc(num(fila.dias)));
  if (fila.vencido) return dias === 0 ? "Venció hoy" : dias === 1 ? "Vencido hace 1 día" : `Vencido hace ${dias} días`;
  if (dias === 0) return "Vence hoy";
  return dias === 1 ? "Vence mañana" : `Vence en ${dias} días`;
}

// Valida la cobranza. Devuelve { error } o { cuerpo }.
export function cuerpoCobranza({ monto, medio, referencia = "" } = {}) {
  const importe = typeof monto === "number" ? Math.round(monto * 100) / 100 : leerImporte(monto);
  if (!(importe > 0)) return { error: "Poné el importe que te pagaron." };
  if (!MEDIOS_COBRANZA.some(([c]) => c === medio)) return { error: "Elegí el medio de pago." };
  return { cuerpo: { monto: importe, medio_pago: medio, referencia: String(referencia).trim().slice(0, 120) } };
}

// Valida la configuración (activar/pausar, límite, plazo). Devuelve { error } o { cuerpo }.
export function cuerpoConfiguracion({ habilitada, limite, plazo, motivo = "" } = {}) {
  const limiteN = typeof limite === "number" ? limite : (String(limite ?? "").trim() ? leerImporte(limite) : 0);
  const plazoN = plazo === "" || plazo == null ? PLAZO_POR_DEFECTO : Math.trunc(num(plazo));
  if (Number.isNaN(limiteN) || limiteN < 0) return { error: "El límite no es un importe válido." };
  if (habilitada && !(limiteN > 0)) return { error: "Para activar la cuenta corriente poné un límite de crédito mayor a cero." };
  if (plazoN < 0 || plazoN > 365) return { error: "El plazo va de 0 a 365 días." };
  return { cuerpo: { habilitada: Boolean(habilitada), limite_credito: Math.round(limiteN * 100) / 100, plazo_dias: plazoN, motivo: String(motivo).trim() } };
}

export function rutaCuentaCliente(email) {
  return `/admin/cuentas-corrientes?cliente=${encodeURIComponent(String(email ?? ""))}`;
}

// Texto de vencimiento a partir de la fecha (ISO) de vencimiento.
export function textoVencimientoFecha(iso, ahora = Date.now()) {
  const vence = new Date(iso).getTime();
  if (!Number.isFinite(vence)) return "";
  const vencido = vence < ahora;
  return textoVencimiento({ vencido, dias: Math.trunc(Math.abs(ahora - vence) / 86400000) });
}
