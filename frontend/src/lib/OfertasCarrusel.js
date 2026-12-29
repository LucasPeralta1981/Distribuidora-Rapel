"use client";
/* eslint-disable @next/next/no-img-element */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import Aviso from "../components/Aviso";
import { API_URL } from "./api";
import { agregarComboAlCarrito } from "./carrito";
import { detalleItems, fechaCorta, mensajeWhatsAppOferta, opcionesPublicas, textoBotonComprar } from "./combos.mjs";
import { useConfiguracionPublica } from "./configuracion";
import { enlaceWhatsAppA } from "./tienda.mjs";

const INTERVALO_MS = 5000;

function urlImagen(oferta) {
  const ruta = oferta?.imagen_url || "";
  if (ruta.startsWith("https://") || ruta.startsWith("http://")) return ruta;
  return API_URL.replace(/\/$/, "") + ruta;
}

function enlaceInterno(enlace) {
  return typeof enlace === "string" && enlace.startsWith("/") && !enlace.startsWith("//");
}

// Carga las ofertas públicas. Cualquier error (incluido un 404 mientras el
// backend no tenga la ruta) devuelve una lista vacía: la sección no se muestra.
async function cargarOfertas(signal) {
  try {
    const respuesta = await fetch(`${API_URL}/ofertas/`, { signal });
    if (!respuesta.ok) return [];
    const datos = await respuesta.json().catch(() => []);
    return Array.isArray(datos) ? datos.filter((oferta) => oferta && oferta.id && oferta.imagen_url) : [];
  } catch {
    return [];
  }
}

// Botones de compra de una oferta: uno por opción (sólo la grasa, combo 1, combo 2...)
// y siempre "Consultá por WhatsApp". El precio que vale es el del servidor.
function OpcionesDeCompra({ oferta, agregando, alComprar, whatsapp }) {
  const opciones = opcionesPublicas(oferta);
  return (
    <div className="mt-3 grid gap-2">
      {opciones.map((opcion) => {
        const ocupado = agregando === opcion.id;
        const detalle = detalleItems(opcion.items);
        return (
          <div key={opcion.id} className="rounded-xl border border-slate-200 bg-white p-2.5 shadow-sm">
            <p className="text-sm font-semibold leading-snug text-slate-900">{opcion.nombre}</p>
            {detalle && <p className="mt-0.5 text-xs leading-snug text-slate-500">{detalle}</p>}
            <button
              type="button"
              onClick={() => alComprar(oferta, opcion)}
              disabled={Boolean(agregando)}
              aria-label={`${textoBotonComprar(opcion)}: ${opcion.nombre}`}
              className="mt-2 w-full rounded-lg bg-[#243f8c] px-3 py-2.5 text-sm font-bold text-white transition hover:bg-[#1b3474] disabled:cursor-wait disabled:opacity-70"
            >
              {ocupado ? "Agregando…" : textoBotonComprar(opcion)}
            </button>
            {opcion.hasta && <p className="mt-1 text-center text-[11px] text-slate-500">Válido hasta el {fechaCorta(opcion.hasta)}</p>}
          </div>
        );
      })}
      <a
        href={enlaceWhatsAppA(whatsapp, mensajeWhatsAppOferta(oferta))}
        target="_blank"
        rel="noopener noreferrer"
        className="block rounded-lg border border-green-600 px-3 py-2 text-center text-sm font-semibold text-green-700 transition hover:bg-green-50"
      >
        Consultá por WhatsApp
      </a>
    </div>
  );
}

