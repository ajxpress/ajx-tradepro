
import { useAuthStore } from "@/lib/auth";
import { Eye, EyeOff, Loader2, LogIn } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import "./Login.css";

export default function Login() {
  const navigate = useNavigate();
  const { login, isAuthenticated, isLoading, error, user } = useAuthStore();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // Redirect authenticated users to the correct dashboard
  useEffect(() => {
    if (isAuthenticated) {
      if (user?.is_platform_admin) {
        navigate("/platform/dashboard", { replace: true });
      } else {
        navigate("/dashboard", { replace: true });
      }
    }
  }, [isAuthenticated, user, navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const success = await login(username, password);

    if (success) {
      const loggedInUser = useAuthStore.getState().user;

      if (loggedInUser?.is_platform_admin) {
        navigate("/platform/dashboard", { replace: true });
      } else {
        navigate("/dashboard", { replace: true });
      }
    }
  };

  return (
    <main className="login-container">
      <div className="login-background-glow" />

      <section className="login-card">
        {/* Brand Header */}
        <header className="login-header">
          <div className="login-logo-wrapper">
            <img
              src="/logo.png"
              alt="AJX TradePro"
              className="login-logo"
            />
          </div>

          <h1 className="login-brand">
            AJX <span>TRADEPRO</span>
          </h1>

          <p className="login-subtitle">
            Smarter Business Management.
            <br />
            Better Business Decisions.
          </p>
        </header>

        {/* Login Form */}
        {error && (
          <div className="login-error" role="alert">
            {error}
          </div>
        )}

        <form className="login-form" onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="username">Username</label>

            <input
              id="username"
              name="username"
              type="text"
              autoComplete="username"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter your username"
            />
          </div>

          <div className="form-group">
            <label htmlFor="password">Password or PIN</label>

            <div className="password-input-wrapper">
              <input
                id="password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password or 4-digit PIN"
              />

              <button
                type="button"
                className="password-toggle"
                onClick={() => setShowPassword((previous) => !previous)}
                aria-label={showPassword ? "Hide password" : "Show password"}
                aria-pressed={showPassword}
              >
                {showPassword ? <EyeOff size={20} /> : <Eye size={20} />}
              </button>
            </div>

            <p className="form-hint">
              Use your password, or the 4-digit PIN shared by your manager.
            </p>
          </div>

          <button
            type="submit"
            disabled={isLoading}
            className="login-submit"
          >
            {isLoading ? (
              <Loader2 className="login-button-icon spin" />
            ) : (
              <LogIn className="login-button-icon" />
            )}

            <span>
              {isLoading ? "Signing in..." : "Sign in to your account"}
            </span>
          </button>
        </form>

        {/* Animated Welcome Footer */}
        <footer className="login-footer">
          <div className="login-footer-line" />

          <p className="login-welcome">
            Welcome to AJX TradePro
          </p>

          <p className="login-powered">
            POWERED BY <span>AJX XPRESS</span>
          </p>

          <p className="login-tagline">
            ONE PLATFORM. BETTER BUSINESS CONTROL.
          </p>
        </footer>
      </section>

      <p className="login-copyright">
        © {new Date().getFullYear()} AJX XPRESS. All rights reserved.
      </p>
    </main>
  );
}
