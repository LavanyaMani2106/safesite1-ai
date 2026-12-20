import React from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { Sidebar } from '../Sidebar/Sidebar';
import { LoadingSpinner } from '../Common/LoadingSpinner';
import { AccessAlertBanner } from '../AccessAlertBanner/AccessAlertBanner';
import { BuzzerAlerts } from '../BuzzerAlerts/BuzzerAlerts';
import { BrowserCameraUplink } from '../BrowserCameraUplink/BrowserCameraUplink';

export const ProtectedRoute: React.FC = () => {
  const { isAuthenticated, isLoading, user } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="min-h-screen bg-[#0F172A] flex items-center justify-center">
        <LoadingSpinner message="Checking your SafeSite.AI session..." size="lg" />
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  // Workers only have their own page and their profile.
  if (user?.role === 'USER' && location.pathname !== '/me' && location.pathname !== '/profile') {
    return <Navigate to="/me" replace />;
  }

  return (
    <div className="flex min-h-screen bg-[#0F172A]">
      <Sidebar />
      <AccessAlertBanner />
      <BuzzerAlerts />
      <BrowserCameraUplink />
      <main className="flex-1 overflow-x-hidden min-w-0">
        <Outlet />
      </main>
    </div>
  );
};
