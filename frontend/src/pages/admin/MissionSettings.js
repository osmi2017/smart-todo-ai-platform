import React, { useEffect, useMemo, useState } from 'react';
import {
  Box, Heading, HStack, VStack, FormControl, FormLabel, Select, Button,
  Text, Tag, TagLabel, TagCloseButton, Wrap, WrapItem, Spinner, Alert,
  AlertIcon, useToast,
} from '@chakra-ui/react';
import { useQuery, useMutation, useQueryClient } from 'react-query';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../../context/AuthContext';
import SearchableSelect from '../../components/SearchableSelect';

const labelFor = (code, catalog) => {
  const name = catalog[code];
  const readable = Array.isArray(name) ? name[0] : name;
  return `${String(code).toUpperCase()} — ${readable || String(code).toUpperCase()}`;
};

const MissionSettings = () => {
  const { t } = useTranslation();
  const { axiosInstance, user, isSuperAdmin } = useAuth();
  const toast = useToast();
  const queryClient = useQueryClient();

  const [selectedCompanyId, setSelectedCompanyId] = useState('');
  const [pendingCurrency, setPendingCurrency] = useState('');
  const [form, setForm] = useState({
    default_currency: 'xof',
    supported_currencies: ['xof'],
  });

  const { data: companies = [] } = useQuery(
    'mission-settings-companies',
    async () => {
      if (!isSuperAdmin) return [];
      const response = await axiosInstance.get('/companies/', { params: { page_size: 200 } });
      return Array.isArray(response.data) ? response.data : response.data.results || [];
    },
    { enabled: isSuperAdmin },
  );

  useEffect(() => {
    if (isSuperAdmin && !selectedCompanyId && companies.length) {
      setSelectedCompanyId(String(companies[0].id));
    }
  }, [isSuperAdmin, companies, selectedCompanyId]);

  const companyId = isSuperAdmin ? selectedCompanyId : user?.company?.id;

  const { data: settings, isLoading } = useQuery(
    ['mission-settings', companyId],
    async () => {
      if (!companyId) return null;
      const url = isSuperAdmin
        ? `/mission-settings/?company_id=${companyId}`
        : '/mission-settings/';
      const response = await axiosInstance.get(url);
      const list = Array.isArray(response.data) ? response.data : response.data.results || [];
      return list[0] || null;
    },
    { enabled: Boolean(companyId) },
  );

  const { data: catalog = {} } = useQuery(
    'currency-catalog',
    async () => {
      const response = await axiosInstance.get('/currencies/');
      return response.data || {};
    },
    { retry: 1 },
  );

  useEffect(() => {
    const defaultCurrency = settings?.default_currency || 'xof';
    const supported = settings?.supported_currencies?.length
      ? [...settings.supported_currencies]
      : [defaultCurrency];
    setForm({ default_currency: defaultCurrency, supported_currencies: supported });
    setPendingCurrency('');
  }, [settings]);

  const addOptions = useMemo(
    () => Object.keys(catalog)
      .filter((code) => !form.supported_currencies.includes(code))
      .map((code) => ({ value: code, label: labelFor(code, catalog) })),
    [catalog, form.supported_currencies],
  );

  const defaultOptions = useMemo(
    () => [...form.supported_currencies]
      .sort((a, b) => {
        if (a === form.default_currency) return -1;
        if (b === form.default_currency) return 1;
        return 0;
      })
      .map((code) => ({ value: code, label: String(code).toUpperCase() })),
    [form.supported_currencies, form.default_currency],
  );

  const saveMutation = useMutation(
    async () => {
      const payload = {
        default_currency: form.default_currency,
        supported_currencies: form.supported_currencies,
      };
      if (settings) {
        return axiosInstance.patch(`/mission-settings/${settings.id}/`, payload);
      }
      if (isSuperAdmin) {
        payload.company_id = companyId;
      }
      return axiosInstance.post('/mission-settings/', payload);
    },
    {
      onSuccess: () => {
        queryClient.invalidateQueries(['mission-settings', companyId]);
        toast({ title: t('admin.currencySettingsSaved'), status: 'success', duration: 3000 });
      },
      onError: (err) => {
        const data = err.response?.data;
        toast({
          title: t('common.error'),
          description: (typeof data?.detail === 'string' && data.detail)
            || JSON.stringify(data || t('common.unknownError')),
          status: 'error',
          duration: 4000,
        });
      },
    },
  );

  const addCurrency = (code) => {
    if (!code || form.supported_currencies.includes(code)) return;
    setForm((prev) => ({
      ...prev,
      supported_currencies: [...prev.supported_currencies, code],
    }));
    setPendingCurrency('');
  };

  const removeCurrency = (code) => {
    if (code === form.default_currency) {
      toast({ title: t('admin.cannotRemoveDefault'), status: 'warning', duration: 3000 });
      return;
    }
    setForm((prev) => ({
      ...prev,
      supported_currencies: prev.supported_currencies.filter((item) => item !== code),
    }));
  };

  return (
    <Box p={8} maxW="800px">
      <Heading size="lg" mb={2}>{t('admin.currencySettings')}</Heading>
      <Text color="gray.500" mb={6}>{t('admin.currencySettingsDescription')}</Text>

      {!companyId ? (
        <Alert status="warning"><AlertIcon />{t('admin.selectCompany')}</Alert>
      ) : (
        <VStack align="stretch" spacing={6}>
          {isSuperAdmin && (
            <FormControl>
              <FormLabel>{t('admin.selectCompany')}</FormLabel>
              <Select
                value={selectedCompanyId}
                onChange={(e) => setSelectedCompanyId(e.target.value)}
              >
                {companies.map((company) => (
                  <option key={company.id} value={company.id}>{company.name}</option>
                ))}
              </Select>
            </FormControl>
          )}

          {isLoading ? (
            <HStack><Spinner size="sm" /><Text>{t('common.loading')}</Text></HStack>
          ) : (
            <>
              <FormControl>
                <FormLabel>{t('admin.supportedCurrencies')}</FormLabel>
                <Wrap spacing={2} mb={3}>
                  {form.supported_currencies.length === 0 && (
                    <Text fontSize="sm" color="gray.500">{t('admin.noCurrencies')}</Text>
                  )}
                  {form.supported_currencies.map((code) => (
                    <WrapItem key={code}>
                      <Tag colorScheme={code === form.default_currency ? 'brand' : 'gray'}>
                        <TagLabel>{labelFor(code, catalog)}</TagLabel>
                        <TagCloseButton onClick={() => removeCurrency(code)} />
                      </Tag>
                    </WrapItem>
                  ))}
                </Wrap>
                <SearchableSelect
                  value={pendingCurrency}
                  onChange={(code) => addCurrency(code)}
                  options={addOptions}
                  placeholder={t('admin.addCurrency')}
                  searchPlaceholder={t('missions.form.selectCurrency')}
                  emptyMessage={t('missions.form.noResults')}
                />
              </FormControl>

              <FormControl>
                <FormLabel>{t('admin.defaultCurrency')}</FormLabel>
                <Select
                  value={form.default_currency}
                  onChange={(e) => setForm((prev) => ({ ...prev, default_currency: e.target.value }))}
                >
                  {defaultOptions.map((option) => (
                    <option key={option.value} value={option.value}>{option.label}</option>
                  ))}
                </Select>
                <Text fontSize="xs" color="gray.500" mt={1}>
                  {t('admin.defaultCurrencyHint')}
                </Text>
              </FormControl>

              <HStack>
                <Button
                  colorScheme="blue"
                  onClick={() => saveMutation.mutate()}
                  isLoading={saveMutation.isLoading}
                  isDisabled={form.supported_currencies.length === 0}
                >
                  {t('common.save')}
                </Button>
              </HStack>
            </>
          )}
        </VStack>
      )}
    </Box>
  );
};

export default MissionSettings;
