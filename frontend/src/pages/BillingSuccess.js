import React, { useEffect, useRef, useState } from 'react';
import { Link as RouterLink, useLocation } from 'react-router-dom';
import {
  Box,
  Button,
  Card,
  CardBody,
  Center,
  HStack,
  Icon,
  Spinner,
  Text,
  VStack,
} from '@chakra-ui/react';
import { FiCheckCircle } from 'react-icons/fi';
import { useQueryClient } from 'react-query';
import { useTranslation } from 'react-i18next';
import { useBillingService } from '../services/billingService';

const BillingSuccess = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const location = useLocation();
  const billingService = useBillingService();
  const billingServiceRef = useRef(billingService);
  billingServiceRef.current = billingService;

  const sessionId = new URLSearchParams(location.search).get('session_id');
  const [isConfirming, setIsConfirming] = useState(Boolean(sessionId));
  const [confirmError, setConfirmError] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const refresh = async () => {
      if (sessionId) {
        try {
          const subscription = await billingServiceRef.current.confirmCheckout(
            sessionId
          );
          if (!cancelled) {
            queryClient.setQueryData('billing-subscription', subscription);
          }
        } catch (error) {
          if (!cancelled) {
            setConfirmError(true);
          }
        }
      }

      await queryClient.invalidateQueries('billing-subscription');
      if (!cancelled) {
        setIsConfirming(false);
      }
    };

    refresh();
    return () => {
      cancelled = true;
    };
  }, [sessionId, queryClient]);

  return (
    <Box p={{ base: 4, md: 8 }}>
      <Center>
        <Card maxW="lg" width="100%">
          <CardBody>
            <VStack spacing={4} textAlign="center" py={6}>
              <Icon as={FiCheckCircle} boxSize={16} color="green.500" aria-hidden="true" />
              <Text fontSize="2xl" fontWeight="700">
                {t('billing.successTitle')}
              </Text>
              <Text color="gray.500">
                {isConfirming ? t('billing.confirming') : t('billing.successMessage')}
              </Text>
              {isConfirming && <Spinner color="brand.500" />}
              {confirmError && (
                <Text color="orange.500" fontSize="sm">
                  {t('billing.confirmError')}
                </Text>
              )}
              <HStack spacing={3} pt={2}>
                <Button as={RouterLink} to="/billing" colorScheme="brand">
                  {t('billing.backToBilling')}
                </Button>
                <Button as={RouterLink} to="/dashboard" variant="outline">
                  {t('billing.goToDashboard')}
                </Button>
              </HStack>
            </VStack>
          </CardBody>
        </Card>
      </Center>
    </Box>
  );
};

export default BillingSuccess;
