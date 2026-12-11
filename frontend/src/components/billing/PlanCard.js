import React from 'react';
import {
  Badge,
  Box,
  Button,
  Card,
  CardBody,
  CardFooter,
  CardHeader,
  Divider,
  HStack,
  Icon,
  List,
  ListItem,
  Text,
  VStack,
} from '@chakra-ui/react';
import { FiCheck, FiX } from 'react-icons/fi';
import { useTranslation } from 'react-i18next';
import {
  BILLING_CYCLES,
  getMonthlyEquivalent,
  getPlanAction,
  getPriceLookupKey,
} from '../../utils/billingPlans';

const PlanCard = ({
  plan,
  cycle,
  currentPlanId,
  canManageBilling,
  pendingLookupKey,
  onSelect,
}) => {
  const { t } = useTranslation();
  const lookupKey = getPriceLookupKey(plan.id, cycle);
  const monthlyEquivalent = getMonthlyEquivalent(plan, cycle);
  const isYearly = cycle === BILLING_CYCLES.YEARLY;
  const action = getPlanAction(currentPlanId, plan);

  const features = [
    {
      key: 'storage',
      label: t('billing.features.storage', { count: plan.storageGB }),
      included: true,
    },
    {
      key: 'users',
      label: t('billing.features.maxUsers', { count: plan.maxUsers }),
      included: true,
    },
    {
      key: 'aiMinutes',
      label:
        plan.aiMinutes > 0
          ? t('billing.features.aiMinutes', { count: plan.aiMinutes })
          : t('billing.features.aiMinutesNone'),
      included: plan.aiMinutes > 0,
    },
    {
      key: 'mlPredictions',
      label: t('billing.features.mlPredictions'),
      included: plan.mlPredictions,
    },
    {
      key: 'missions',
      label: t('billing.features.missions'),
      included: plan.missions,
    },
    {
      key: 'videoMeetings',
      label: t('billing.features.videoMeetings'),
      included: plan.videoMeetings,
    },
    {
      key: 'businessFeatures',
      label: t('billing.features.businessFeatures'),
      included: plan.businessFeatures,
    },
  ];

  const actionLabels = {
    choose: t('billing.choosePlan'),
    current: t('billing.currentPlan'),
    upgrade: t('billing.upgradeTo', { plan: plan.name }),
    downgrade: t('billing.downgradeTo', { plan: plan.name }),
  };

  const isCurrent = action === 'current';
  const isDisabled = isCurrent || !canManageBilling;
  const isLoading = pendingLookupKey === lookupKey;

  return (
    <Card
      position="relative"
      borderColor={plan.popular ? 'brand.400' : 'gray.100'}
      borderWidth={plan.popular ? '2px' : '1px'}
      boxShadow={plan.popular ? 'lg' : 'sm'}
      height="100%"
      display="flex"
      flexDirection="column"
    >
      {plan.popular && (
        <Badge
          position="absolute"
          top={-3}
          left="50%"
          transform="translateX(-50%)"
          colorScheme="brand"
          px={3}
          py={1}
          fontSize="xs"
          textTransform="uppercase"
          letterSpacing="wide"
        >
          {t('billing.mostPopular')}
        </Badge>
      )}

      <CardHeader pb={0}>
        <Text fontWeight="700" fontSize="lg">
          {plan.name}
        </Text>
      </CardHeader>

      <CardBody>
        <VStack align="stretch" spacing={4}>
          <Box>
            <HStack align="baseline" spacing={1}>
              <Text fontSize="3xl" fontWeight="700">
                ${isYearly ? plan.pricing.year : plan.pricing.month}
              </Text>
              <Text color="gray.500" fontSize="sm">
                {isYearly ? t('billing.perYear') : t('billing.perMonth')}
              </Text>
            </HStack>
            {isYearly && (
              <HStack spacing={2} mt={1} flexWrap="wrap">
                <Text fontSize="sm" color="gray.500">
                  ${monthlyEquivalent} {t('billing.perMonth')}
                </Text>
                <Badge colorScheme="green" variant="subtle">
                  {t('billing.twoMonthsFree')}
                </Badge>
              </HStack>
            )}
          </Box>

          <Divider />

          <List spacing={2.5}>
            {features.map((feature) => (
              <ListItem key={feature.key} display="flex" alignItems="flex-start">
                <Icon
                  as={feature.included ? FiCheck : FiX}
                  color={feature.included ? 'green.500' : 'gray.300'}
                  boxSize={4}
                  mt={1}
                  mr={2}
                  flexShrink={0}
                  aria-hidden="true"
                />
                <Text
                  fontSize="sm"
                  color={feature.included ? 'gray.700' : 'gray.400'}
                  textDecoration={feature.included ? 'none' : 'line-through'}
                >
                  {feature.label}
                </Text>
              </ListItem>
            ))}
          </List>
        </VStack>
      </CardBody>

      <CardFooter pt={0}>
        <Button
          width="100%"
          colorScheme={plan.popular ? 'brand' : 'gray'}
          variant={isCurrent ? 'outline' : 'solid'}
          isDisabled={isDisabled}
          isLoading={isLoading}
          onClick={() => onSelect(plan)}
        >
          {actionLabels[action]}
        </Button>
      </CardFooter>
    </Card>
  );
};

export default PlanCard;
