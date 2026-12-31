// "Pedir a proveedor": arma la orden de compra al proveedor a partir de un
// pedido de cliente. Lógica pura (sin React) para poder probarla con node --test.
//
// El servidor nuevo responde GET /compras/pedido/{id}/sugerencia con los
// renglones ya armados. Si el backend todavía no se redesplegó (404), el panel
// arma lo mismo acá con /pedidos/{id}, /productos/{codigo},
// /catalogo/ofertas?producto= y /proveedores/.

const numero = (valor) => (typeof valor === "number" && Number.isFinite(valor) ? valor : null);

// El stock se descuenta al crear el pedido (los productos "a pedido" quedan en
// negativo): falta lo negativo, como máximo la cantidad del renglón y
// descontando lo que ya está en camino.
export function faltanteSugerido(cantidad, producto, enCamino = 0) {
  const cant = Math.max(0, Math.trunc(Number(cantidad) || 0));
  if (!cant) return 0;
  if (!producto) return cant;
  const stock = numero(producto.stock);
  if (stock === null) return producto.a_pedido ? cant : 0;
  const falta = Math.max(0, -Math.trunc(stock) - Math.trunc(Number(enCamino) || 0));
  return Math.min(cant, falta);
}

export function ofertaDisponible(oferta) {
  if (String(oferta?.disponibilidad || "").toUpperCase() === "SIN_STOCK") return false;
  const stock = numero(oferta?.stock);
  return !(stock !== null && stock <= 0);
}

export function costoOferta(oferta) {
  const valor = numero(oferta?.costo) || numero(oferta?.precio);
  return valor && valor > 0 ? valor : null;
}

// La más barata con stock en el proveedor; si ninguna tiene stock, la más barata.
export function elegirOferta(ofertas = []) {
  const lista = Array.isArray(ofertas) ? ofertas : [];
  for (const grupo of [lista.filter(ofertaDisponible), lista]) {
    const conCosto = grupo.filter((o) => costoOferta(o) !== null);
    if (conCosto.length) return conCosto.reduce((min, o) => (costoOferta(o) < costoOferta(min) ? o : min));
  }
  return lista[0] || null;
}

function datosProveedor(proveedor) {
  return {
    proveedor_id: proveedor?._id ? String(proveedor._id) : "",
    proveedor_nombre: proveedor?.empresa || "",
    proveedor_telefono: proveedor?.telefono || "",
    proveedor_contacto: proveedor?.contacto || "",
    proveedor_email: proveedor?.email || "",
  };
}

// Versión en el navegador de la sugerencia del servidor.
export function armarSugerenciaLocal(pedido, productos = {}, ofertasPorCodigo = {}, proveedores = []) {
  const porId = new Map((proveedores || []).map((p) => [String(p._id), p]));
  const porNombre = new Map((proveedores || []).map((p) => [String(p.empresa || "").trim().toLowerCase(), p]));
  const renglones = (pedido?.items || []).map((item) => {
    const codigo = String(item.codigo || "");
    const producto = productos[codigo] || null;
    let ofertas = (ofertasPorCodigo[codigo] || [])
      .filter((o) => o && o.activo !== false)
      .map((o) => {
        const datos = datosProveedor(porId.get(String(o.proveedor_id || "")));
        return {
          oferta_id: String(o._id || ""),
          producto_codigo: o.producto_codigo,
          sku_proveedor: o.sku_proveedor || "",
          costo: numero(o.costo),
          precio: numero(o.precio),
          stock: o.stock ?? null,
          disponibilidad: o.disponibilidad || "DESCONOCIDO",
          link: o.link || "",
          ...datos,
          proveedor_id: String(o.proveedor_id || ""),
          proveedor_nombre: datos.proveedor_nombre || o.proveedor_nombre || "",
        };
      });
    if (!ofertas.length && producto?.proveedor) {
      const datos = datosProveedor(porNombre.get(String(producto.proveedor).trim().toLowerCase()));
      ofertas = [{
        oferta_id: "",
        producto_codigo: codigo,
        sku_proveedor: producto.sku_proveedor || producto.codigo_proveedor || "",
        costo: numero(producto.precio_costo),
        precio: null,
        stock: null,
        disponibilidad: "DESCONOCIDO",
        link: "",
        desde_ficha: true,
        ...datos,
        proveedor_nombre: datos.proveedor_nombre || producto.proveedor,
      }];
    }
    const elegida = elegirOferta(ofertas);
    const cantidad = Math.trunc(Number(item.cantidad) || 0);
    const sugerido = faltanteSugerido(cantidad, producto);
    return {
      codigo,
      sku: item.sku || codigo,
      nombre: item.nombre || producto?.nombre || "",
      cantidad_pedido: cantidad,
      stock: producto?.stock ?? null,
      a_pedido: Boolean(producto?.a_pedido),
      en_camino: 0,
      cantidad_sugerida: sugerido,
      necesita_pedir: sugerido > 0,
      ofertas,
      oferta_elegida: elegida ? elegida.oferta_id : null,
      proveedor_elegido: elegida ? elegida.proveedor_id : null,
      existe_producto: Boolean(producto),
    };
  });
  return {
    pedido: {
      _id: String(pedido?._id || ""),
      estado: pedido?.estado,
      estado_pago: pedido?.estado_pago,
      cliente_email: pedido?.cliente_email || "",
      nombre: pedido?.nombre_facturacion || "",
      total: pedido?.total,
    },
    renglones,
    ordenes: [],
  };
}

