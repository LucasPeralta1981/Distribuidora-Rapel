"use client";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { esAdminLocal, faltaEnServidor, mensajeError, pedidoAdmin } from "../../../lib/admin";
import { olvidarConfiguracionPublica } from "../../../lib/configuracion";
import { enlaceWhatsAppA, idYoutube, normalizarConfiguracion, soloDigitos } from "../../../lib/tienda.mjs";
import { VideoLiviano } from "../../../components/SeccionVideos";

export default function AdminConfiguracionPage() {
  const router = useRouter();
  useEffect(() => {
    if (!esAdminLocal()) router.replace("/login");
  }, [router]);

  return (
    <main className="mx-auto max-w-5xl px-4 py-6 sm:px-6">
      <h1 className="text-2xl font-bold text-slate-900">WhatsApp y videos</h1>
      <p className="mt-1 text-sm text-slate-500">Botón flotante de WhatsApp y videos de productos que se muestran en el inicio.</p>
      <ConfigWhatsApp />
      <GestionVideos />
    </main>
  );
}

function Aviso({ aviso }) {
  if (!aviso) return null;
  const estilos = {
    error: "border-red-200 bg-red-50 text-red-800",
    info: "border-amber-200 bg-amber-50 text-amber-900",
    exito: "border-emerald-200 bg-emerald-50 text-emerald-800",
  };
  return <p role={aviso.tipo === "error" ? "alert" : "status"} className={`mt-3 rounded-lg border px-3 py-2 text-sm ${estilos[aviso.tipo]}`}>{aviso.texto}</p>;
}

const AVISO_REDEPLOY = "El servidor todavía no tiene esta función: hay que redesplegar el backend (ver deploy_backend.md). Mientras tanto, la tienda muestra el botón activo con el número por defecto.";

function ConfigWhatsApp() {
  const [datos, setDatos] = useState(normalizarConfiguracion(null));
  const [aviso, setAviso] = useState(null);
  const [guardando, setGuardando] = useState(false);
  const [disponible, setDisponible] = useState(true);

  useEffect(() => {
    let activo = true;
    pedidoAdmin("/configuracion/").then((resultado) => {
      if (!activo) return;
      if (resultado.ok) setDatos(normalizarConfiguracion(resultado.datos));
      else if (faltaEnServidor(resultado.status)) {
        setDisponible(false);
        setAviso({ tipo: "info", texto: AVISO_REDEPLOY });
      } else setAviso({ tipo: "error", texto: mensajeError(resultado, "No se pudo leer la configuración.") });
    });
    return () => {
      activo = false;
    };
  }, []);

  async function guardar(evento) {
    evento.preventDefault();
    if (soloDigitos(datos.whatsapp_numero).length < 8) {
      setAviso({ tipo: "error", texto: "Ingresá el número con código de país, por ejemplo 5492494318727." });
      return;
    }
    setGuardando(true);
    const resultado = await pedidoAdmin("/configuracion/", {
      method: "PATCH",
      body: JSON.stringify({
        whatsapp_activo: datos.whatsapp_activo,
        whatsapp_numero: datos.whatsapp_numero,
        whatsapp_mensaje: datos.whatsapp_mensaje,
      }),
    });
    setGuardando(false);
    if (resultado.ok) {
      olvidarConfiguracionPublica();
      setDatos(normalizarConfiguracion(resultado.datos.configuracion));
      setAviso({ tipo: "exito", texto: "Cambios guardados. Ya se ven en la tienda." });
    } else if (faltaEnServidor(resultado.status)) {
      setDisponible(false);
      setAviso({ tipo: "info", texto: AVISO_REDEPLOY });
    } else {
      setAviso({ tipo: "error", texto: mensajeError(resultado) });
    }
  }

  return (
    <form onSubmit={guardar} className="tarjeta mt-6 p-5" aria-labelledby="titulo-wa">
      <h2 id="titulo-wa" className="text-lg font-bold text-slate-900">Botón flotante de WhatsApp</h2>
      <p className="mt-1 text-sm text-slate-500">Aparece abajo a la derecha en todas las páginas de la tienda, aunque el cliente no haya iniciado sesión.</p>

      <label className="mt-4 flex items-center gap-2 text-sm font-medium text-slate-800">
        <input
          type="checkbox"
          checked={datos.whatsapp_activo}
          onChange={(e) => setDatos((d) => ({ ...d, whatsapp_activo: e.target.checked }))}
          className="h-4 w-4 accent-[#25D366]"
        />
        Mostrar el botón de WhatsApp
      </label>

      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-xs font-medium text-slate-600">
          Número (con código de país, sin espacios)
          <input value={datos.whatsapp_numero} onChange={(e) => setDatos((d) => ({ ...d, whatsapp_numero: e.target.value }))} className="campo text-sm" inputMode="tel" placeholder="5492494318727" />
        </label>
        <label className="grid gap-1 text-xs font-medium text-slate-600">
          Mensaje prellenado
          <input value={datos.whatsapp_mensaje} onChange={(e) => setDatos((d) => ({ ...d, whatsapp_mensaje: e.target.value }))} className="campo text-sm" maxLength={300} />
        </label>
      </div>
      <p className="mt-2 text-xs text-slate-500">
        Probar enlace:{" "}
        <a href={enlaceWhatsAppA(datos.whatsapp_numero, datos.whatsapp_mensaje)} target="_blank" rel="noopener noreferrer" className="text-[#28499a] underline">
          {enlaceWhatsAppA(datos.whatsapp_numero)}
        </a>
      </p>
      <Aviso aviso={aviso} />
      <button type="submit" disabled={guardando || !disponible} className="btn btn-primario mt-4">{guardando ? "Guardando…" : "Guardar"}</button>
    </form>
  );
}

