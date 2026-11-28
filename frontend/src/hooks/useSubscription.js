import { useQuery } from 'react-query';
import { useBillingService } from '../services/billingService';

export const useSubscription = (options = {}) => {
  const billingService = useBillingService();

  return useQuery('billing-subscription', () => billingService.getSubscription(), {
    retry: 1,
    staleTime: 5 * 60 * 1000,
    ...options,
  });
};
