import React from 'react';
import { Link as RouterLink } from 'react-router-dom';
import {
  Box,
  Button,
  Card,
  CardBody,
  Center,
  Icon,
  Text,
  VStack,
} from '@chakra-ui/react';
import { FiXCircle } from 'react-icons/fi';
import { useTranslation } from 'react-i18next';

const BillingCancel = () => {
  const { t } = useTranslation();

  return (
    <Box p={{ base: 4, md: 8 }}>
      <Center>
        <Card maxW="lg" width="100%">
          <CardBody>
            <VStack spacing={4} textAlign="center" py={6}>
              <Icon as={FiXCircle} boxSize={16} color="gray.400" aria-hidden="true" />
              <Text fontSize="2xl" fontWeight="700">
                {t('billing.cancelTitle')}
              </Text>
              <Text color="gray.500">{t('billing.cancelMessage')}</Text>
              <Button as={RouterLink} to="/billing" colorScheme="brand" mt={2}>
                {t('billing.backToBilling')}
              </Button>
            </VStack>
          </CardBody>
        </Card>
      </Center>
    </Box>
  );
};

export default BillingCancel;
