"use client";
/* eslint-disable @next/next/no-img-element */
import { useEffect, useState } from "react";
import { API_URL } from "../lib/api";
import { idYoutube } from "../lib/tienda.mjs";
import { IconoPlay } from "./Iconos";
import { Encabezado } from "./SeccionMarcas";

// Videos de uso y presentación. Se oculta si no hay videos o si el backend
// todavía no tiene la ruta /videos/ (404).
export default function SeccionVideos() {
  const [videos, setVideos] = useState([]);

  useEffect(() => {
    let activo = true;
    const controlador = new AbortController();
    fetch(`${API_URL}/videos/`, { signal: controlador.signal })
      .then((respuesta) => (respuesta.ok ? respuesta.json() : []))
      .then((datos) => {
        if (!activo || !Array.isArray(datos)) return;
        setVideos(datos.filter((video) => idYoutube(video?.youtube_id || video?.url)));
      })
      .catch(() => {});
    return () => {
      activo = false;
      controlador.abort();
    };
  }, []);

  if (videos.length === 0) return null;

  return (
    <section aria-labelledby="titulo-videos" className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <Encabezado id="titulo-videos" titulo="Videos" bajada="Conocé cómo funcionan los productos antes de comprarlos." />
      <ul className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {videos.map((video) => (
          <li key={video.id || video.youtube_id}>
            <VideoLiviano id={idYoutube(video.youtube_id || video.url)} titulo={video.titulo} />
          </li>
        ))}
      </ul>
    </section>
  );
}

// "Lite embed": sólo la miniatura; el reproductor de YouTube se carga al hacer clic.
export function VideoLiviano({ id, titulo }) {
  const [reproduciendo, setReproduciendo] = useState(false);
  return (
    <figure className="overflow-hidden rounded-xl border border-slate-200/80 bg-white">
      <div className="relative aspect-video bg-slate-900">
        {reproduciendo ? (
          <iframe
            src={`https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`}
            title={titulo || "Video de YouTube"}
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            allowFullScreen
            className="absolute inset-0 h-full w-full"
          />
        ) : (
          <button
            type="button"
            onClick={() => setReproduciendo(true)}
            className="group absolute inset-0 h-full w-full"
            aria-label={`Reproducir video: ${titulo || "video"}`}
          >
            <img
              src={`https://i.ytimg.com/vi/${id}/hqdefault.jpg`}
              alt=""
              loading="lazy"
              decoding="async"
              className="h-full w-full object-cover opacity-95 transition group-hover:opacity-100"
            />
            <span className="absolute inset-0 flex items-center justify-center">
              <IconoPlay className="h-11 w-16 drop-shadow-lg transition group-hover:scale-110" />
            </span>
          </button>
        )}
      </div>
      {titulo && <figcaption className="px-3.5 py-2.5 text-sm font-medium text-slate-800">{titulo}</figcaption>}
    </figure>
  );
}
