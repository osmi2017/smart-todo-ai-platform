import { useAuth } from '../context/AuthContext';
import { useSubscription } from './useSubscription';
import { hasActiveSubscription } from '../utils/subscription';

/**
 * Shared subscription gate for navigation and UI.
 * SuperAdmins always have access, even without a subscription record.
 */
export const useSubscriptionAccess = (options = {}) => {
  const { isAuthenticated, loading, isSuperAdmin } = useAuth();
  const query = useSubscription({
    enabled: isAuthenticated && !loading,
    ...options,
  });

  const subscribed = hasActiveSubscription(query.data);
  const hasAccess = isSuperAdmin || subscribed;
  const isLocked = isAuthenticated && !loading && !query.isLoading && !hasAccess;

  return {
    ...query,
    subscribed,
    hasAccess,
    isLocked,
  };
};
