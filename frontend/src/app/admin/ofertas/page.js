"use client";
/* eslint-disable @next/next/no-img-element */
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BuscadorProducto } from "../../../components/BuscadoresAdmin";
import OpcionesCompraAdmin from "../../../components/OpcionesCompraAdmin";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const MAXIMO_BYTES = 4 * 1024 * 1024;
const TIPOS = ["image/jpeg", "image/png", "image/webp"];

const FORMULARIO_VACIO = { titulo: "", enlace: "", desde: "", hasta: "", activa: true };

function hoyArgentina() {
  // Argentina no tiene horario de verano: UTC-3 fijo.
  return new Date(Date.now() - 3 * 60 * 60 * 1000).toISOString().slice(0, 10);
}

function estadoOferta(oferta) {
  const hoy = hoyArgentina();
  if (!oferta.activa) return { texto: "Oculta", clase: "bg-gray-100 text-gray-700" };
  if (oferta.desde && oferta.desde > hoy) return { texto: `Programada desde ${oferta.desde}`, clase: "bg-amber-100 text-amber-800" };
  if (oferta.hasta && oferta.hasta < hoy) return { texto: `Vencida el ${oferta.hasta}`, clase: "bg-red-100 text-red-800" };
  return { texto: "Visible en el inicio", clase: "bg-green-100 text-green-800" };
}

function validarEnlace(enlace) {
  const valor = enlace.trim();
  if (!valor) return true;
  return valor.startsWith("/") && !valor.startsWith("//") && !/\s/.test(valor);
}

