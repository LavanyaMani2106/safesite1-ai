import React from 'react';
import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { Sidebar } from '../Sidebar/Sidebar';
import { LoadingSpinner } from '../Common/LoadingSpinner';
import { AccessAlertBanner } from '../AccessAlertBanner/AccessAlertBanner';
import { BuzzerAlerts } from '../BuzzerAlerts/BuzzerAlerts';
import { BrowserCameraUplink } from '../BrowserCameraUplink/BrowserCameraUplink';

export const ProtectedRoute: React.FC = () => {
  const { isAuthenticated, isLoading } = useAuth();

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
