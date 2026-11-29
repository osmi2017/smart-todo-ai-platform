import React, { useState } from 'react';
import {
  Alert,
  AlertDescription,
  AlertIcon,
  Badge,
  Box,
  Button,
  ButtonGroup,
  Heading,
  HStack,
  SimpleGrid,
  Text,
  useToast,
  VStack,
} from '@chakra-ui/react';
import { useQuery } from 'react-query';
import { Link as RouterLink } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import { useBillingService } from '../services/billingService';
import { BILLING_CYCLES, PLANS, getPriceLookupKey } from '../utils/billingPlans';
import { hasActiveSubscription, isTrialExpired } from '../utils/subscription';
import PlanCard from '../components/billing/PlanCard';
import SubscriptionSummary from '../components/billing/SubscriptionSummary';

const Billing = () => {
  const { t } = useTranslation();
  const toast = useToast();
  const { user, isAdmin, isSuperAdmin } = useAuth();
  const billingService = useBillingService();
  const [cycle, setCycle] = useState(BILLING_CYCLES.MONTHLY);
  const [pendingLookupKey, setPendingLookupKey] = useState(null);
  const [isManaging, setIsManaging] = useState(false);

  const canManageBilling = isAdmin || isSuperAdmin || ['admin', 'superadmin'].includes(user?.role);

  const {
    data: subscription,
    isLoading,
    error,
    refetch,
  } = useQuery('billing-subscription', () => billingService.getSubscription(), {
    retry: 1,
    enabled: !isSuperAdmin,
  });

  // Les SuperAdmins ont un accès illimité : aucun abonnement ni paiement.
  if (isSuperAdmin) {
    return (
      <Box p={{ base: 4, md: 8 }}>
        <VStack align="stretch" spacing={6}>
          <Box>
            <Heading size="lg">{t('billing.title')}</Heading>
            <Text color="gray.500" mt={1}>
              {t('billing.subtitle')}
            </Text>
          </Box>

          <Alert status="success" borderRadius="lg">
            <AlertIcon />
            <AlertDescription flex="1">
              <Text fontWeight="600">{t('billing.superAdminFullAccessTitle')}</Text>
              <Text fontSize="sm" mt={1}>
                {t('billing.superAdminFullAccess')}
              </Text>
            </AlertDescription>
          </Alert>

          <Button as={RouterLink} to="/dashboard" colorScheme="brand" alignSelf="flex-start">
            {t('billing.goToDashboard')}
          </Button>
        </VStack>
      </Box>
    );
  }

  const currentPlanId = subscription?.plan || null;
  const isSubscriptionMissing = !isLoading && !error && !hasActiveSubscription(subscription);
  const trialExpired = isTrialExpired(subscription);

  const redirectTo = (url) => {
    if (!url) {
      throw new Error('missing_redirect_url');
    }
    window.location.assign(url);
  };

  const handleSelectPlan = async (plan) => {
    if (!canManageBilling) return;
    const priceLookupKey = getPriceLookupKey(plan.id, cycle);
    setPendingLookupKey(priceLookupKey);
    try {
      const { url } = await billingService.createCheckoutSession(priceLookupKey);
      redirectTo(url);
    } catch (err) {
      toast({
        title: t('billing.checkoutErrorTitle'),
        description: err.response?.data?.detail || t('billing.checkoutError'),
        status: 'error',
        duration: 5000,
      });
      setPendingLookupKey(null);
    }
  };

  const handleManageSubscription = async () => {
    if (!canManageBilling) return;
    setIsManaging(true);
    try {
      const { url } = await billingService.createPortalSession();
      redirectTo(url);
    } catch (err) {
      toast({
        title: t('billing.portalErrorTitle'),
        description: err.response?.data?.detail || t('billing.portalError'),
        status: 'error',
        duration: 5000,
      });
      setIsManaging(false);
    }
  };

  return (
    <Box p={{ base: 4, md: 8 }}>
      <VStack align="stretch" spacing={6}>
        <Box>
          <Heading size="lg">{t('billing.title')}</Heading>
          <Text color="gray.500" mt={1}>
            {t('billing.subtitle')}
          </Text>
        </Box>

        {isSubscriptionMissing && (
          <Alert status="warning" borderRadius="lg">
            <AlertIcon />
            <AlertDescription>
              {trialExpired ? t('billing.trialExpired') : t('billing.accessRestricted')}
            </AlertDescription>
          </Alert>
        )}

        {!canManageBilling && (
          <Alert status="info" borderRadius="lg">
            <AlertIcon />
            <AlertDescription>{t('billing.readOnlyNotice')}</AlertDescription>
          </Alert>
        )}

        {error ? (
          <Alert status="error" borderRadius="lg">
            <AlertIcon />
            <AlertDescription flex="1">{t('billing.subscriptionError')}</AlertDescription>
            <Button size="sm" variant="outline" onClick={() => refetch()}>
              {t('common.retry')}
            </Button>
          </Alert>
        ) : (
          <SubscriptionSummary
            subscription={subscription}
            isLoading={isLoading}
            onManage={handleManageSubscription}
            isManaging={isManaging}
            canManageBilling={canManageBilling}
          />
        )}

        <HStack justify="space-between" flexWrap="wrap" gap={3}>
          <Heading size="md">{t('billing.plansTitle')}</Heading>
          <HStack spacing={2}>
            {cycle === BILLING_CYCLES.YEARLY && (
              <Badge colorScheme="green" variant="subtle">
                {t('billing.twoMonthsFree')}
              </Badge>
            )}
            <ButtonGroup size="sm" isAttached variant="outline">
              <Button
                aria-pressed={cycle === BILLING_CYCLES.MONTHLY}
                colorScheme={cycle === BILLING_CYCLES.MONTHLY ? 'brand' : 'gray'}
                variant={cycle === BILLING_CYCLES.MONTHLY ? 'solid' : 'outline'}
                onClick={() => setCycle(BILLING_CYCLES.MONTHLY)}
              >
                {t('billing.monthly')}
              </Button>
              <Button
                aria-pressed={cycle === BILLING_CYCLES.YEARLY}
                colorScheme={cycle === BILLING_CYCLES.YEARLY ? 'brand' : 'gray'}
                variant={cycle === BILLING_CYCLES.YEARLY ? 'solid' : 'outline'}
                onClick={() => setCycle(BILLING_CYCLES.YEARLY)}
              >
                {t('billing.yearly')}
              </Button>
            </ButtonGroup>
          </HStack>
        </HStack>

        <SimpleGrid columns={{ base: 1, md: 3 }} spacing={6} alignItems="stretch">
          {PLANS.map((plan) => (
            <PlanCard
              key={plan.id}
              plan={plan}
              cycle={cycle}
              currentPlanId={currentPlanId}
              canManageBilling={canManageBilling}
              pendingLookupKey={pendingLookupKey}
              onSelect={handleSelectPlan}
            />
          ))}
        </SimpleGrid>
      </VStack>
    </Box>
  );
};

export default Billing;