function GestionVideos() {
  const [videos, setVideos] = useState([]);
  const [titulo, setTitulo] = useState("");
  const [url, setUrl] = useState("");
  const [aviso, setAviso] = useState(null);
  const [trabajando, setTrabajando] = useState(false);
  const [disponible, setDisponible] = useState(true);

  const cargar = useCallback(async () => {
    const resultado = await pedidoAdmin("/videos/");
    if (resultado.ok && Array.isArray(resultado.datos)) setVideos(resultado.datos);
    else if (faltaEnServidor(resultado.status)) {
      setDisponible(false);
      setAviso({ tipo: "info", texto: "El servidor todavía no tiene la función de videos: hay que redesplegar el backend. En la tienda la sección queda oculta." });
    }
  }, []);

  useEffect(() => {
    const id = window.setTimeout(cargar, 0);
    return () => window.clearTimeout(id);
  }, [cargar]);

  async function agregar(evento) {
    evento.preventDefault();
    if (!titulo.trim() || !idYoutube(url)) {
      setAviso({ tipo: "error", texto: "Completá el título y pegá un enlace de YouTube válido." });
      return;
    }
    setTrabajando(true);
    const resultado = await pedidoAdmin("/videos/", { method: "POST", body: JSON.stringify({ titulo: titulo.trim(), url: url.trim() }) });
    setTrabajando(false);
    if (resultado.ok) {
      setTitulo("");
      setUrl("");
      setAviso({ tipo: "exito", texto: "Video agregado. Ya aparece en el inicio." });
      cargar();
    } else if (faltaEnServidor(resultado.status)) {
      setDisponible(false);
    } else {
      setAviso({ tipo: "error", texto: mensajeError(resultado, "No se pudo agregar el video.") });
    }
  }

  async function borrar(video) {
    if (!window.confirm(`¿Borrar el video "${video.titulo}"?`)) return;
    const resultado = await pedidoAdmin(`/videos/${video.id}`, { method: "DELETE" });
    if (resultado.ok) {
      setAviso({ tipo: "exito", texto: "Video borrado." });
      cargar();
    } else setAviso({ tipo: "error", texto: mensajeError(resultado, "No se pudo borrar el video.") });
  }

  const vistaPrevia = idYoutube(url);

  return (
    <section className="tarjeta mt-6 p-5" aria-labelledby="titulo-videos-admin">
      <h2 id="titulo-videos-admin" className="text-lg font-bold text-slate-900">Videos de productos</h2>
      <p className="mt-1 text-sm text-slate-500">Pegá enlaces de YouTube. En la tienda se ve solo la miniatura y el video carga cuando el cliente hace clic (la página no se pone pesada). Si no hay videos, la sección no aparece.</p>

      <form onSubmit={agregar} className="mt-4 grid gap-3 sm:grid-cols-[1fr_1.3fr_auto] sm:items-end">
        <label className="grid gap-1 text-xs font-medium text-slate-600">
          Título
          <input value={titulo} onChange={(e) => setTitulo(e.target.value)} maxLength={120} className="campo text-sm" placeholder="Ej.: Llave de impacto EMTOP en uso" />
        </label>
        <label className="grid gap-1 text-xs font-medium text-slate-600">
          Enlace de YouTube
          <input value={url} onChange={(e) => setUrl(e.target.value)} className="campo text-sm" placeholder="https://www.youtube.com/watch?v=…" />
        </label>
        <button type="submit" disabled={trabajando || !disponible} className="btn btn-primario">{trabajando ? "Agregando…" : "Agregar video"}</button>
      </form>
      {url && (
        <p className={`mt-1 text-xs ${vistaPrevia ? "text-emerald-700" : "text-red-700"}`}>
          {vistaPrevia ? `Enlace válido (video ${vistaPrevia}).` : "Ese enlace no parece de YouTube."}
        </p>
      )}
      <Aviso aviso={aviso} />

      {videos.length > 0 ? (
        <ul className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {videos.map((video) => (
            <li key={video.id} className="space-y-2">
              <VideoLiviano id={video.youtube_id} titulo={video.titulo} />
              <button type="button" onClick={() => borrar(video)} className="btn btn-peligro btn-sm">Borrar</button>
            </li>
          ))}
        </ul>
      ) : (
        disponible && <p className="mt-4 text-sm text-slate-500">Todavía no hay videos cargados.</p>
      )}
    </section>
  );
}
