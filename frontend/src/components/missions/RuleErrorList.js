import React from 'react';
import { Alert, AlertIcon, Box, Text, VStack } from '@chakra-ui/react';
import { useTranslation } from 'react-i18next';

const asError = (field, item, fallbackCode = '') => {
  if (item && typeof item === 'object') {
    const detail = item.detail ?? item.message ?? '';
    if (detail && typeof detail === 'object') {
      return {
        field: item.field || field,
        detail: String(detail.detail || detail.message || JSON.stringify(detail)),
        code: detail.code || item.code || fallbackCode,
      };
    }
    return {
      field: item.field || field,
      detail: String(detail || JSON.stringify(item)),
      code: item.code || fallbackCode,
    };
  }
  return { field, detail: String(item), code: fallbackCode };
};

export const ruleErrorText = (t, error) => {
  if (!error) return '';
  const translated = error.code
    ? t(`missionWorkflow.rules.${error.code}`, { defaultValue: '' })
    : '';
  return translated || error.detail || '';
};

export const extractRuleErrors = (data) => {
  if (!data || typeof data !== 'object') return [];
  // DRF PermissionDenied payloads nest {detail: {detail, code}}.
  if ('detail' in data && !Array.isArray(data.detail)) {
    return [asError('', data.detail, data.code || '')];
  }
  const errors = [];
  Object.entries(data).forEach(([field, value]) => {
    if (field === 'code') return;
    const items = Array.isArray(value) ? value : [value];
    items.forEach((item) => errors.push(asError(field, item)));
  });
  return errors;
};

const RuleErrorList = ({ errors }) => {
  const { t } = useTranslation();
  if (!errors || errors.length === 0) return null;
  return (
    <VStack align="stretch" spacing={2} mb={4}>
      {errors.map((error, index) => (
        <Alert status="warning" borderRadius="md" key={`${error.field}-${index}`}>
          <AlertIcon />
          <Box>
            {error.field && (
              <Text fontWeight="bold" fontSize="sm">{error.field}</Text>
            )}
            <Text fontSize="sm">{ruleErrorText(t, error)}</Text>
          </Box>
        </Alert>
      ))}
    </VStack>
  );
};

export default RuleErrorList;
