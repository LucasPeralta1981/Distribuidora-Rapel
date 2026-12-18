"use client";
import { useState } from "react";
import Link from "next/link";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function RegistroPage() {
  const [nombre, setNombre] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [telefono, setTelefono] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [registrado, setRegistrado] = useState(false);

  const handleRegistro = async (e) => {
    e.preventDefault();
    setError("");

    if (!nombre.trim() || !email.trim() || !password || !telefono.trim()) {
      setError("Por favor, completá todos los campos obligatorios");
      return;
    }

    if (password.length < 6) {
      setError("La contraseña debe tener al menos 6 caracteres");
      return;
    }

    setLoading(true);
    const payload = {
      nombre: nombre.trim(),
      email: email.trim().toLowerCase(),
      telefono: telefono.trim(),
      password
    };

    try {
      const res = await fetch(`${API_URL}/auth/registro`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        const mensajeError = data.detail || data.message || data.error || "No se pudo crear la cuenta.";
        throw new Error(mensajeError);
      }

      setRegistrado(true);

    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  if (registrado) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-[#eef3f8] px-4 py-10">
        <section aria-labelledby="titulo-registro-exitoso" className="w-full max-w-md rounded-lg bg-white p-6 text-center shadow-md sm:p-8">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-green-100 text-2xl text-green-800" aria-hidden="true">
            ✓
          </div>
          <h1 id="titulo-registro-exitoso" className="mt-5 text-2xl font-bold text-gray-900">
            Cuenta creada
          </h1>
          <p role="status" className="mt-3 text-gray-600">
            Tu cuenta RAPEL ya está lista. Iniciá sesión para continuar.
          </p>
          <Link href="/login" className="mt-6 inline-block w-full rounded-lg bg-black px-5 py-3 font-semibold text-white hover:bg-gray-800">
            Iniciar sesión
          </Link>
          <Link href="/" className="mt-4 inline-block text-sm font-semibold text-gray-600 hover:text-black">
            Volver al inicio
          </Link>
        </section>
      </main>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#eef3f8] px-4 py-8">
      <section aria-labelledby="titulo-registro" className="w-full max-w-md rounded-lg bg-white p-6 shadow-md sm:p-8">
        <Link href="/" className="mb-6 inline-block text-sm font-semibold text-gray-600 hover:text-black">
          ← Volver a RAPEL
        </Link>
        <h1 id="titulo-registro" className="mb-2 text-center text-2xl font-bold text-gray-900">
          Crear Cuenta - RAPEL
        </h1>
        <p className="text-center text-gray-600 mb-6 text-sm">
          Registro rápido para clientes minoristas (B2C)
        </p>

        {error && (
          <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-4">
            <p className="text-red-600 text-sm font-medium">{error}</p>
          </div>
        )}

        <form onSubmit={handleRegistro} className="space-y-4">
          <div>
            <label htmlFor="nombre" className="mb-1 block text-sm font-medium text-gray-700">
              Nombre Completo <span className="text-red-500">*</span>
            </label>
            <input
              id="nombre"
              type="text"
              value={nombre}
              onChange={(e) => setNombre(e.target.value)}
              required
              autoComplete="name"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="Ej: Juan Pérez"
            />
          </div>

          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium text-gray-700">
              Email <span className="text-red-500">*</span>
            </label>
            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
              autoCapitalize="none"
              inputMode="email"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="Ej: juan@ejemplo.com"
            />
          </div>

          <div>
            <label htmlFor="telefono" className="mb-1 block text-sm font-medium text-gray-700">
              Teléfono <span className="text-red-500">*</span>
            </label>
            <input
              id="telefono"
              type="tel"
              value={telefono}
              onChange={(e) => setTelefono(e.target.value)}
              required
              autoComplete="tel"
              inputMode="tel"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="Ej: 2494123456"
            />
          </div>

          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium text-gray-700">
              Contraseña <span className="text-red-500">*</span>
            </label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={6}
              autoComplete="new-password"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="Mínimo 6 caracteres"
            />
          </div>

          <button
            type="submit"
            disabled={loading}
            className={`w-full py-3 px-4 rounded-lg font-semibold text-white transition ${
              loading
                ? "bg-gray-400 cursor-not-allowed"
                : "bg-black hover:bg-gray-800"
            }`}
          >
            {loading ? "Registrando..." : "Registrarse"}
          </button>
        </form>

        <div className="mt-6 text-center">
          <p className="text-sm text-gray-600">
            ¿Ya tenés cuenta?{" "}
            <Link href="/login" className="font-medium text-blue-600 hover:text-blue-800 hover:underline">
              Iniciá sesión
            </Link>
          </p>
        </div>
      </section>
    </main>
  );
}
