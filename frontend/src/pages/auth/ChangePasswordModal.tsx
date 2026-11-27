
import { api } from "@/lib/api";
import { Eye, EyeOff, Key, Loader2, ShieldCheck } from "lucide-react";
import { useState } from "react";
import "./ChangePasswordModal.css";

interface ChangePasswordModalProps {
    isOpen: boolean;
    onSuccess: () => void;
}

export default function ChangePasswordModal({
    isOpen,
    onSuccess,
}: ChangePasswordModalProps) {
    const [password, setPassword] = useState("");
    const [confirm, setConfirm] = useState("");
    const [showPassword, setShowPassword] = useState(false);
    const [showConfirm, setShowConfirm] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [isSubmitting, setIsSubmitting] = useState(false);

    if (!isOpen) return null;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setError(null);

        if (password.length < 8) {
            setError("Password must be at least 8 characters.");
            return;
        }

        if (password !== confirm) {
            setError("Passwords do not match.");
            return;
        }

        setIsSubmitting(true);

        try {
            await api.post("/auth/change-password", {
                new_password: password,
            });
            onSuccess();
        } catch (err: any) {
            setError(
                err.response?.data?.detail || "Failed to change password"
            );
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <div className="change-password-overlay">
            <div
                className="change-password-modal"
                role="dialog"
                aria-modal="true"
                aria-labelledby="change-password-title"
            >
                {/* Header */}
                <div className="change-password-header">
                    <div className="change-password-heading">
                        <div className="change-password-icon">
                            <Key size={22} />
                        </div>

                        <div>
                            <h2 id="change-password-title">
                                Set a New Password
                            </h2>
                            <p>
                                Your account security starts with a strong password.
                            </p>
                        </div>
                    </div>
                </div>

                {/* Form */}
                <form
                    onSubmit={handleSubmit}
                    className="change-password-form"
                >
                    <div className="password-security-notice">
                        <ShieldCheck size={19} />
                        <span>
                            You are using a temporary PIN. Please create a
                            new password to continue.
                        </span>
                    </div>

                    {error && (
                        <div className="change-password-error" role="alert">
                            {error}
                        </div>
                    )}

                    {/* New Password */}
                    <div className="change-password-group">
                        <label htmlFor="new-password">
                            New Password
                        </label>

                        <div className="change-password-input-wrapper">
                            <input
                                id="new-password"
                                type={showPassword ? "text" : "password"}
                                autoComplete="new-password"
                                required
                                minLength={8}
                                value={password}
                                onChange={(e) =>
                                    setPassword(e.target.value)
                                }
                                placeholder="At least 8 characters"
                            />

                            <button
                                type="button"
                                className="change-password-toggle"
                                onClick={() =>
                                    setShowPassword((previous) => !previous)
                                }
                                aria-label={
                                    showPassword
                                        ? "Hide new password"
                                        : "Show new password"
                                }
                                aria-pressed={showPassword}
                            >
                                {showPassword ? (
                                    <EyeOff size={19} />
                                ) : (
                                    <Eye size={19} />
                                )}
                            </button>
                        </div>

                        <span className="change-password-hint">
                            Use at least 8 characters.
                        </span>
                    </div>

                    {/* Confirm Password */}
                    <div className="change-password-group">
                        <label htmlFor="confirm-password">
                            Confirm New Password
                        </label>

                        <div className="change-password-input-wrapper">
                            <input
                                id="confirm-password"
                                type={showConfirm ? "text" : "password"}
                                autoComplete="new-password"
                                required
                                minLength={8}
                                value={confirm}
                                onChange={(e) =>
                                    setConfirm(e.target.value)
                                }
                                placeholder="Re-enter your password"
                            />

                            <button
                                type="button"
                                className="change-password-toggle"
                                onClick={() =>
                                    setShowConfirm((previous) => !previous)
                                }
                                aria-label={
                                    showConfirm
                                        ? "Hide confirmation password"
                                        : "Show confirmation password"
                                }
                                aria-pressed={showConfirm}
                            >
                                {showConfirm ? (
                                    <EyeOff size={19} />
                                ) : (
                                    <Eye size={19} />
                                )}
                            </button>
                        </div>
                    </div>

                    {/* Submit */}
                    <button
                        type="submit"
                        disabled={isSubmitting}
                        className="change-password-submit"
                    >
                        {isSubmitting ? (
                            <>
                                <Loader2 size={20} className="spin" />
                                Updating Password...
                            </>
                        ) : (
                            <>
                                <ShieldCheck size={19} />
                                Update Password
                            </>
                        )}
                    </button>

                    <p className="change-password-footer">
                        Protected by AJX XPRESS security systems
                    </p>
                </form>
            </div>
        </div>
    );
}
