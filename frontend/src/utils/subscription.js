export const ACTIVE_SUBSCRIPTION_STATUSES = ['active', 'trialing'];

export const isActiveSubscriptionStatus = (status) =>
  ACTIVE_SUBSCRIPTION_STATUSES.includes(status);

/**
 * A trial is only active while its end date is still in the future.
 * A missing date is treated as active for backwards compatibility with
 * older trialing subscriptions that do not carry a trial_end yet.
 */
export const isTrialActive = (subscription) => {
  if (subscription?.status !== 'trialing') return false;
  if (!subscription.trial_end) return true;
  return new Date(subscription.trial_end).getTime() > Date.now();
};

export const isTrialExpired = (subscription) =>
  subscription?.status === 'trialing' &&
  Boolean(subscription.trial_end) &&
  new Date(subscription.trial_end).getTime() <= Date.now();

export const hasActiveSubscription = (subscription) =>
  subscription?.status === 'active' || isTrialActive(subscription);
