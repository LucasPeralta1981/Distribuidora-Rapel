"use client";
import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { API_URL } from "../../lib/api";
import CampoPassword from "../../components/CampoPassword";

export default function RestablecerPasswordPage() {
  return (
    <Suspense fallback={<main className="px-4 py-10 text-center text-sm text-gray-500">Cargando…</main>}>
      <Restablecer />
    </Suspense>
  );
}

function Restablecer() {
  const token = useSearchParams().get("token") || "";
  const [nueva, setNueva] = useState("");
  const [repetir, setRepetir] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [listo, setListo] = useState(false);
  const [error, setError] = useState("");

  async function guardar(e) {
    e.preventDefault();
    setError("");
    if (nueva !== repetir) {
      setError("Las contraseñas no coinciden.");
      return;
    }
    setGuardando(true);
    try {
      const r = await fetch(`${API_URL}/auth/restablecer-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, password_nueva: nueva }),
      });
      const datos = await r.json().catch(() => ({}));
      if (!r.ok) {
        const detalle = Array.isArray(datos.detail) ? "La contraseña debe tener al menos 12 caracteres." : datos.detail;
        throw new Error(detalle || "No se pudo actualizar la contraseña.");
      }
      setListo(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setGuardando(false);
    }
  }

  return (
    <main className="flex min-h-[70vh] items-center justify-center px-4 py-10">
      <section aria-labelledby="titulo-restablecer" className="w-full max-w-md rounded-lg bg-white p-6 shadow-md sm:p-8">
        <h1 id="titulo-restablecer" className="text-2xl font-bold text-gray-900">Elegí una nueva contraseña</h1>
        {!token ? (
          <p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
            El enlace no es válido. <Link href="/olvide-password" className="font-semibold underline">Pedí uno nuevo</Link>.
          </p>
        ) : listo ? (
          <div className="mt-4 space-y-4">
            <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">Contraseña actualizada. Ya podés iniciar sesión.</p>
            <Link href="/login" className="block w-full rounded-lg bg-[#28499a] px-4 py-2 text-center text-sm font-semibold text-white hover:bg-[#1f3a7d]">Iniciar sesión</Link>
          </div>
        ) : (
          <form onSubmit={guardar} className="mt-5 space-y-4">
            {error && (
              <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
                {error} {error.includes("venció") && <Link href="/olvide-password" className="font-semibold underline">Pedir otro enlace</Link>}
              </p>
            )}
            <div>
              <label htmlFor="password-nueva" className="block text-sm font-medium text-gray-700">Nueva contraseña (mínimo 12 caracteres)</label>
              <CampoPassword id="password-nueva" required minLength={12} maxLength={128} autoComplete="new-password" value={nueva} onChange={(e) => setNueva(e.target.value)} contenedorClassName="mt-1" className="w-full rounded-lg border border-gray-300 px-3 py-2" />
            </div>
            <div>
              <label htmlFor="password-repetir" className="block text-sm font-medium text-gray-700">Repetir contraseña</label>
              <CampoPassword id="password-repetir" required minLength={12} maxLength={128} autoComplete="new-password" value={repetir} onChange={(e) => setRepetir(e.target.value)} contenedorClassName="mt-1" className="w-full rounded-lg border border-gray-300 px-3 py-2" />
            </div>
            <button disabled={guardando} className="w-full rounded-lg bg-[#28499a] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1f3a7d] disabled:bg-gray-400">
              {guardando ? "Guardando…" : "Guardar contraseña"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
