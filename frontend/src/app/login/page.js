"use client";
import { useState, useSyncExternalStore } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { authFetch } from "../../lib/api";
import { avisarCambioDeSesion } from "../../lib/sesion";
import BotonGoogle from "../../components/BotonGoogle";
import { banderaActiva } from "../../lib/etapa1.mjs";
import CampoPassword from "../../components/CampoPassword";
import { CLAVE_AVISO_SESION, CLAVE_EMAIL_RECORDADO, MENSAJE_SESION_VENCIDA } from "../../lib/sesionToken.mjs";

const sinSuscripcion = () => () => {};

function leerEmailRecordado() {
  try { return window.localStorage.getItem(CLAVE_EMAIL_RECORDADO) || ""; } catch { return ""; }
}

function leerSesionVencida() {
  try {
    if (new URLSearchParams(window.location.search).get("motivo") === "sesion-vencida") return true;
    return window.sessionStorage.getItem(CLAVE_AVISO_SESION) === "1";
  } catch {
    return false;
  }
}

// El enlace "Olvidé mi contraseña" aparece solo cuando el envío de emails está listo.
const RECUPERACION_HABILITADA = banderaActiva(process.env.NEXT_PUBLIC_RECUPERACION_PASSWORD);

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function LoginPage() {
  // "Recordarme": se guarda solo el email (nunca la contraseña) en este navegador.
  const emailRecordado = useSyncExternalStore(sinSuscripcion, leerEmailRecordado, () => "");
  const sesionVencida = useSyncExternalStore(sinSuscripcion, leerSesionVencida, () => false);
  const [emailEditado, setEmail] = useState(null);
  const email = emailEditado ?? emailRecordado;
  const [recordarEditado, setRecordar] = useState(null);
  const recordar = recordarEditado ?? Boolean(emailRecordado);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [requiereCambio, setRequiereCambio] = useState(false);
  const [passwordActual, setPasswordActual] = useState("");
  const [passwordNueva, setPasswordNueva] = useState("");
  const [confirmarPassword, setConfirmarPassword] = useState("");
  const router = useRouter();

  const guardarSesion = (data) => {
    const token = data?.token;
    const usuario = data?.usuario;

    if (!token || !usuario?.email) {
      throw new Error("El servidor no devolvió una sesión válida. Intentá nuevamente.");
    }

    const rol = usuario.rol || "CLIENTE";
    localStorage.setItem("token", token);
    localStorage.setItem("userRole", rol);
    localStorage.setItem("userTipo", rol);
    localStorage.setItem("userCustomerType", usuario.tipo || "B2C");
    localStorage.setItem("userEmail", usuario.email);
    localStorage.setItem("userName", usuario.nombre || "");
    try { sessionStorage.removeItem(CLAVE_AVISO_SESION); } catch { /* sin sessionStorage */ }
    avisarCambioDeSesion();
    return usuario;
  };

  // Redirigimos según el rol validado por el backend.
  const redirigir = (usuario) => {
    router.push((usuario.rol || "CLIENTE") === "ADMIN" ? "/admin/dashboard" : "/");
  };

  const handleGoogle = (data) => {
    try {
      setError("");
      redirigir(guardarSesion(data));
    } catch (err) {
      setError(err.message);
    }
  };

  const handleLogin = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      const res = await fetch(`${API_URL}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
      });

      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        throw new Error(data.detail || "Email o contraseña incorrectos.");
      }

      const usuario = guardarSesion(data);
      if (recordar) localStorage.setItem(CLAVE_EMAIL_RECORDADO, email.trim().toLowerCase());
      else localStorage.removeItem(CLAVE_EMAIL_RECORDADO);

      if (usuario.debe_cambiar_password) {
        setPasswordActual(password);
        setRequiereCambio(true);
        return;
      }

      redirigir(usuario);
    } catch (err) {
      console.error("Error de login:", err);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleCambiarPassword = async (e) => {
    e.preventDefault();
    setError("");
    if (passwordNueva !== confirmarPassword) {
      setError("Las contraseñas nuevas no coinciden.");
      return;
    }
    try {
      const respuesta = await authFetch(`${API_URL}/auth/cambiar-password`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password_actual: passwordActual, password_nueva: passwordNueva }),
      });
      const datos = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok) throw new Error(datos.detail || "No se pudo actualizar la contraseña.");
      const rol = localStorage.getItem("userRole") || "CLIENTE";
      router.push(rol === "ADMIN" ? "/admin/dashboard" : "/");
    } catch (err) {
      setError(err.message || "No se pudo actualizar la contraseña.");
    }
  };

  if (requiereCambio) {
    return (
      <main className="flex min-h-[70vh] items-center justify-center px-4 py-10">
        <section className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-lg sm:p-8">
          <h1 className="text-2xl font-bold text-[#173274]">Elegí una nueva contraseña</h1>
          <p className="mt-2 text-sm text-slate-600">Esta cuenta se creó con una clave temporal. Antes de continuar, reemplazala por una contraseña propia de al menos 12 caracteres.</p>
          {error && <p role="alert" className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
          <form onSubmit={handleCambiarPassword} className="mt-5 space-y-4">
            <div><label htmlFor="password-nueva" className="block text-sm font-medium text-slate-700">Nueva contraseña</label><CampoPassword id="password-nueva" required minLength={12} autoComplete="new-password" value={passwordNueva} onChange={(e) => setPasswordNueva(e.target.value)} contenedorClassName="mt-1" className="w-full rounded-lg border border-slate-300 px-3 py-2" /></div>
            <div><label htmlFor="password-repetir" className="block text-sm font-medium text-slate-700">Repetir contraseña</label><CampoPassword id="password-repetir" required minLength={12} autoComplete="new-password" value={confirmarPassword} onChange={(e) => setConfirmarPassword(e.target.value)} contenedorClassName="mt-1" className="w-full rounded-lg border border-slate-300 px-3 py-2" /></div>
            <button className="w-full rounded-lg bg-[#28499a] px-4 py-3 font-semibold text-white hover:bg-[#1b3474]">Guardar y continuar</button>
          </form>
        </section>
      </main>
    );
  }

  return (
    <main className="flex min-h-[70vh] items-center justify-center px-4 py-10">
      <section aria-labelledby="titulo-login" className="w-full max-w-md rounded-lg bg-white p-6 shadow-md sm:p-8">
        <Link href="/" className="mb-6 inline-block text-sm font-semibold text-gray-600 hover:text-black">
          ← Volver a la tienda
        </Link>
        <h1 id="titulo-login" className="mb-6 text-center text-2xl font-bold text-gray-900">
          Iniciar sesión
        </h1>

        {sesionVencida && !error && (
          <p role="status" className="mb-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm font-medium text-amber-900">{MENSAJE_SESION_VENCIDA}</p>
        )}

        {error && (
          <div role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 p-4">
            <p className="text-red-600 text-sm font-medium">{error}</p>
          </div>
        )}

        <form onSubmit={handleLogin} className="space-y-4">
          <div>
            <label htmlFor="email" className="mb-1 block text-sm font-medium text-gray-700">
              Email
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
              placeholder="tu@email.com"
            />
          </div>

          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium text-gray-700">
              Contraseña
            </label>
            <CampoPassword
              id="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="••••••••"
            />
          </div>

          <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-gray-700">
            <input
              type="checkbox"
              checked={recordar}
              onChange={(e) => setRecordar(e.target.checked)}
              className="h-4 w-4 rounded border-gray-300 accent-[#28499a]"
            />
            Recordarme (guarda solo tu email en este dispositivo)
          </label>

          <button
            type="submit"
            disabled={loading}
            className={`w-full py-2 px-4 rounded-lg text-sm font-semibold text-white transition ${
              loading
                ? "bg-gray-400 cursor-not-allowed"
                : "bg-[#28499a] hover:bg-[#1f3a7d]"
            }`}
          >
            {loading ? "Ingresando..." : "Iniciar sesión"}
          </button>

          {RECUPERACION_HABILITADA && (
            <p className="text-center text-sm">
              <Link href="/olvide-password" className="font-medium text-[#28499a] hover:underline">
                ¿Olvidaste tu contraseña?
              </Link>
            </p>
          )}
        </form>

        <BotonGoogle onSesion={handleGoogle} onError={setError} />

        <div className="mt-6 text-center">
          <p className="text-sm text-gray-600">
            ¿No tenés cuenta?{" "}
            <Link href="/registro" className="font-medium text-blue-600 hover:text-blue-800 hover:underline">
              Crear cuenta
            </Link>
          </p>
        </div>

      </section>
    </main>
  );
}