// Estado editable de cada renglón: incluido, cantidad, oferta elegida, costo, nota.
export function renglonesEditables(sugerencia) {
  return (sugerencia?.renglones || []).map((r) => {
    const oferta = r.ofertas.find((o) => o.oferta_id === r.oferta_elegida) || r.ofertas[0] || null;
    return {
      ...r,
      incluido: Boolean(r.necesita_pedir),
      cantidad: r.cantidad_sugerida > 0 ? r.cantidad_sugerida : Math.max(1, r.cantidad_pedido || 1),
      indice_oferta: oferta ? r.ofertas.indexOf(oferta) : -1,
      costo: oferta ? costoOferta(oferta) : null,
      nota: "",
      proveedor_manual: "",
    };
  });
}

export function ofertaDeRenglon(renglon) {
  return renglon?.indice_oferta >= 0 ? renglon.ofertas[renglon.indice_oferta] || null : null;
}

export const SIN_PROVEEDOR = "__sin_proveedor__";

// Agrupa los renglones incluidos por proveedor (una orden por proveedor).
export function agruparPorProveedor(renglones = []) {
  const grupos = new Map();
  for (const r of renglones) {
    if (!r.incluido || !(Number(r.cantidad) > 0)) continue;
    const oferta = ofertaDeRenglon(r);
    const nombre = (oferta?.proveedor_nombre || r.proveedor_manual || "").trim();
    const clave = oferta?.proveedor_id || (nombre ? `nombre:${nombre.toLowerCase()}` : SIN_PROVEEDOR);
    if (!grupos.has(clave)) {
      grupos.set(clave, {
        clave,
        proveedor_id: oferta?.proveedor_id || "",
        proveedor: nombre || "Proveedor sin asignar",
        telefono: oferta?.proveedor_telefono || "",
        contacto: oferta?.proveedor_contacto || "",
        // Interno (no va en la nota al proveedor): flete por bulto y hora de corte.
        flete_bulto: Number.isFinite(Number(oferta?.flete_bulto)) && oferta?.flete_bulto !== null && oferta?.flete_bulto !== "" ? Number(oferta.flete_bulto) : null,
        hora_corte: oferta?.hora_corte || "",
        items: [],
        total: 0,
        costos_incompletos: false,
      });
    }
    const grupo = grupos.get(clave);
    if (!grupo.telefono && oferta?.proveedor_telefono) grupo.telefono = oferta.proveedor_telefono;
    const cantidad = Math.trunc(Number(r.cantidad));
    const costo = r.costo === null || r.costo === undefined || r.costo === "" ? null : numero(Number(r.costo));
    const subtotal = costo === null ? null : Math.round(costo * cantidad * 100) / 100;
    grupo.items.push({
      codigo: r.codigo,
      nombre: r.nombre,
      sku_proveedor: oferta?.sku_proveedor || "",
      cantidad,
      costo_unitario: costo,
      subtotal,
      nota: (r.nota || "").trim(),
      oferta_id: oferta?.oferta_id || "",
    });
    if (subtotal === null) grupo.costos_incompletos = true;
    grupo.total = Math.round((grupo.total + (subtotal || 0)) * 100) / 100;
  }
  return [...grupos.values()];
}

