import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { Spinner, Center } from '@chakra-ui/react';
import { useAuth } from '../context/AuthContext';
import { useSubscriptionAccess } from '../hooks/useSubscriptionAccess';

const BILLING_PATHS = ['/billing', '/billing/success', '/billing/cancel'];

const isBillingRoute = (pathname) =>
  BILLING_PATHS.some((path) => pathname === path || pathname.startsWith(`${path}/`));

const PrivateRoute = ({ children }) => {
  const { isAuthenticated, loading } = useAuth();
  const { isLoading: isSubscriptionLoading, isLocked } = useSubscriptionAccess();
  const location = useLocation();

  if (loading || (isAuthenticated && isSubscriptionLoading)) {
    return (
      <Center h="100vh">
        <Spinner size="xl" color="blue.500" thickness="4px" />
      </Center>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  if (isLocked && !isBillingRoute(location.pathname)) {
    return <Navigate to="/billing" replace state={{ subscriptionRequired: true, from: location }} />;
  }

  return children;
};

export default PrivateRoute;
