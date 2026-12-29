"use client";
import { useState } from "react";
import Link from "next/link";
import { API_URL } from "../../lib/api";

const GENERICO =
  "Si el email corresponde a una cuenta registrada con contraseña, te enviamos un enlace para restablecerla. Revisá tu correo (y la carpeta de spam).";

export default function OlvidePasswordPage() {
  const [email, setEmail] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [mensaje, setMensaje] = useState("");
  const [error, setError] = useState("");

  async function enviar(e) {
    e.preventDefault();
    setError("");
    setMensaje("");
    setEnviando(true);
    try {
      const r = await fetch(`${API_URL}/auth/olvide-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim().toLowerCase() }),
      });
      const datos = await r.json().catch(() => ({}));
      if (r.status === 429) throw new Error(datos.detail || "Demasiados intentos. Esperá unos minutos.");
      if (!r.ok && r.status !== 422) throw new Error("No pudimos procesar el pedido. Probá de nuevo más tarde.");
      setMensaje(datos.mensaje || GENERICO);
    } catch (err) {
      setError(err.message);
    } finally {
      setEnviando(false);
    }
  }

  return (
    <main className="flex min-h-[70vh] items-center justify-center px-4 py-10">
      <section aria-labelledby="titulo-olvide" className="w-full max-w-md rounded-lg bg-white p-6 shadow-md sm:p-8">
        <Link href="/login" className="mb-6 inline-block text-sm font-semibold text-gray-600 hover:text-black">← Volver a iniciar sesión</Link>
        <h1 id="titulo-olvide" className="text-2xl font-bold text-gray-900">Olvidé mi contraseña</h1>
        <p className="mt-2 text-sm text-gray-600">Ingresá el email de tu cuenta y te enviamos un enlace para elegir una nueva contraseña. El enlace vence en 1 hora.</p>
        {mensaje ? (
          <p role="status" className="mt-5 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{mensaje}</p>
        ) : (
          <form onSubmit={enviar} className="mt-5 space-y-4">
            {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</p>}
            <label className="block text-sm font-medium text-gray-700">
              Email
              <input type="email" required autoComplete="email" autoCapitalize="none" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2" placeholder="tu@email.com" />
            </label>
            <button disabled={enviando} className="w-full rounded-lg bg-[#243f8c] px-4 py-2 text-sm font-semibold text-white hover:bg-[#1f3a7d] disabled:bg-gray-400">
              {enviando ? "Enviando…" : "Enviarme el enlace"}
            </button>
          </form>
        )}
      </section>
    </main>
  );
}
