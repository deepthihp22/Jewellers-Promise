'use client';

import { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ArrowLeft, KeyRound, Lock, Store } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { forgotPasswordApi, resetPasswordApi } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';

type AuthMode = 'login' | 'register' | 'forgot' | 'reset';

function DiamondBrandMark() {
  return (
    <svg
      width="34"
      height="30"
      viewBox="0 0 44 38"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0 text-[#e7c268]"
    >
      <path d="M11 2H33L42 13L22 36L2 13L11 2Z" stroke="currentColor" strokeWidth="1.9" strokeLinejoin="round" />
      <path
        d="M2 13H42M11 2L16 13L22 36L28 13L33 2M16 13L22 2L28 13"
        stroke="currentColor"
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function ShopkeeperLoginPage() {
  const router = useRouter();
  const { login, register } = useAuth();
  const [mode, setMode] = useState<AuthMode>('login');
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [infoMsg, setInfoMsg] = useState<string | null>(null);

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');

  const [shopName, setShopName] = useState('');
  const [ownerName, setOwnerName] = useState('');
  const [mobile, setMobile] = useState('');
  const [city, setCity] = useState('');
  const [stateName, setStateName] = useState('');
  const [gstin, setGstin] = useState('');
  const [regPassword, setRegPassword] = useState('');

  const [resetToken, setResetToken] = useState('');
  const [newPassword, setNewPassword] = useState('');

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      await login(identifier.trim(), password);
      router.replace('/');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to sign in.');
    } finally {
      setBusy(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setInfoMsg(null);
    setBusy(true);
    try {
      const res = await register({
        shop_name: shopName.trim(),
        owner_name: ownerName.trim(),
        mobile_number: mobile.trim(),
        password: regPassword,
        city: city.trim(),
        state: stateName.trim(),
        ...(gstin.trim() ? { gstin: gstin.trim() } : {}),
      });
      setInfoMsg(`Shop registered. Your Shop ID is ${res.shop_code}.`);
      router.replace('/');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Registration failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleForgot = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setBusy(true);
    try {
      const res = await forgotPasswordApi(identifier.trim());
      setInfoMsg(res.message);
      setMode('reset');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Request failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setBusy(true);
    try {
      const res = await resetPasswordApi(resetToken.trim(), newPassword);
      setInfoMsg(`Password updated for ${res.shop_code}. Sign in with your new password.`);
      setMode('login');
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Password reset failed.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className="relative flex min-h-screen items-center justify-center bg-[#09090b] px-4 py-10"
      style={{
        backgroundImage: "url('/images/tolatwin-jewellery-bg.jpg')",
        backgroundSize: 'cover',
        backgroundPosition: 'center',
        backgroundRepeat: 'no-repeat',
      }}
    >
      {/* Dark translucent backdrop matching TolaTwin golden aesthetic */}
      <div className="pointer-events-none absolute inset-0 bg-[#09090b]/75 backdrop-blur-[3px]" />

      <div className="relative z-10 w-full max-w-[440px] space-y-5">
        <Link
          href="/"
          className="inline-flex items-center gap-2 rounded-full border border-[#d4af37]/35 bg-[#0c0c10]/80 px-3.5 py-1.5 text-[11px] font-medium text-[#e7cc78] backdrop-blur-md transition hover:border-[#d4af37]/70"
        >
          <ArrowLeft size={13} /> Back to TolaTwin
        </Link>

        <div className="rounded-2xl border border-[#d4af37]/35 bg-[#0c0c10]/90 p-7 shadow-[0_24px_70px_-15px_rgba(0,0,0,0.9)] backdrop-blur-xl">
          <div className="flex items-center gap-3 border-b border-white/[0.1] pb-4">
            <DiamondBrandMark />
            <div>
              <div className="font-editorial text-[22px] font-semibold leading-none tracking-[0.06em] text-[#f5e7c1]">
                TOLATWIN
              </div>
              <div className="font-mono mt-1 text-[9px] tracking-[0.26em] text-[#d4af37] uppercase">
                JEWELLERS PROMISE · SHOPKEEPER PORTAL
              </div>
            </div>
          </div>

          <div className="mt-5 flex gap-2">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setErrorMsg(null);
              }}
              className={`flex-1 rounded-lg border py-2 text-[12px] font-medium transition ${
                mode === 'login'
                  ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]'
                  : 'border-white/[0.1] bg-white/[0.02] text-[#a59f95] hover:text-white'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setErrorMsg(null);
              }}
              className={`flex-1 rounded-lg border py-2 text-[12px] font-medium transition ${
                mode === 'register'
                  ? 'border-[#d4af37]/60 bg-[#d4af37]/15 text-[#f4e2a8]'
                  : 'border-white/[0.1] bg-white/[0.02] text-[#a59f95] hover:text-white'
              }`}
            >
              Register Shop
            </button>
          </div>

          {errorMsg && (
            <div className="mt-4 rounded-lg border border-[#d65c74]/45 bg-[#441320]/70 p-3 text-[12px] text-[#f4a5b4]">
              {errorMsg}
            </div>
          )}
          {infoMsg && (
            <div className="mt-4 rounded-lg border border-[#3d9c72]/45 bg-[#123325]/70 p-3 text-[12px] text-[#7be0b1]">
              {infoMsg}
            </div>
          )}

          {mode === 'login' && (
            <form onSubmit={handleLogin} className="mt-5 space-y-4">
              <div>
                <label className="eyebrow mb-1.5 block text-[#c9bfa9]">MOBILE NUMBER OR SHOP ID</label>
                <input
                  className="atelier-input"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="Enter registered mobile or Shop ID"
                  required
                />
              </div>
              <div>
                <label className="eyebrow mb-1.5 block text-[#c9bfa9]">PASSWORD</label>
                <input
                  type="password"
                  className="atelier-input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter your password"
                  required
                />
              </div>
              <Button type="submit" className="w-full py-2.5" disabled={busy}>
                <Lock size={14} /> {busy ? 'Signing In...' : 'Sign In to Store'}
              </Button>
              <div className="text-right">
                <button
                  type="button"
                  onClick={() => {
                    setMode('forgot');
                    setErrorMsg(null);
                  }}
                  className="text-[11px] text-[#e7cc78] hover:underline"
                >
                  Forgot Password?
                </button>
              </div>
            </form>
          )}

          {mode === 'register' && (
            <form onSubmit={handleRegister} className="mt-5 space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="eyebrow mb-1 block text-[#c9bfa9]">SHOP NAME</label>
                  <input className="atelier-input" value={shopName} onChange={(e) => setShopName(e.target.value)} required />
                </div>
                <div>
                  <label className="eyebrow mb-1 block text-[#c9bfa9]">OWNER NAME</label>
                  <input className="atelier-input" value={ownerName} onChange={(e) => setOwnerName(e.target.value)} required />
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="eyebrow mb-1 block text-[#c9bfa9]">MOBILE NUMBER</label>
                  <input className="atelier-input" value={mobile} onChange={(e) => setMobile(e.target.value)} required />
                </div>
                <div>
                  <label className="eyebrow mb-1 block text-[#c9bfa9]">GSTIN (OPTIONAL)</label>
                  <input className="atelier-input uppercase" value={gstin} onChange={(e) => setGstin(e.target.value)} />
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="eyebrow mb-1 block text-[#c9bfa9]">CITY</label>
                  <input className="atelier-input" value={city} onChange={(e) => setCity(e.target.value)} required />
                </div>
                <div>
                  <label className="eyebrow mb-1 block text-[#c9bfa9]">STATE</label>
                  <input className="atelier-input" value={stateName} onChange={(e) => setStateName(e.target.value)} required />
                </div>
              </div>
              <div>
                <label className="eyebrow mb-1 block text-[#c9bfa9]">PASSWORD (MIN 8 CHARACTERS)</label>
                <input
                  type="password"
                  minLength={8}
                  className="atelier-input"
                  value={regPassword}
                  onChange={(e) => setRegPassword(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" className="w-full py-2.5" disabled={busy}>
                <Store size={14} /> {busy ? 'Creating Shop Account...' : 'Register Shop'}
              </Button>
            </form>
          )}

          {mode === 'forgot' && (
            <form onSubmit={handleForgot} className="mt-5 space-y-4">
              <div>
                <label className="eyebrow mb-1.5 block text-[#c9bfa9]">REGISTERED MOBILE OR SHOP ID</label>
                <input
                  className="atelier-input"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" className="w-full py-2.5" disabled={busy}>
                <KeyRound size={14} /> Request Password Reset
              </Button>
              <button
                type="button"
                onClick={() => setMode('login')}
                className="w-full text-center text-[11px] text-[#a59f95] hover:text-white"
              >
                Back to Sign In
              </button>
            </form>
          )}

          {mode === 'reset' && (
            <form onSubmit={handleReset} className="mt-5 space-y-4">
              <div>
                <label className="eyebrow mb-1.5 block text-[#c9bfa9]">RESET TOKEN</label>
                <input
                  className="atelier-input"
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="eyebrow mb-1.5 block text-[#c9bfa9]">NEW PASSWORD (MIN 8 CHARS)</label>
                <input
                  type="password"
                  minLength={8}
                  className="atelier-input"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  required
                />
              </div>
              <Button type="submit" className="w-full py-2.5" disabled={busy}>
                Update Password
              </Button>
              <button
                type="button"
                onClick={() => setMode('login')}
                className="w-full text-center text-[11px] text-[#a59f95] hover:text-white"
              >
                Back to Sign In
              </button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
