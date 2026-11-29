import React from 'react';
import {
  Alert,
  AlertDescription,
  AlertIcon,
  Badge,
  Box,
  Button,
  Card,
  CardBody,
  CardHeader,
  Divider,
  Heading,
  HStack,
  Progress,
  Skeleton,
  SkeletonText,
  Text,
  VStack,
} from '@chakra-ui/react';
import { FiExternalLink } from 'react-icons/fi';
import { useTranslation } from 'react-i18next';
import { getPlanById } from '../../utils/billingPlans';
import { isTrialActive } from '../../utils/subscription';

const GIGABYTE = 1024 * 1024 * 1024;

const formatGB = (bytes) => {
  const value = (Number(bytes) || 0) / GIGABYTE;
  return value >= 10 ? Math.round(value) : Math.round(value * 10) / 10;
};

const getPercent = (used, limit) => {
  const max = Number(limit) || 0;
  if (max <= 0) return 0;
  return Math.min(100, Math.max(0, (Number(used) || 0) / max) * 100);
};

const SubscriptionSummary = ({
  subscription,
  isLoading,
  onManage,
  isManaging,
  canManageBilling,
}) => {
  const { t, i18n } = useTranslation();
  const dateLocale = i18n.language?.startsWith('en') ? 'en-US' : 'fr-FR';

  if (isLoading) {
    return (
      <Card>
        <CardBody>
          <VStack align="stretch" spacing={4}>
            <Skeleton height="24px" width="40%" borderRadius="md" />
            <SkeletonText noOfLines={2} spacing={3} />
            <Skeleton height="10px" borderRadius="full" />
            <Skeleton height="10px" borderRadius="full" />
          </VStack>
        </CardBody>
      </Card>
    );
  }

  const plan = getPlanById(subscription?.plan);
  const status = subscription?.status;
  const isPastDue = status === 'past_due';
  const isTrial = isTrialActive(subscription);
  const storageLimit = subscription?.storage_limit_bytes;
  const storageUsed = subscription?.storage_used;
  const aiQuota = subscription?.ai_minutes_quota;
  const aiUsed = subscription?.ai_minutes_used;

  const statusColor =
    status === 'active' || status === 'trialing'
      ? 'green'
      : status === 'past_due' || status === 'incomplete'
        ? 'red'
        : 'gray';

  const formatDate = (value) =>
    value
      ? new Date(value).toLocaleDateString(dateLocale, {
          year: 'numeric',
          month: 'long',
          day: 'numeric',
        })
      : null;

  const renewalDate = formatDate(subscription?.current_period_end);
  const trialEndDate = formatDate(subscription?.trial_end);

  return (
    <VStack align="stretch" spacing={4}>
      {isTrial && (
        <Alert status="info" borderRadius="lg">
          <AlertIcon />
          <AlertDescription flex="1">
            {t('billing.trialBanner', {
              days: subscription?.trial_days_remaining ?? 30,
            })}
          </AlertDescription>
        </Alert>
      )}

      {isPastDue && (
        <Alert status="warning" borderRadius="lg">
          <AlertIcon />
          <AlertDescription flex="1">
            {t('billing.pastDueWarning')}
          </AlertDescription>
          {canManageBilling && (
            <Button
              size="sm"
              variant="outline"
              onClick={onManage}
              isLoading={isManaging}
              rightIcon={<FiExternalLink aria-hidden="true" />}
            >
              {t('billing.manageSubscription')}
            </Button>
          )}
        </Alert>
      )}

      <Card>
        <CardHeader>
          <HStack justify="space-between" flexWrap="wrap" gap={2}>
            <Heading size="md">{t('billing.mySubscription')}</Heading>
            {subscription ? (
              <Badge colorScheme={statusColor} px={2} py={1}>
                {t(`billing.statuses.${status}`, { defaultValue: status })}
              </Badge>
            ) : null}
          </HStack>
        </CardHeader>
        <CardBody pt={0}>
          {!subscription ? (
            <Text color="gray.500">{t('billing.noSubscription')}</Text>
          ) : (
            <VStack align="stretch" spacing={5}>
              <HStack justify="space-between" flexWrap="wrap" gap={2}>
                <Box>
                  <Text fontSize="sm" color="gray.500">
                    {t('billing.currentPlanLabel')}
                  </Text>
                  <Text fontWeight="600">{plan?.name || subscription.plan}</Text>
                </Box>
                {(isTrial ? trialEndDate : renewalDate) && (
                  <Box textAlign={{ base: 'left', sm: 'right' }}>
                    <Text fontSize="sm" color="gray.500">
                      {isTrial ? t('billing.trialEndsOn') : t('billing.renewsOn')}
                    </Text>
                    <Text fontWeight="600">
                      {isTrial ? trialEndDate : renewalDate}
                    </Text>
                  </Box>
                )}
              </HStack>

              <Divider />

              <Box>
                <HStack justify="space-between" mb={1}>
                  <Text fontSize="sm" fontWeight="500">
                    {t('billing.storage')}
                  </Text>
                  <Text fontSize="sm" color="gray.500">
                    {t('billing.storageUsage', {
                      used: formatGB(storageUsed),
                      limit: formatGB(storageLimit),
                    })}
                  </Text>
                </HStack>
                <Progress
                  value={getPercent(storageUsed, storageLimit)}
                  colorScheme="blue"
                  size="sm"
                  borderRadius="full"
                  aria-label={t('billing.storage')}
                />
              </Box>

              <Box>
                <HStack justify="space-between" mb={1}>
                  <Text fontSize="sm" fontWeight="500">
                    {t('billing.aiMinutes')}
                  </Text>
                  <Text fontSize="sm" color="gray.500">
                    {t('billing.aiMinutesUsage', {
                      used: Number(aiUsed) || 0,
                      limit: Number(aiQuota) || 0,
                    })}
                  </Text>
                </HStack>
                <Progress
                  value={getPercent(aiUsed, aiQuota)}
                  colorScheme="purple"
                  size="sm"
                  borderRadius="full"
                  aria-label={t('billing.aiMinutes')}
                />
              </Box>

              {canManageBilling && (
                <HStack justify="flex-end">
                  <Button
                    leftIcon={<FiExternalLink aria-hidden="true" />}
                    variant="outline"
                    onClick={onManage}
                    isLoading={isManaging}
                  >
                    {t('billing.manageSubscription')}
                  </Button>
                </HStack>
              )}
            </VStack>
          )}
        </CardBody>
      </Card>
    </VStack>
  );
};

export default SubscriptionSummary;
