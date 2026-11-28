import React, { useEffect } from 'react';
import { Link as RouterLink } from 'react-router-dom';
import {
  Box,
  Button,
  Card,
  CardBody,
  Center,
  HStack,
  Icon,
  Text,
  VStack,
} from '@chakra-ui/react';
import { FiCheckCircle } from 'react-icons/fi';
import { useQueryClient } from 'react-query';
import { useTranslation } from 'react-i18next';

const BillingSuccess = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  useEffect(() => {
    queryClient.invalidateQueries('billing-subscription');
  }, [queryClient]);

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
              <Text color="gray.500">{t('billing.successMessage')}</Text>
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
