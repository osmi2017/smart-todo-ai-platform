export const BILLING_CYCLES = {
  MONTHLY: 'month',
  YEARLY: 'year',
};

export const PLANS = [
  {
    id: 'starter',
    name: 'Starter',
    order: 0,
    popular: false,
    pricing: { month: 12, year: 120 },
    storageGB: 1,
    maxUsers: 5,
    aiMinutes: 0,
    mlPredictions: false,
    missions: false,
    videoMeetings: false,
    businessFeatures: false,
  },
  {
    id: 'team',
    name: 'Team',
    order: 1,
    popular: true,
    pricing: { month: 39, year: 390 },
    storageGB: 10,
    maxUsers: 25,
    aiMinutes: 300,
    mlPredictions: true,
    missions: true,
    videoMeetings: true,
    businessFeatures: false,
  },
  {
    id: 'business',
    name: 'Business',
    order: 2,
    popular: false,
    pricing: { month: 99, year: 990 },
    storageGB: 100,
    maxUsers: 100,
    aiMinutes: 1500,
    mlPredictions: true,
    missions: true,
    videoMeetings: true,
    businessFeatures: true,
  },
];

export const getPlanById = (planId) =>
  PLANS.find((plan) => plan.id === planId) || null;

export const getPriceLookupKey = (planId, cycle) =>
  `smart_todo_${planId}_${cycle === BILLING_CYCLES.YEARLY ? 'year' : 'month'}`;

export const getMonthlyEquivalent = (plan, cycle) =>
  cycle === BILLING_CYCLES.YEARLY
    ? Math.round((plan.pricing.year / 12) * 100) / 100
    : plan.pricing.month;

export const getPlanAction = (currentPlanId, targetPlan) => {
  if (!targetPlan) return 'choose';
  if (!currentPlanId) return 'choose';

  const current = getPlanById(currentPlanId);
  if (!current) return 'choose';
  if (current.id === targetPlan.id) return 'current';
  return targetPlan.order > current.order ? 'upgrade' : 'downgrade';
};