export default function OfertasCarrusel() {
  const router = useRouter();
  const configuracion = useConfiguracionPublica();
  const [agregando, setAgregando] = useState("");
  const [aviso, setAviso] = useState(null);
  const cerrarAviso = useCallback(() => setAviso(null), []);
  const [ofertas, setOfertas] = useState([]);
  const [actual, setActual] = useState(0);
  const [desbordado, setDesbordado] = useState(false);
  const [pausado, setPausado] = useState(false);
  const pistaRef = useRef(null);

  useEffect(() => {
    let activo = true;
    const controlador = new AbortController();
    const timeoutId = window.setTimeout(() => controlador.abort(), 8000);
    cargarOfertas(controlador.signal).then((datos) => {
      window.clearTimeout(timeoutId);
      if (activo) setOfertas(datos);
    });
    return () => {
      activo = false;
      window.clearTimeout(timeoutId);
      controlador.abort();
    };
  }, []);

  const slides = useCallback(() => {
    const pista = pistaRef.current;
    return pista ? Array.from(pista.querySelectorAll("[data-slide]")) : [];
  }, []);

  // Último índice al que tiene sentido desplazarse (cuando se ven varias a la vez).
  const ultimoIndice = useCallback(() => {
    const pista = pistaRef.current;
    const elementos = slides();
    if (!pista || elementos.length === 0) return 0;
    const maximo = pista.scrollWidth - pista.clientWidth;
    const inicio = elementos[0].offsetLeft;
    const indice = elementos.findIndex((el) => el.offsetLeft - inicio >= maximo - 2);
    return indice === -1 ? elementos.length - 1 : indice;
  }, [slides]);

  const irA = useCallback((indice) => {
    const pista = pistaRef.current;
    const elementos = slides();
    if (!pista || elementos.length === 0) return;
    const limite = ultimoIndice();
    const destino = indice > limite ? 0 : indice < 0 ? limite : indice;
    pista.scrollTo({
      left: elementos[destino].offsetLeft - elementos[0].offsetLeft,
      behavior: "smooth",
    });
  }, [slides, ultimoIndice]);

  // Índice visible según el desplazamiento (sirve también para el swipe nativo).
  const alDesplazar = useCallback(() => {
    const pista = pistaRef.current;
    const elementos = slides();
    if (!pista || elementos.length === 0) return;
    const inicio = elementos[0].offsetLeft;
    let mejor = 0;
    let distancia = Infinity;
    elementos.forEach((el, i) => {
      const d = Math.abs(el.offsetLeft - inicio - pista.scrollLeft);
      if (d < distancia) {
        distancia = d;
        mejor = i;
      }
    });
    if (pista.scrollLeft >= pista.scrollWidth - pista.clientWidth - 2) {
      mejor = Math.max(mejor, ultimoIndice());
    }
    setActual(mejor);
  }, [slides, ultimoIndice]);

  // Detecta si hay más ofertas de las que entran en pantalla.
  useEffect(() => {
    const pista = pistaRef.current;
    if (!pista) return;
    const medir = () => setDesbordado(pista.scrollWidth > pista.clientWidth + 2);
    medir();
    const observador = new ResizeObserver(medir);
    observador.observe(pista);
    return () => observador.disconnect();
  }, [ofertas]);

  // Avance automático cada 5 s (se pausa al pasar el mouse, al tocar o con foco).
  useEffect(() => {
    if (!desbordado || pausado) return;
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const id = window.setInterval(() => irA(actual + 1), INTERVALO_MS);
    return () => window.clearInterval(id);
  }, [actual, desbordado, pausado, irA]);

  const comprar = useCallback(async (oferta, opcion) => {
    setAgregando(opcion.id);
    setAviso(null);
    try {
      const ok = await agregarComboAlCarrito(oferta.id, opcion.id, 1);
      if (!ok) {
        router.push("/login");
        return;
      }
      setAviso({ tipo: "exito", texto: `${opcion.nombre} se agregó al carrito.`, enlace: { href: "/carrito", texto: "Ver carrito" } });
    } catch (error) {
      setAviso({ tipo: "error", texto: error.message || "No se pudo agregar el combo." });
    } finally {
      setAgregando("");
    }
  }, [router]);

  if (ofertas.length === 0) return null;

  return (
    <section aria-labelledby="titulo-ofertas" className="bg-transparent">
      <div className="mx-auto max-w-7xl px-4 pb-2 pt-10 sm:px-6">
        <div className="mb-4 flex items-end justify-between gap-4">
          <h2 id="titulo-ofertas" className="text-xl font-bold text-slate-900 sm:text-2xl">
            Ofertas del día
          </h2>
          {desbordado && (
            <div className="hidden gap-2 sm:flex">
              <button
                type="button"
                onClick={() => irA(actual - 1)}
                aria-label="Oferta anterior"
                className="flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 bg-white text-lg text-[#243f8c] shadow-sm transition hover:border-[#243f8c]"
              >
                ‹
              </button>
              <button
                type="button"
                onClick={() => irA(actual + 1)}
                aria-label="Oferta siguiente"
                className="flex h-8 w-8 items-center justify-center rounded-full border border-slate-200 bg-white text-lg text-[#243f8c] shadow-sm transition hover:border-[#243f8c]"
              >
                ›
              </button>
            </div>
          )}
        </div>

        <div
          className="relative"
          onMouseEnter={() => setPausado(true)}
          onMouseLeave={() => setPausado(false)}
          onFocusCapture={() => setPausado(true)}
          onBlurCapture={() => setPausado(false)}
          onTouchStart={() => setPausado(true)}
          onTouchEnd={() => window.setTimeout(() => setPausado(false), INTERVALO_MS)}
        >
          <div
            ref={pistaRef}
            onScroll={alDesplazar}
            role="region"
            aria-roledescription="carrusel"
            aria-label="Ofertas del día"
            className="flex snap-x snap-mandatory gap-4 overflow-x-auto scroll-smooth pb-3 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          >
            {ofertas.map((oferta, i) => {
              const alt = oferta.titulo || `Oferta ${i + 1} de R.A.P.E.L`;
              const imagen = (
                <img
                  src={urlImagen(oferta)}
                  alt={alt}
                  width={oferta.ancho || undefined}
                  height={oferta.alto || undefined}
                  loading={i < 2 ? "eager" : "lazy"}
                  decoding="async"
                  draggable={false}
                  className="mx-auto block h-auto max-h-[72vh] w-auto max-w-full rounded-xl object-contain shadow-md"
                />
              );
              return (
                <div
                  key={oferta.id}
                  data-slide
                  aria-roledescription="oferta"
                  aria-label={`${i + 1} de ${ofertas.length}`}
                  className="flex shrink-0 basis-[86%] snap-start flex-col items-stretch justify-start sm:basis-[46%] lg:basis-[23.5%]"
                >
                  {enlaceInterno(oferta.enlace) ? (
                    <Link
                      href={oferta.enlace}
                      className="block rounded-xl transition hover:-translate-y-0.5 hover:opacity-95 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#243f8c]"
                    >
                      {imagen}
                    </Link>
                  ) : (
                    imagen
                  )}
                  {opcionesPublicas(oferta).length > 0 && (
                    <OpcionesDeCompra
                      oferta={oferta}
                      agregando={agregando}
                      alComprar={comprar}
                      whatsapp={configuracion.whatsapp_numero}
                    />
                  )}
                </div>
              );
            })}
          </div>

          {desbordado && (
            <>
              <button
                type="button"
                onClick={() => irA(actual - 1)}
                aria-label="Oferta anterior"
                className="absolute left-1 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full bg-[#243f8c]/85 text-xl font-bold text-white shadow sm:hidden"
              >
                ‹
              </button>
              <button
                type="button"
                onClick={() => irA(actual + 1)}
                aria-label="Oferta siguiente"
                className="absolute right-1 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full bg-[#243f8c]/85 text-xl font-bold text-white shadow sm:hidden"
              >
                ›
              </button>
            </>
          )}
        </div>

        {desbordado && (
          <div className="mt-2 flex justify-center gap-2" aria-label="Elegir oferta">
            {ofertas.map((oferta, i) => (
              <button
                key={oferta.id}
                type="button"
                onClick={() => irA(Math.min(i, ultimoIndice()))}
                aria-label={`Ver oferta ${i + 1}`}
                aria-current={i === actual ? "true" : undefined}
                className={`h-2.5 rounded-full transition-all ${i === actual ? "w-6 bg-[#243f8c]" : "w-2.5 bg-[#243f8c]/30 hover:bg-[#243f8c]/60"}`}
              />
            ))}
          </div>
        )}
      </div>
      <Aviso aviso={aviso} onCerrar={cerrarAviso} />
    </section>
  );
}
