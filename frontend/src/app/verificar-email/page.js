"use client";
import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { API_URL } from "../../lib/api";
import { textoError } from "../../lib/etapa4.mjs";

export default function VerificarEmailPage() {
  return (
    <Suspense fallback={<main className="px-4 py-10 text-center text-sm text-gray-500">Cargando…</main>}>
      <Verificar />
    </Suspense>
  );
}

function Verificar() {
  const token = useSearchParams().get("token") || "";
  const [estado, setEstado] = useState(token ? "verificando" : "sin_token");
  const [mensaje, setMensaje] = useState("");

  useEffect(() => {
    if (!token) return undefined;
    let activa = true;
    fetch(`${API_URL}/auth/verificar-email/confirmar`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    })
      .then(async (r) => {
        const datos = await r.json().catch(() => ({}));
        if (!activa) return;
        setEstado(r.ok ? "ok" : "error");
        setMensaje(r.ok ? datos.mensaje : textoError(datos.detail, "No se pudo verificar el email."));
      })
      .catch(() => {
        if (!activa) return;
        setEstado("error");
        setMensaje("No se pudo conectar con el servidor.");
      });
    return () => {
      activa = false;
    };
  }, [token]);

  return (
    <main className="flex min-h-[60vh] items-center justify-center px-4 py-10">
      <section className="w-full max-w-md rounded-lg bg-white p-6 text-center shadow-md sm:p-8">
        <h1 className="text-2xl font-bold text-gray-900">Verificación de email</h1>
        {estado === "verificando" && <p className="mt-4 text-sm text-gray-600">Verificando…</p>}
        {estado === "sin_token" && <p role="alert" className="mt-4 text-sm text-red-700">El enlace no es válido.</p>}
        {estado === "ok" && <p role="status" className="mt-4 rounded-lg bg-emerald-50 p-3 text-sm text-emerald-800">{mensaje}</p>}
        {estado === "error" && <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{mensaje}</p>}
        <Link href="/pedidos" className="mt-6 inline-block rounded-lg bg-[#28499a] px-4 py-2 text-sm font-semibold text-white">Ir a mis pedidos</Link>
      </section>
    </main>
  );
}
