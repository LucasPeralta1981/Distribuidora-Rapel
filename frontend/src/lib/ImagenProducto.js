import Image from "next/image";

export default function ImagenProducto({
  src,
  alt,
  sizes = "(max-width: 768px) 100vw, 33vw",
  className = "absolute inset-0",
  padding = "p-5",
}) {
  const tieneImagen =
    typeof src === "string" &&
    (src.startsWith("https://") || src.startsWith("http://") || src.startsWith("/"));

  if (tieneImagen) {
    return (
      <Image
        src={src}
        alt={alt || "Producto R.A.P.E.L"}
        fill
        unoptimized
        sizes={sizes}
        className={`object-contain ${padding} ${className}`}
      />
    );
  }

  return (
    <div
      role="img"
      aria-label={"Imagen de " + (alt || "producto R.A.P.E.L")}
      className={"absolute inset-0 flex items-center justify-center overflow-hidden bg-gradient-to-br from-slate-100 via-white to-slate-200 " + className}
    >
      <div aria-hidden="true" className="absolute -right-10 -top-10 h-44 w-44 rounded-full border-[22px] border-white/60" />
      <div aria-hidden="true" className="absolute -bottom-16 -left-8 h-48 w-48 rounded-full border-[26px] border-white/50" />
      <div className="relative flex max-w-[84%] flex-col items-center text-center">
        <div className="mb-2 flex h-12 w-12 items-center justify-center rounded-xl border border-white bg-white/80 text-slate-700 shadow-sm">
          <svg aria-hidden="true" viewBox="0 0 48 48" className="h-7 w-7" fill="none">
            <path d="M30.7 8.5a11.3 11.3 0 0 0-13.9 13.9L7.2 32a5 5 0 0 0 7.1 7.1l9.6-9.6a11.3 11.3 0 0 0 13.9-13.9l-7.1 7.1-7.1-1.4-1.4-7.1 8.5-5.7Z" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
            <circle cx="11.8" cy="34.5" r="1.5" fill="currentColor" />
          </svg>
        </div>
        <span className="line-clamp-2 text-xs font-semibold text-slate-600">{alt || "Producto R.A.P.E.L"}</span>
        <span className="mt-1 text-[10px] font-semibold uppercase tracking-[0.2em] text-slate-400">Imagen no disponible</span>
      </div>
    </div>
  );
}
