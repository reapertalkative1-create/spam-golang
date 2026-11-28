import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import {AccountSelectionProvider} from "./state/accountSelection";
import {Brand} from "./components/Brand";
import { Layout } from "./components/Layout";
import { EmptyState, Skeleton } from "./components/ui";
import { DashboardPage } from "./pages/Dashboard";
import { LoginPage } from "./pages/Login";
import { useAuth } from "./state/auth";

const AccountsPage = lazy(() => import("./pages/Accounts").then(module => ({ default: module.AccountsPage })));
const AuditPage = lazy(() => import("./pages/Audit").then(module => ({ default: module.AuditPage })));
const JobsPage = lazy(() => import("./pages/Jobs").then(module => ({ default: module.JobsPage })));
const LogsPage = lazy(() => import("./pages/Logs").then(module => ({ default: module.LogsPage })));
const WorkClustersPage = lazy(() => import("./pages/WorkClustersPage").then(module => ({ default: module.WorkClustersPage })));
const SettingsPage = lazy(() => import("./pages/Settings").then(module => ({ default: module.SettingsPage })));
const UsersPage = lazy(() => import("./pages/Users").then(module => ({ default: module.UsersPage })));
const WorkersPage = lazy(() => import("./pages/Workers").then(module => ({ default: module.WorkersPage })));
export function App() {
  const { user, checking, isAdmin } = useAuth();
  if (checking) return <div className="app-loading"><Brand/><div style={{width:180}}><Skeleton/></div></div>;
  if (!user) return <LoginPage />;
  return (
    <AccountSelectionProvider key={user.id}><Suspense fallback={<Skeleton />}><Routes>
      <Route element={<Layout />}>
        <Route index element={<DashboardPage />} />
        <Route path="accounts" element={<AccountsPage />} />
        <Route path="routes" element={<Navigate to="/work-clusters" replace />} />
        <Route path="work-clusters" element={<WorkClustersPage />} />
        <Route path="jobs" element={<JobsPage />} />
        <Route path="logs" element={<LogsPage />} />
        <Route path="workers" element={<WorkersPage />} />
        <Route path="users" element={isAdmin ? <UsersPage /> : <Navigate to="/" replace />} />
        <Route path="audit" element={isAdmin ? <AuditPage /> : <Navigate to="/" replace />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<EmptyState title="Không tìm thấy trang">Đường dẫn này không tồn tại.</EmptyState>} />
      </Route>
    </Routes></Suspense></AccountSelectionProvider>
  );
}
