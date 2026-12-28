"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { authFetch } from "../../lib/api";
import { avisarCambioDeSesion } from "../../lib/sesion";
import BotonGoogle from "../../components/BotonGoogle";
import { banderaActiva } from "../../lib/etapa1.mjs";

// El enlace "Olvidé mi contraseña" aparece solo cuando el envío de emails está listo.
const RECUPERACION_HABILITADA = banderaActiva(process.env.NEXT_PUBLIC_RECUPERACION_PASSWORD);

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [mostrarInicializacion, setMostrarInicializacion] = useState(false);
  const [estadoInicial, setEstadoInicial] = useState("");
  const [requiereCambio, setRequiereCambio] = useState(false);
  const [passwordActual, setPasswordActual] = useState("");
  const [passwordNueva, setPasswordNueva] = useState("");
  const [confirmarPassword, setConfirmarPassword] = useState("");
  const [adminInicial, setAdminInicial] = useState({ nombre: "", email: "", telefono: "", password: "", token: "" });
  const [guardandoAdmin, setGuardandoAdmin] = useState(false);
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

  const mostrarFormularioInicial = async () => {
    setError("");
    setEstadoInicial("");
    try {
      const respuesta = await fetch(`${API_URL}/auth/estado-inicial`);
      const datos = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok) throw new Error(datos.detail || "No se pudo consultar la configuración.");
      if (!datos.requiere_configuracion) {
        setMostrarInicializacion(false);
        setEstadoInicial("La cuenta inicial ya fue creada. Iniciá sesión con sus datos.");
        return;
      }
      setMostrarInicializacion(true);
    } catch (err) {
      setError(err.message || "No se pudo consultar la configuración inicial.");
    }
  };

  const handleInicializarAdmin = async (e) => {
    e.preventDefault();
    setError("");
    setGuardandoAdmin(true);
    try {
      const respuesta = await fetch(`${API_URL}/auth/inicializar-admin`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(adminInicial),
      });
      const datos = await respuesta.json().catch(() => ({}));
      if (!respuesta.ok) throw new Error(datos.detail || "No se pudo crear el administrador.");
      setMostrarInicializacion(false);
      setEstadoInicial("Administrador creado. Ya podés ingresar con el email y la contraseña elegidos.");
      setAdminInicial({ nombre: "", email: "", telefono: "", password: "", token: "" });
    } catch (err) {
      setError(err.message || "No se pudo crear la cuenta administrativa.");
    } finally {
      setGuardandoAdmin(false);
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
            <label className="block text-sm font-medium text-slate-700">Nueva contraseña<input required minLength={12} autoComplete="new-password" type="password" value={passwordNueva} onChange={(e) => setPasswordNueva(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
            <label className="block text-sm font-medium text-slate-700">Repetir contraseña<input required minLength={12} autoComplete="new-password" type="password" value={confirmarPassword} onChange={(e) => setConfirmarPassword(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2" /></label>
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
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-black focus:border-transparent"
              placeholder="••••••••"
            />
          </div>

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

        {estadoInicial && <p role="status" className="mt-4 rounded-lg bg-blue-50 p-3 text-sm text-blue-900">{estadoInicial}</p>}

        <div className="mt-6 border-t border-slate-200 pt-5">
          {!mostrarInicializacion ? (
            <button type="button" onClick={mostrarFormularioInicial} className="w-full text-sm font-semibold text-[#28499a] underline decoration-dotted underline-offset-4">¿Es el primer ingreso del administrador?</button>
          ) : (
            <section className="rounded-xl border border-blue-200 bg-blue-50/60 p-4 text-left">
              <h2 className="font-bold text-[#173274]">Crear la primera cuenta administradora</h2>
              <p className="mt-1 text-xs leading-5 text-slate-600">Solo funciona una vez. El servidor debe tener configurada la llave ADMIN_BOOTSTRAP_TOKEN; pegala acá sin compartirla por el chat.</p>
              <form onSubmit={handleInicializarAdmin} className="mt-4 space-y-3">
                {[
                  ["nombre", "Nombre", "text"],
                  ["email", "Email", "email"],
                  ["telefono", "Teléfono", "tel"],
                  ["password", "Contraseña (mínimo 12 caracteres)", "password"],
                  ["token", "Llave inicial del servidor", "password"],
                ].map(([campo, etiqueta, tipo]) => (
                  <label key={campo} className="block text-xs font-semibold text-slate-700">{etiqueta}
                    <input required minLength={campo === "password" ? 12 : campo === "token" ? 32 : undefined} type={tipo} value={adminInicial[campo]} onChange={(e) => setAdminInicial((anterior) => ({ ...anterior, [campo]: e.target.value }))} className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm" />
                  </label>
                ))}
                <div className="flex gap-2 pt-1">
                  <button disabled={guardandoAdmin} className="flex-1 rounded-lg bg-[#28499a] px-3 py-2 text-sm font-semibold text-white disabled:bg-slate-400">{guardandoAdmin ? "Creando…" : "Crear administrador"}</button>
                  <button type="button" onClick={() => setMostrarInicializacion(false)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700">Cancelar</button>
                </div>
              </form>
            </section>
          )}
        </div>
      </section>
    </main>
  );
}
