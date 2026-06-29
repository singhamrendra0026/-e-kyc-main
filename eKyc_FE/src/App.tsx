import { Routes, Route, Navigate, Outlet } from 'react-router-dom';
import './App.css';
import Auth from './features/auth';
import ProtectedRoute from './components/ProtectedRoute';
import GuestLayout from './components/layouts/GuestLayout';
import AppLayout from './components/layouts/AppLayout';
import { VerificationPage } from './features/verification';

function App() {
  return (
    <Routes>
      <Route
        path="/auth/*"
        element={
          <GuestLayout>
            <Auth />
          </GuestLayout>
        }
      />
      <Route
        path="/dashboard"
        element={
          <ProtectedRoute>
            <AppLayout>
              <Outlet />
            </AppLayout>
          </ProtectedRoute>
        }
      >
        <Route index element={<VerificationPage />} />
      </Route>
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

export default App
