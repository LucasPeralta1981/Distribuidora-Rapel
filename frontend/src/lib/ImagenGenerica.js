// Imagen genérica R.A.P.E.L por rubro: se muestra cuando el producto no tiene
// foto o la foto del proveedor no carga. Es un SVG en línea (liviano, nítido en
// cualquier tamaño) con un ícono del rubro en el azul de la marca y el isotipo.
import { etiquetaRubro, rubroGenerico } from "./imagenFallback.mjs";

const AZUL = "#243f8c";

// Íconos de trazo en una caja de 100x100 (se ubican centrados arriba).
const ICONOS = {
  herramientas: (
    <path d="M70 18a16 16 0 0 0-20 20L20 68a7 7 0 0 0 10 10l30-30a16 16 0 0 0 20-20l-10 10-9-1-1-9z" />
  ),
  repuestos: (
    <>
      <circle cx="50" cy="50" r="14" />
      <path d="M50 18v10M50 72v10M18 50h10M72 50h10M27 27l7 7M66 66l7 7M27 73l7-7M66 34l7-7" />
      <circle cx="50" cy="50" r="24" />
    </>
  ),
  amortiguador: (
    <>
      <rect x="40" y="46" width="20" height="38" rx="3" />
      <path d="M50 14v32M42 14h16M42 86h16" />
      <path d="M36 24l28 5-28 5 28 5-28 5" />
    </>
  ),
  filtro: (
    <>
      <ellipse cx="50" cy="24" rx="24" ry="7" />
      <path d="M26 24v52c0 4 11 7 24 7s24-3 24-7V24" />
      <path d="M36 32v44M44 33v46M52 33v46M60 32v44" />
    </>
  ),
  correa: (
    <>
      <circle cx="32" cy="62" r="14" />
      <circle cx="70" cy="34" r="10" />
      <path d="M22 52l40-26M42 72l36-30" />
      <circle cx="32" cy="62" r="4" />
      <circle cx="70" cy="34" r="3" />
    </>
  ),
  embrague: (
    <>
      <circle cx="50" cy="50" r="32" />
      <circle cx="50" cy="50" r="9" />
      <circle cx="50" cy="28" r="4" />
      <circle cx="69" cy="61" r="4" />
      <circle cx="31" cy="61" r="4" />
    </>
  ),
  freno: (
    <>
      <circle cx="46" cy="54" r="30" />
      <circle cx="46" cy="54" r="10" />
      <path d="M62 22c12 4 20 14 22 26l-12 4c-2-8-7-14-14-17z" />
    </>
  ),
  bomba: (
    <>
      <path d="M50 16c10 14 20 25 20 38a20 20 0 0 1-40 0c0-13 10-24 20-38z" />
      <path d="M42 58a8 8 0 0 0 8 8" />
    </>
  ),
  junta: (
    <>
      <rect x="16" y="30" width="68" height="40" rx="10" />
      <circle cx="30" cy="50" r="6" />
      <circle cx="50" cy="50" r="6" />
      <circle cx="70" cy="50" r="6" />
    </>
  ),
  rodamiento: (
    <>
      <circle cx="50" cy="50" r="32" />
      <circle cx="50" cy="50" r="14" />
      <circle cx="50" cy="27" r="5" />
      <circle cx="70" cy="39" r="5" />
      <circle cx="70" cy="61" r="5" />
      <circle cx="50" cy="73" r="5" />
      <circle cx="30" cy="61" r="5" />
      <circle cx="30" cy="39" r="5" />
    </>
  ),
  suspension: (
    <>
      <circle cx="34" cy="34" r="12" />
      <path d="M43 43l30 30M66 80l14-14" />
      <path d="M26 26l-8-8" />
    </>
  ),
  iluminacion: (
    <>
      <path d="M50 16a22 22 0 0 0-13 40c3 3 5 7 5 11h16c0-4 2-8 5-11a22 22 0 0 0-13-40z" />
      <path d="M42 76h16M44 84h12" />
    </>
  ),
  electrico: <path d="M56 12L28 56h20l-6 32 30-46H52z" />,
  lubricantes: (
    <>
      <path d="M34 30h30l6 10v42a4 4 0 0 1-4 4H32a4 4 0 0 1-4-4V40z" />
      <path d="M42 30v-10h14v10" />
      <path d="M38 56h22" />
    </>
  ),
  neumaticos: (
    <>
      <circle cx="50" cy="50" r="34" />
      <circle cx="50" cy="50" r="16" />
      <path d="M50 16v8M50 76v8M16 50h8M76 50h8M26 26l6 6M68 68l6 6M26 74l6-6M68 32l6-6" />
    </>
  ),
  grasas: (
    <>
      <path d="M24 34h52l-6 50H30z" />
      <path d="M30 34c0-12 9-18 20-18s20 6 20 18" />
      <path d="M34 52h32" />
    </>
  ),
  refrigerantes: (
    <>
      <path d="M44 18a6 6 0 0 1 12 0v40a14 14 0 1 1-12 0z" />
      <path d="M50 34v32" />
      <path d="M68 26h10M68 38h8M68 50h10" />
    </>
  ),
  urea: (
    <>
      <path d="M26 30h40l10 10v44H26z" />
      <path d="M36 30v-10h16v10" />
      <path d="M51 48c6 8 9 13 9 18a9 9 0 0 1-18 0c0-5 3-10 9-18z" />
    </>
  ),
  revestimientos: (
    <>
      <rect x="20" y="18" width="60" height="64" rx="3" />
      <path d="M32 18v64M44 18v64M56 18v64M68 18v64" />
    </>
  ),
  calzado: (
    <path d="M30 18h22v30l24 12c5 3 8 7 8 12v8H18v-8l4-10V18z M18 72h66" />
  ),
  generico: (
    <>
      <path d="M50 16l32 16v36L50 84 18 68V32z" />
      <path d="M18 32l32 16 32-16M50 48v36" />
    </>
  ),
};

export default function ImagenGenerica({ categoria, nombre, compacta = false, className = "absolute inset-0" }) {
  const clave = rubroGenerico({ categoria, nombre });
  const icono = ICONOS[clave] || ICONOS.generico;
  const etiqueta = etiquetaRubro(clave, categoria);
  return (
    <svg
      viewBox="0 0 200 200"
      role="img"
      aria-label={`${etiqueta}: imagen ilustrativa R.A.P.E.L`}
      data-imagen-generica={clave}
      className={`h-full w-full ${className}`}
      preserveAspectRatio="xMidYMid meet"
    >
      <rect width="200" height="200" fill="#f4f7fb" />
      <circle cx="100" cy={compacta ? 100 : 82} r={compacta ? 70 : 52} fill="#e6ecf6" />
      <g
        transform={compacta ? "translate(45 45) scale(1.1)" : "translate(62 44) scale(0.76)"}
        fill="none"
        stroke={AZUL}
        strokeWidth={compacta ? 6 : 4.5}
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {icono}
      </g>
      {!compacta && (
        <>
          <image href="/rapel-isotipo.webp" x="52" y="146" width="22" height="22" opacity="0.9" />
          <text x="79" y="162" fill={AZUL} fontSize="12.5" fontWeight="700" letterSpacing="1.4" fontFamily="system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif">
            R.A.P.E.L
          </text>
          <text x="100" y="186" textAnchor="middle" fill="#64748b" fontSize="9.5" fontWeight="600" letterSpacing="1.4" fontFamily="system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif">
            {etiqueta.toUpperCase()}
          </text>
        </>
      )}
    </svg>
  );
}
