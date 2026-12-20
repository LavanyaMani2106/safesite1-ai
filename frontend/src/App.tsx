import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { BuzzerProvider } from './context/BuzzerContext';
import { ProtectedRoute } from './components/ProtectedRoute/ProtectedRoute';

import { Login } from './pages/Login/Login';
import { Register } from './pages/Register/Register';
import { Dashboard } from './pages/Dashboard/Dashboard';
import { LiveMonitoring } from './pages/LiveMonitoring/LiveMonitoring';
import { Violations } from './pages/Violations/Violations';
import { Workers } from './pages/Workers/Workers';
import { Alerts } from './pages/Alerts/Alerts';
import { Analytics } from './pages/Analytics/Analytics';
import { Reports } from './pages/Reports/Reports';
import { Profile } from './pages/Profile/Profile';
import { Me } from './pages/Me/Me';
import { Accounts } from './pages/Accounts/Accounts';
import { SiteAccess } from './pages/SiteAccess/SiteAccess';
import { CameraSetup } from './pages/CameraSetup/CameraSetup';

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BuzzerProvider>
      <BrowserRouter>
        <Routes>
          {/* Public Route */}
          <Route path="/login" element={<Login />} />
          <Route path="/register" element={<Register />} />

          {/* Protected Routes Wrapper */}
          <Route element={<ProtectedRoute />}>
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/live" element={<LiveMonitoring />} />
            <Route path="/violations" element={<Violations />} />
            <Route path="/workers" element={<Workers />} />
            <Route path="/alerts" element={<Alerts />} />
            <Route path="/analytics" element={<Analytics />} />
            <Route path="/reports" element={<Reports />} />
            <Route path="/profile" element={<Profile />} />
            <Route path="/me" element={<Me />} />
            <Route path="/accounts" element={<Accounts />} />
            <Route path="/access" element={<SiteAccess />} />
            <Route path="/camera" element={<CameraSetup />} />
          </Route>

          {/* Fallback Redirects */}
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
      </BuzzerProvider>
    </AuthProvider>
  );
};

export default App;
