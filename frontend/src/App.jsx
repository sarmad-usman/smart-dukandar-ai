import { Component, Suspense, lazy, useEffect, useMemo, useState } from "react";
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import AppShell from "./shell/AppShell";
import Splash from "./pages/core/Splash";
import Login from "./pages/core/Login";
import { MeProvider, useMe } from "./lib/me";
import { isLoggedIn, restore, subscribe } from "./lib/session";
import { Skeleton } from "./ui";
import { useT } from "./i18n";
import { initInstallCapture } from "./pwa/install";
import InstallPrompt from "./pages/core/InstallPrompt";
import ChoosePlan from "./pages/core/ChoosePlan";
import Deleting from "./pages/core/Deleting";

initInstallCapture();

import { ForgotPassword, ResetPassword, VerifyEmailPage, VerifyPending } from "./pages/core/AuthMail";
const Profile = lazy(() => import("./pages/core/Profile"));
const Security = lazy(() => import("./pages/core/Security"));
const Help = lazy(() => import("./pages/core/Help"));
const Terms = lazy(() => import("./pages/core/Legal").then((m) => ({ default: m.Terms })));
const Privacy = lazy(() => import("./pages/core/Legal").then((m) => ({ default: m.Privacy })));
const Settings = lazy(() => import("./pages/core/Settings"));
const Plan = lazy(() => import("./pages/core/Plan"));
const Install = lazy(() => import("./pages/core/Install"));
const Soon = lazy(() => import("./pages/core/Soon"));

// Page groups live in src/pages/<name>/index.jsx and are picked up automatically.
const found = import.meta.glob("./pages/*/index.jsx");
const AREAS = { dashboard: "/dashboard", counter: "/counter", udhaar: "/udhaar", inventory: "/inventory", suppliers: "/suppliers", galla: "/galla", expenses: "/expenses", profit: "/profit", insights: "/insights", admin: "/admin" };
const AREA_ELEMENTS = Object.fromEntries(Object.entries(AREAS).map(([name]) => {
  const loader = found[`./pages/${name}/index.jsx`];
  return [name, lazy(loader || (() => import("./pages/core/Soon")))];
}));

function useAuth() {
  const [v, setV] = useState(isLoggedIn());
  useEffect(() => subscribe(() => setV(isLoggedIn())), []);
  return v;
}

// Catches a page that fails to load (for example the connection drops while a page file is being fetched)
// so the user sees a message and a retry button instead of a blank screen.
class PageBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidUpdate(prev) { if (prev.resetKey !== this.props.resetKey && this.state.failed) this.setState({ failed: false }); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" style={{ padding: 32, textAlign: "center" }}>
        <h2>Could not load this page</h2>
        <p>Please check your internet connection and try again. / انٹرنیٹ چیک کریں اور دوبارہ کوشش کریں۔</p>
        <button className="btn btn-primary" onClick={() => window.location.reload()}>Try again</button>
      </div>
    );
  }
}
function RoutedBoundary({ children }) { const loc = useLocation(); return <PageBoundary resetKey={loc.pathname}>{children}</PageBoundary>; }

function Fallback() { return <div className="stack" style={{ padding: 8 }}><Skeleton h={32} w="40%" /><Skeleton h={160} /><Skeleton h={160} /></div>; }

function Private() {
  const authed = useAuth();
  const loc = useLocation();
  if (!authed) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <MeProvider><Gate /></MeProvider>;
}

/** New accounts pick a plan first; everything else opens the normal app. */
function Gate() {
  const me = useMe();
  const loc = useLocation();
  if (!me.data) return <div style={{ padding: 24 }}><Fallback /></div>;
  if (me.data.is_admin) return <AdminGate />;
  if (me.data.status === "deleting") return <Deleting me={me.data} />;
  if (me.data.email_verified === false) return <VerifyPending />;
  const needsPlan = !me.data.plan_chosen;
  if (needsPlan && loc.pathname !== "/choose-plan") return <Navigate to="/choose-plan" replace />;
  if (!needsPlan && loc.pathname === "/choose-plan") return <Navigate to="/dashboard" replace />;
  if (needsPlan) return <ChoosePlan />;
  return <><AppShell /><InstallPrompt /></>;
}

/** The super admin only gets the admin area (own menu, no shop pages). */
function AdminGate() {
  const loc = useLocation();
  if (!loc.pathname.startsWith("/admin") && !["/profile", "/settings", "/security", "/help"].includes(loc.pathname)) return <Navigate to="/admin" replace />;
  return <AppShell />;
}

function AdminOnly({ children }) {
  const me = useMe();
  if (!me.data) return <Fallback />;
  return me.data.is_admin ? children : <Navigate to="/dashboard" replace />;
}

function Home() { return <Navigate to="/dashboard" replace />; }

export default function App() {
  const t = useT();
  const [ready, setReady] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => {
    let done = false;
    const minimum = new Promise((r) => setTimeout(r, 2000));
    const check = restore().catch(() => isLoggedIn());
    Promise.all([minimum, check]).then(([, ok]) => { if (!done) { setSignedIn(ok); setReady(true); } });
    return () => { done = true; };
  }, []);
  if (!ready) return <Splash />;
  return (
    <BrowserRouter>
      <RoutedBoundary><Suspense fallback={<Fallback />}>
        <Routes>
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/forgot-password" element={<ForgotPassword />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          <Route path="/terms" element={<Terms />} />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="/login" element={isLoggedIn() ? <Navigate to="/dashboard" replace /> : <Login />} />
          <Route element={<Private />}>
            <Route index element={<Home />} />
            {Object.entries(AREAS).map(([name, path]) => {
              const El = AREA_ELEMENTS[name];
              const el = <El />;
              return <Route key={name} path={`${path}/*`} element={name === "admin" ? <AdminOnly>{el}</AdminOnly> : el} />;
            })}
            <Route path="/profile" element={<Profile />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/security" element={<Security />} />
            <Route path="/help" element={<Help />} />
            <Route path="/plan" element={<Plan />} />
            <Route path="/choose-plan" element={null} />
            <Route path="/install" element={<Install />} />
            <Route path="*" element={<Navigate to="/dashboard" replace />} />
          </Route>
        </Routes>
      </Suspense></RoutedBoundary>
    </BrowserRouter>
  );
}