// Cuerpo de POST /compras/ordenes.
export function cuerpoOrdenes(grupos, pedidoId, notaGeneral = "") {
  return {
    ordenes: grupos.map((g) => ({
      pedido_id: pedidoId || "",
      proveedor_id: g.proveedor_id || "",
      proveedor: g.proveedor_id ? "" : (g.clave === SIN_PROVEEDOR ? "" : g.proveedor),
      telefono: g.telefono || "",
      nota: notaGeneral || "",
      items: g.items.map((i) => ({
        codigo: i.codigo,
        nombre: i.nombre || "",
        sku_proveedor: i.sku_proveedor || "",
        cantidad: i.cantidad,
        ...(i.costo_unitario === null ? {} : { costo_unitario: i.costo_unitario }),
        nota: i.nota || "",
        oferta_id: i.oferta_id || "",
      })),
    })),
  };
}

const pesos = (valor) => `$ ${Number(valor || 0).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

// Texto para WhatsApp / copiar. Sin precios de venta ni datos del cliente.
export function textoOrden(grupo, { numero: numeroOrden = "", notaGeneral = "", conCostos = true } = {}) {
  const lineas = [
    `Hola${grupo.contacto ? ` ${grupo.contacto}` : ""}, te paso un pedido de R.A.P.E.L${numeroOrden ? ` (${numeroOrden})` : ""}:`,
    "",
  ];
  for (const i of grupo.items) {
    const codigo = i.sku_proveedor || i.codigo;
    let linea = `• ${i.cantidad} x ${codigo}${i.nombre ? ` - ${i.nombre}` : ""}`;
    if (conCostos && i.costo_unitario !== null && i.costo_unitario !== undefined) linea += ` (${pesos(i.costo_unitario)} c/u)`;
    if (i.nota) linea += ` [${i.nota}]`;
    lineas.push(linea);
  }
  if (conCostos && grupo.total > 0) {
    lineas.push("", `Total estimado: ${pesos(grupo.total)}${grupo.costos_incompletos ? " (hay renglones sin costo)" : ""}`);
  }
  if (notaGeneral && notaGeneral.trim()) lineas.push("", notaGeneral.trim());
  lineas.push("", "¿Me confirmás disponibilidad y demora? Gracias.");
  return lineas.join("\n");
}

// Teléfono argentino a formato wa.me (549 + área + número). "" si no sirve.
export function telefonoWhatsApp(telefono) {
  let d = String(telefono || "").replace(/\D/g, "");
  if (!d) return "";
  if (d.startsWith("00")) d = d.slice(2);
  if (d.startsWith("54")) {
    d = d.slice(2);
    if (d.startsWith("9")) d = d.slice(1);
  }
  if (d.startsWith("0")) d = d.slice(1);
  // Quita el "15" de celulares escritos a la antigua: área (2-4) + 15 + número.
  if (d.length === 12) {
    for (const largoArea of [2, 3, 4]) {
      if (d.slice(largoArea, largoArea + 2) === "15") {
        d = d.slice(0, largoArea) + d.slice(largoArea + 2);
        break;
      }
    }
  }
  return d.length === 10 ? `549${d}` : "";
}

// Si el proveedor no tiene teléfono, wa.me/?text= deja elegir el contacto.
export function enlaceWhatsAppProveedor(telefono, texto) {
  const numeroWa = telefonoWhatsApp(telefono);
  return `https://wa.me/${numeroWa}?text=${encodeURIComponent(texto || "")}`;
}

// Marca local (sin backend nuevo) de que se generó la nota para un pedido.
export const CLAVE_LOCAL = "rapel_pedidos_a_proveedor";

export function leerMarcasLocales(almacen) {
  try {
    const datos = JSON.parse(almacen?.getItem(CLAVE_LOCAL) || "{}");
    return datos && typeof datos === "object" && !Array.isArray(datos) ? datos : {};
  } catch {
    return {};
  }
}

export function guardarMarcaLocal(almacen, pedidoId, proveedores = []) {
  if (!almacen || !pedidoId) return;
  const marcas = leerMarcasLocales(almacen);
  marcas[pedidoId] = { fecha: new Date().toISOString(), proveedores };
  almacen.setItem(CLAVE_LOCAL, JSON.stringify(marcas));
}

// ¿El pedido ya tiene una orden de compra? (del servidor o marcada localmente)
export function tienePedidoAProveedor(pedido, marcasLocales = {}) {
  if (!pedido) return false;
  if (pedido.pedido_a_proveedor || (Array.isArray(pedido.ordenes_compra) && pedido.ordenes_compra.length)) return true;
  return Boolean(marcasLocales[String(pedido._id)]);
}

export function rutaPedirAProveedor(pedidoId) {
  return `/admin/pedidos/proveedor?pedido=${encodeURIComponent(pedidoId)}`;
}
