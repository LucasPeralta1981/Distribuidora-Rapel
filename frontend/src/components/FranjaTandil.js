import Image from "next/image";
import Link from "next/link";

// Franja institucional sutil: "Llegamos a Tandil". Fondo claro para que se lea
// bien en celular; la foto del caminante queda suave a la derecha.
export default function FranjaTandil() {
  return (
    <section aria-labelledby="titulo-tandil" className="mx-auto max-w-7xl px-4 pt-12 sm:px-6">
      <div className="relative isolate overflow-hidden rounded-2xl border border-slate-200/80 bg-white">
        {/* Celular: la foto arriba, en una franja baja y clara */}
        <div className="relative h-36 sm:hidden">
          <Image
            src="/caminante-tandil.webp"
            alt="Caminante pisando el logo de R.A.P.E.L en las sierras"
            fill
            sizes="100vw"
            className="object-cover object-[55%_55%] opacity-100"
          />
          <div aria-hidden="true" className="absolute inset-0 bg-gradient-to-b from-white/0 via-white/10 to-white" />
        </div>

        {/* Tablet y escritorio: foto de fondo con velo claro desde la izquierda */}
        <Image
          src="/caminante-tandil.webp"
          alt=""
          fill
          sizes="(max-width: 1280px) 100vw, 1280px"
          className="-z-20 hidden object-cover object-[70%_55%] sm:block"
        />
        <div aria-hidden="true" className="absolute inset-0 -z-10 hidden bg-gradient-to-r from-white/95 via-white/60 to-white/0 sm:block" />

        <div className="px-5 pb-6 pt-1 sm:max-w-[34rem] sm:px-10 sm:py-12">
          <p className="text-xs font-semibold uppercase tracking-[0.18em] text-[#243f8c]">Soluciones para su actividad</p>
          <h2 id="titulo-tandil" className="mt-2 text-2xl font-extrabold text-slate-900 sm:text-3xl">
            Llegamos a Tandil
          </h2>
          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2">
            <p className="text-base text-slate-700">
              R.A.P.E.L trae las herramientas EMTOP a tu actividad.
            </p>
            <Image src="/marcas/emtop.webp" alt="EMTOP" width={88} height={15} className="h-[15px] w-auto" />
          </div>
          <p className="mt-2 text-sm text-slate-500">
            Herramientas, lubricantes y neumáticos para el campo, el taller y la ciudad.
          </p>
          <Link href="/productos?marca=EMTOP" className="btn btn-primario btn-sm mt-5">
            Ver herramientas EMTOP
          </Link>
        </div>
      </div>
    </section>
  );
}
