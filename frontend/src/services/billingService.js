import { useAuth } from '../context/AuthContext';

export const isBillingMockEnabled = () =>
  String(process.env.REACT_APP_BILLING_MOCK || '').toLowerCase() === 'true';

const MOCK_DELAY = 600;

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const MOCK_SUBSCRIPTION = {
  plan: 'team',
  status: 'active',
  current_period_end: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString(),
  storage_used: 3.4 * 1024 * 1024 * 1024,
  storage_limit_bytes: 10 * 1024 * 1024 * 1024,
  ai_minutes_used: 42,
  ai_minutes_quota: 300,
};

export const useBillingService = () => {
  const { axiosInstance } = useAuth();

  const createCheckoutSession = async (priceLookupKey) => {
    if (isBillingMockEnabled()) {
      await wait(MOCK_DELAY);
      return { url: `${window.location.origin}/billing/success?mock=checkout` };
    }

    const response = await axiosInstance.post('/billing/checkout/', {
      price_lookup_key: priceLookupKey,
    });
    return response.data;
  };

  const confirmCheckout = async (sessionId) => {
    if (isBillingMockEnabled()) {
      await wait(MOCK_DELAY);
      return MOCK_SUBSCRIPTION;
    }

    const response = await axiosInstance.post('/billing/confirm/', {
      session_id: sessionId,
    });
    return response.data;
  };

  const createPortalSession = async () => {
    if (isBillingMockEnabled()) {
      await wait(MOCK_DELAY);
      return { url: `${window.location.origin}/billing/success?mock=portal` };
    }

    const response = await axiosInstance.post('/billing/portal/');
    return response.data;
  };

  const getSubscription = async () => {
    if (isBillingMockEnabled()) {
      await wait(MOCK_DELAY);
      return MOCK_SUBSCRIPTION;
    }

    try {
      const response = await axiosInstance.get('/billing/subscription/');
      return response.data;
    } catch (error) {
      if (error.response?.status === 404) {
        return null;
      }
      throw error;
    }
  };

  return {
    confirmCheckout,
    createCheckoutSession,
    createPortalSession,
    getSubscription,
  };
};