export default function AdminOfertasPage() {
  const router = useRouter();
  const [ofertas, setOfertas] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [sinRuta, setSinRuta] = useState(false);
  const [mensaje, setMensaje] = useState(null);
  const [formulario, setFormulario] = useState(FORMULARIO_VACIO);
  const [archivo, setArchivo] = useState(null);
  const [vistaPrevia, setVistaPrevia] = useState("");
  const [subiendo, setSubiendo] = useState(false);
  const [trabajando, setTrabajando] = useState("");
  const [ediciones, setEdiciones] = useState({});

  const solicitud = useCallback(async (ruta, opciones = {}) => {
    const token = localStorage.getItem("token");
    if (!token) throw new Error("La sesión venció. Iniciá sesión nuevamente.");
    const headers = new Headers(opciones.headers || {});
    headers.set("Authorization", `Bearer ${token}`);
    const respuesta = await fetch(`${API_URL}${ruta}`, { ...opciones, headers });
    const datos = await respuesta.json().catch(() => ({}));
    if (respuesta.status === 401) {
      throw new Error("La sesión venció. Iniciá sesión nuevamente.");
    }
    if (!respuesta.ok) {
      const error = new Error(typeof datos.detail === "string" ? datos.detail : "No se pudo completar la acción.");
      error.status = respuesta.status;
      throw error;
    }
    return datos;
  }, []);

  const cargar = useCallback(async () => {
    try {
      const datos = await solicitud("/ofertas/admin");
      setOfertas(Array.isArray(datos) ? datos : []);
      setSinRuta(false);
    } catch (error) {
      if (error.status === 404) {
        setSinRuta(true);
      } else {
        setMensaje({ tipo: "error", texto: error.message });
      }
    } finally {
      setCargando(false);
    }
  }, [solicitud]);

  useEffect(() => {
    const role = localStorage.getItem("userRole") || localStorage.getItem("userTipo");
    if (!role || role.toUpperCase() !== "ADMIN") {
      router.replace("/login");
      return;
    }
    const id = window.setTimeout(() => cargar(), 0);
    return () => window.clearTimeout(id);
  }, [cargar, router]);

  const cambiarArchivo = (nuevo) => {
    if (vistaPrevia) URL.revokeObjectURL(vistaPrevia);
    setVistaPrevia(nuevo ? URL.createObjectURL(nuevo) : "");
    setArchivo(nuevo);
  };

  const elegirArchivo = (evento) => {
    const elegido = evento.target.files?.[0] || null;
    setMensaje(null);
    if (!elegido) {
      cambiarArchivo(null);
      return;
    }
    if (!TIPOS.includes(elegido.type)) {
      setMensaje({ tipo: "error", texto: "Elegí una imagen JPG, PNG o WebP." });
      evento.target.value = "";
      cambiarArchivo(null);
      return;
    }
    if (elegido.size > MAXIMO_BYTES) {
      setMensaje({ tipo: "error", texto: "La imagen supera los 4 MB. Probá con una más liviana." });
      evento.target.value = "";
      cambiarArchivo(null);
      return;
    }
    cambiarArchivo(elegido);
  };

  const subir = async (evento) => {
    evento.preventDefault();
    setMensaje(null);
    if (!archivo) {
      setMensaje({ tipo: "error", texto: "Elegí la imagen de la oferta." });
      return;
    }
    if (!validarEnlace(formulario.enlace)) {
      setMensaje({ tipo: "error", texto: "El enlace tiene que ser de la tienda, por ejemplo /productos/EMYH1350." });
      return;
    }
    if (formulario.desde && formulario.hasta && formulario.desde > formulario.hasta) {
      setMensaje({ tipo: "error", texto: "La fecha 'desde' no puede ser posterior a 'hasta'." });
      return;
    }
    const datos = new FormData();
    datos.append("archivo", archivo);
    if (formulario.titulo.trim()) datos.append("titulo", formulario.titulo.trim());
    if (formulario.enlace.trim()) datos.append("enlace", formulario.enlace.trim());
    if (formulario.desde) datos.append("desde", formulario.desde);
    if (formulario.hasta) datos.append("hasta", formulario.hasta);
    datos.append("activa", formulario.activa ? "true" : "false");

    setSubiendo(true);
    try {
      await solicitud("/ofertas/", { method: "POST", body: datos });
      setFormulario(FORMULARIO_VACIO);
      cambiarArchivo(null);
      evento.target.reset();
      setMensaje({ tipo: "exito", texto: "Oferta publicada." });
      await cargar();
    } catch (error) {
      setMensaje({ tipo: "error", texto: error.message });
    } finally {
      setSubiendo(false);
    }
  };

  const actualizar = async (oferta, cambios, textoExito) => {
    setTrabajando(oferta.id);
    setMensaje(null);
    try {
      await solicitud(`/ofertas/${oferta.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(cambios),
      });
      setMensaje({ tipo: "exito", texto: textoExito });
      setEdiciones((previas) => {
        const copia = { ...previas };
        delete copia[oferta.id];
        return copia;
      });
      await cargar();
    } catch (error) {
      setMensaje({ tipo: "error", texto: error.message });
    } finally {
      setTrabajando("");
    }
  };

  const guardarEdicion = (oferta) => {
    const edicion = ediciones[oferta.id];
    if (!edicion) return;
    if (!validarEnlace(edicion.enlace)) {
      setMensaje({ tipo: "error", texto: "El enlace tiene que ser de la tienda, por ejemplo /productos/EMYH1350." });
      return;
    }
    if (edicion.desde && edicion.hasta && edicion.desde > edicion.hasta) {
      setMensaje({ tipo: "error", texto: "La fecha 'desde' no puede ser posterior a 'hasta'." });
      return;
    }
    actualizar(oferta, {
      titulo: edicion.titulo.trim() || null,
      enlace: edicion.enlace.trim() || null,
      desde: edicion.desde || null,
      hasta: edicion.hasta || null,
    }, "Cambios guardados.");
  };

  const mover = async (indice, direccion) => {
    const destino = indice + direccion;
    if (destino < 0 || destino >= ofertas.length) return;
    const nuevas = [...ofertas];
    [nuevas[indice], nuevas[destino]] = [nuevas[destino], nuevas[indice]];
    setOfertas(nuevas);
    setTrabajando(ofertas[indice].id);
    try {
      await solicitud("/ofertas/orden", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ids: nuevas.map((oferta) => oferta.id) }),
      });
      await cargar();
    } catch (error) {
      setMensaje({ tipo: "error", texto: error.message });
      await cargar();
    } finally {
      setTrabajando("");
    }
  };

  const borrar = async (oferta) => {
    if (!window.confirm(`¿Borrar la oferta${oferta.titulo ? ` "${oferta.titulo}"` : ""}? No se puede deshacer.`)) return;
    setTrabajando(oferta.id);
    setMensaje(null);
    try {
      await solicitud(`/ofertas/${oferta.id}`, { method: "DELETE" });
      setMensaje({ tipo: "exito", texto: "Oferta borrada." });
      await cargar();
    } catch (error) {
      setMensaje({ tipo: "error", texto: error.message });
    } finally {
      setTrabajando("");
    }
  };

  const edicionDe = (oferta) =>
    ediciones[oferta.id] || {
      titulo: oferta.titulo || "",
      enlace: oferta.enlace || "",
      desde: oferta.desde || "",
      hasta: oferta.hasta || "",
    };

  const cambiarEdicion = (oferta, campo, valor) => {
    setEdiciones((previas) => ({ ...previas, [oferta.id]: { ...edicionDe(oferta), [campo]: valor } }));
  };

  const campo = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900";

  return (
    <div className="min-h-screen bg-[#eef3f8] p-4 sm:p-6">
      <div className="mx-auto max-w-6xl">
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold text-[#243f8c] sm:text-3xl">Ofertas del inicio</h1>
            <p className="mt-1 text-sm text-slate-600">
              Placas de ofertas del día o de temporada, como tus estados de WhatsApp. Se muestran arriba de todo en el inicio. En cada placa podés cargar “Opciones de compra” (producto solo o combos) para que aparezca el botón Comprar.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => router.push("/admin/pedidos")} className="rounded-lg bg-[#243f8c] px-4 py-2 font-semibold text-white hover:bg-[#1b3474]">
              Pedidos
            </button>
            <button type="button" onClick={() => router.push("/admin/dashboard")} className="rounded-lg bg-blue-700 px-4 py-2 font-semibold text-white hover:bg-blue-800">
              Resumen
            </button>
            <button type="button" onClick={() => router.push("/")} className="rounded-lg bg-gray-500 px-4 py-2 font-semibold text-white hover:bg-gray-600">
              Ver inicio
            </button>
          </div>
        </div>

        {mensaje && (
          <div role={mensaje.tipo === "error" ? "alert" : "status"} className={`mb-4 rounded-lg p-3 text-sm ${mensaje.tipo === "error" ? "bg-red-100 text-red-800" : "bg-green-100 text-green-800"}`}>
            {mensaje.texto}
          </div>
        )}

        {sinRuta && (
          <div role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            El servidor todavía no tiene activada la función de ofertas. Cuando se actualice el backend vas a poder publicarlas desde acá.
          </div>
        )}

        {/* NUEVA OFERTA */}
        <form onSubmit={subir} className="mb-8 grid gap-5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm md:grid-cols-[220px_1fr]">
          <div>
            <label htmlFor="imagen-oferta" className="mb-2 block text-sm font-semibold text-slate-800">Imagen *</label>
            <div className="flex aspect-[9/16] w-full items-center justify-center overflow-hidden rounded-lg border-2 border-dashed border-slate-300 bg-slate-50">
              {vistaPrevia ? (
                <img src={vistaPrevia} alt="Vista previa de la oferta" className="h-full w-full object-contain" />
              ) : (
                <span className="px-4 text-center text-xs text-slate-500">Vista previa (vertical o cuadrada, como un estado)</span>
              )}
            </div>
            <input
              id="imagen-oferta"
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={elegirArchivo}
              className="mt-3 block w-full text-sm text-slate-700 file:mr-3 file:rounded-lg file:border-0 file:bg-[#243f8c] file:px-3 file:py-2 file:font-semibold file:text-white"
            />
            <p className="mt-1 text-xs text-slate-500">JPG, PNG o WebP, hasta 4 MB.</p>
          </div>

          <div className="grid content-start gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label htmlFor="titulo-oferta" className="mb-1 block text-sm font-semibold text-slate-800">Título (opcional)</label>
              <input id="titulo-oferta" maxLength={120} value={formulario.titulo} onChange={(e) => setFormulario({ ...formulario, titulo: e.target.value })} placeholder="Juego de llaves de impacto" className={campo} />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="enlace-oferta" className="mb-1 block text-sm font-semibold text-slate-800">Enlace al tocar (opcional)</label>
              <input id="enlace-oferta" value={formulario.enlace} onChange={(e) => setFormulario({ ...formulario, enlace: e.target.value })} placeholder="/productos/EMYH1350 o /productos?categoria=Herramientas" className={campo} />
              <p className="mt-1 text-xs text-slate-500">Copiá la dirección desde la tienda, a partir de la barra. Ej.: /productos/EMYH1350</p>
              <label htmlFor="producto-oferta" className="mb-1 mt-3 block text-xs font-semibold text-slate-700">…o elegí el producto del catálogo</label>
              <BuscadorProducto
                id="producto-oferta"
                alElegir={(p) => setFormulario((f) => ({ ...f, enlace: `/productos/${encodeURIComponent(p.codigo)}`, titulo: f.titulo.trim() ? f.titulo : String(p.nombre || "").slice(0, 120) }))}
                className={campo}
              />
            </div>
            <div>
              <label htmlFor="desde-oferta" className="mb-1 block text-sm font-semibold text-slate-800">Mostrar desde</label>
              <input id="desde-oferta" type="date" value={formulario.desde} onChange={(e) => setFormulario({ ...formulario, desde: e.target.value })} className={campo} />
            </div>
            <div>
              <label htmlFor="hasta-oferta" className="mb-1 block text-sm font-semibold text-slate-800">Mostrar hasta</label>
              <input id="hasta-oferta" type="date" value={formulario.hasta} onChange={(e) => setFormulario({ ...formulario, hasta: e.target.value })} className={campo} />
            </div>
            <p className="text-xs text-slate-500 sm:col-span-2">Sin fechas, la oferta queda visible hasta que la ocultes o la borres.</p>
            <label className="flex items-center gap-2 text-sm font-semibold text-slate-800 sm:col-span-2">
              <input type="checkbox" checked={formulario.activa} onChange={(e) => setFormulario({ ...formulario, activa: e.target.checked })} className="h-4 w-4" />
              Publicar ya (si la destildás, queda guardada pero oculta)
            </label>
            <button type="submit" disabled={subiendo || sinRuta} className="rounded-lg bg-[#243f8c] px-5 py-3 font-semibold text-white transition hover:bg-[#1b3474] disabled:cursor-not-allowed disabled:bg-gray-400 sm:col-span-2">
              {subiendo ? "Subiendo..." : "Publicar oferta"}
            </button>
          </div>
        </form>

        {/* LISTADO */}
        <h2 className="mb-3 text-xl font-bold text-slate-900">Ofertas cargadas</h2>
        {cargando ? (
          <p className="text-slate-500">Cargando ofertas…</p>
        ) : ofertas.length === 0 ? (
          <p className="rounded-xl border border-slate-200 bg-white p-5 text-sm text-slate-600">Todavía no hay ofertas cargadas.</p>
        ) : (
          <ul className="space-y-4">
            {ofertas.map((oferta, indice) => {
              const estado = estadoOferta(oferta);
              const edicion = edicionDe(oferta);
              const ocupado = trabajando === oferta.id;
              return (
                <li key={oferta.id} className="grid gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-[120px_1fr]">
                  <div className="flex items-start justify-center">
                    <img src={`${API_URL}${oferta.imagen_url}`} alt={oferta.titulo || "Oferta"} className="max-h-48 w-full rounded-lg bg-slate-50 object-contain" loading="lazy" />
                  </div>
                  <div className="grid gap-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-bold text-slate-500">#{indice + 1}</span>
                      <span className={`rounded-full px-3 py-1 text-xs font-semibold ${estado.clase}`}>{estado.texto}</span>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <input aria-label="Título" maxLength={120} value={edicion.titulo} onChange={(e) => cambiarEdicion(oferta, "titulo", e.target.value)} placeholder="Título (opcional)" className={campo} />
                      <input aria-label="Enlace" value={edicion.enlace} onChange={(e) => cambiarEdicion(oferta, "enlace", e.target.value)} placeholder="/productos/CODIGO" className={campo} />
                      <label className="text-xs font-semibold text-slate-600">Desde
                        <input type="date" value={edicion.desde} onChange={(e) => cambiarEdicion(oferta, "desde", e.target.value)} className={campo + " mt-1"} />
                      </label>
                      <label className="text-xs font-semibold text-slate-600">Hasta
                        <input type="date" value={edicion.hasta} onChange={(e) => cambiarEdicion(oferta, "hasta", e.target.value)} className={campo + " mt-1"} />
                      </label>
                    </div>
                    <OpcionesCompraAdmin
                      key={oferta.id}
                      oferta={oferta}
                      solicitud={solicitud}
                      deshabilitado={ocupado}
                      alGuardar={(nuevas) => setOfertas((previas) => previas.map((o) => (o.id === oferta.id ? { ...o, opciones: nuevas } : o)))}
                    />
                    <div className="flex flex-wrap gap-2">
                      {ediciones[oferta.id] && (
                        <button type="button" disabled={ocupado} onClick={() => guardarEdicion(oferta)} className="rounded-lg bg-[#243f8c] px-3 py-2 text-sm font-semibold text-white hover:bg-[#1b3474] disabled:bg-gray-400">
                          Guardar cambios
                        </button>
                      )}
                      <button type="button" disabled={ocupado} onClick={() => actualizar(oferta, { activa: !oferta.activa }, oferta.activa ? "Oferta ocultada." : "Oferta publicada.")} className="rounded-lg border border-[#243f8c] px-3 py-2 text-sm font-semibold text-[#243f8c] hover:bg-blue-50 disabled:opacity-50">
                        {oferta.activa ? "Ocultar" : "Publicar"}
                      </button>
                      <button type="button" disabled={ocupado || indice === 0} onClick={() => mover(indice, -1)} aria-label="Subir en el orden" className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40">
                        ↑ Subir
                      </button>
                      <button type="button" disabled={ocupado || indice === ofertas.length - 1} onClick={() => mover(indice, 1)} aria-label="Bajar en el orden" className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-40">
                        ↓ Bajar
                      </button>
                      <button type="button" disabled={ocupado} onClick={() => borrar(oferta)} className="rounded-lg border border-red-200 px-3 py-2 text-sm font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50">
                        Borrar
                      </button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
