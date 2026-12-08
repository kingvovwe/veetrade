import { Suspense, lazy } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth/AuthContext";
import Layout from "./components/Layout";
import Board from "./pages/Board";
import Guide from "./pages/Guide";
import History from "./pages/History";
import Login from "./pages/Login";
import Models from "./pages/Models";
import Settings from "./pages/Settings";

const Performance = lazy(() => import("./pages/Performance"));

export default function App() {
  const { user } = useAuth();
  if (!user) return <Login />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Board />} />
        <Route path="signals" element={<History />} />
        <Route path="performance" element={<Suspense fallback={null}><Performance /></Suspense>} />
        <Route path="models" element={<Models />} />
        <Route path="settings" element={<Settings />} />
        <Route path="guide" element={<Guide />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
