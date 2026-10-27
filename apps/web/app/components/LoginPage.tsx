"use client";

import { useState, type FormEvent } from "react";
import { Cable, Lock, User, AlertCircle, Eye, EyeOff, Loader2 } from "lucide-react";
import { useAuth } from "../lib/auth-context";

export function LoginPage() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) return;

    setIsLoading(true);
    setError(null);

    try {
      await login(username.trim(), password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al iniciar sesión");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="login-shell">
      {/* Background pattern */}
      <div className="login-bg" aria-hidden="true">
        <div className="login-bg-gradient" />
        <div className="login-bg-grid" />
      </div>

      <main className="login-main" role="main">
        {/* Left panel – branding */}
        <aside className="login-brand-panel" aria-hidden="true">
          <div className="login-brand-content">
            <div className="login-brand-mark">
              <Cable size={32} strokeWidth={2.2} />
            </div>
            <h1 className="login-brand-name">OptiFactory</h1>
            <p className="login-brand-tagline">Control de producción</p>

            <div className="login-features">
              {[
                { label: "Optimización de producción", desc: "Planificación inteligente de recursos" },
                { label: "Análisis económico", desc: "Indicadores financieros en tiempo real" },
                { label: "Gestión de inventario", desc: "Control preciso de stock y demanda" },
              ].map(({ label, desc }) => (
                <div key={label} className="login-feature">
                  <span className="login-feature-dot" />
                  <div>
                    <strong>{label}</strong>
                    <small>{desc}</small>
                  </div>
                </div>
              ))}
            </div>

            <div className="login-version-badge">
              <span className="connection-dot" />
              Sistema en línea
            </div>
          </div>
        </aside>

        {/* Right panel – form */}
        <section className="login-form-panel">
          <div className="login-form-container">
            {/* Mobile brand */}
            <div className="login-mobile-brand">
              <div className="login-brand-mark login-brand-mark--sm">
                <Cable size={22} strokeWidth={2.4} />
              </div>
              <span>OptiFactory</span>
            </div>

            <div className="login-form-header">
              <h2>Bienvenido de vuelta</h2>
              <p>Ingresa tus credenciales para acceder al sistema</p>
            </div>

            <form
              id="login-form"
              className="login-form"
              onSubmit={handleSubmit}
              noValidate
              aria-label="Formulario de inicio de sesión"
            >
              {/* Username */}
              <div className="login-field">
                <label htmlFor="login-username" className="login-label">
                  Usuario
                </label>
                <div className="login-input-wrap">
                  <User size={16} className="login-input-icon" aria-hidden="true" />
                  <input
                    id="login-username"
                    type="text"
                    className="login-input"
                    placeholder="nombre de usuario"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    autoComplete="username"
                    autoFocus
                    required
                    disabled={isLoading}
                    aria-required="true"
                    aria-describedby={error ? "login-error" : undefined}
                  />
                </div>
              </div>

              {/* Password */}
              <div className="login-field">
                <label htmlFor="login-password" className="login-label">
                  Contraseña
                </label>
                <div className="login-input-wrap">
                  <Lock size={16} className="login-input-icon" aria-hidden="true" />
                  <input
                    id="login-password"
                    type={showPassword ? "text" : "password"}
                    className="login-input login-input--password"
                    placeholder="••••••••"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    autoComplete="current-password"
                    required
                    disabled={isLoading}
                    aria-required="true"
                  />
                  <button
                    type="button"
                    className="login-show-password"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
                    disabled={isLoading}
                  >
                    {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                  </button>
                </div>
              </div>

              {/* Error */}
              {error && (
                <div
                  id="login-error"
                  className="login-error"
                  role="alert"
                  aria-live="assertive"
                >
                  <AlertCircle size={15} aria-hidden="true" />
                  <span>{error}</span>
                </div>
              )}

              {/* Submit */}
              <button
                id="login-submit"
                type="submit"
                className="login-submit"
                disabled={isLoading || !username.trim() || !password}
                aria-busy={isLoading}
              >
                {isLoading ? (
                  <>
                    <Loader2 size={17} className="login-spinner" aria-hidden="true" />
                    Iniciando sesión…
                  </>
                ) : (
                  "Iniciar sesión"
                )}
              </button>
            </form>

            <p className="login-footer-note">
              Sistema interno · Solo personal autorizado
            </p>
          </div>
        </section>
      </main>
    </div>
  );
}
