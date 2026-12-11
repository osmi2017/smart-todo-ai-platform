import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Alert, AlertIcon, Badge, Box, Button, Collapse, Flex, FormControl,
  FormLabel, Heading, HStack, IconButton, Input, NumberInput, NumberInputField,
  Select, SimpleGrid, Stat, StatLabel, StatNumber, Table, Tbody, Td, Text,
  Th, Thead, Tr, useColorModeValue, useToast, VStack,
} from '@chakra-ui/react';
import { FiCheck, FiChevronDown, FiClock, FiUpload } from 'react-icons/fi';
import { useAuth } from '../../context/AuthContext';
import { useMissionService } from '../../services/missionService';
import RuleErrorList, { extractRuleErrors, ruleErrorText } from './RuleErrorList';

const STATES = ['draft', 'submitted', 'approved', 'in_progress', 'report_submitted', 'settled'];
const STATE_INDEX = Object.fromEntries(STATES.map((state, index) => [state, index]));

// The server decides which actions are allowed; the UI only renders them.
const ACTIONS = [
  { name: 'submit', method: 'submitMission', labelKey: 'submit', color: 'blue' },
  { name: 'justify_cap', method: 'justifyCap', labelKey: 'justify_cap', color: 'purple', justification: true },
  { name: 'approve', method: 'approveMission', labelKey: 'approve', color: 'green' },
  { name: 'reject', method: 'rejectMission', labelKey: 'reject', color: 'red', comment: true },
  { name: 'resubmit', method: 'resubmitMission', labelKey: 'resubmit', color: 'blue', costs: true },
  { name: 'start', method: 'startWorkflow', labelKey: 'start', color: 'orange' },
  { name: 'record_advance', method: 'recordAdvance', labelKey: 'record_advance', color: 'teal' },
  { name: 'submit_report', method: 'submitReport', labelKey: 'submit_report', color: 'teal' },
  { name: 'settle', method: 'settleMission', labelKey: 'settle', color: 'green' },
  { name: 'cancel', method: 'cancelMission', labelKey: 'cancel', color: 'red', comment: true },
];

const COST_FIELDS = [
  ['cost_per_diem', 'missions.perDiem'],
  ['cost_accommodation', 'missions.accommodation'],
  ['cost_transport', 'missions.transport'],
  ['cost_other', 'missions.otherExpenses'],
];

const WorkflowStepper = ({ status }) => {
  const { t } = useTranslation();
  const current = STATE_INDEX[status] ?? -1;
  if (['cancelled', 'rejected'].includes(status)) {
    return (
      <Alert status="info" borderRadius="md" mb={4}>
        <AlertIcon />
        <Text fontSize="sm">
          {t(`missionWorkflow.states.${status}`)} — {t('missionWorkflow.terminalHint')}
        </Text>
      </Alert>
    );
  }
  return (
    <Flex align="center" flexWrap="wrap" gap={1} mb={5}>
      {STATES.map((state, index) => (
        <React.Fragment key={state}>
          <Badge
            colorScheme={index <= current ? 'green' : 'gray'}
            variant={index === current ? 'solid' : 'subtle'}
            borderRadius="full"
            px={3}
            py={1}
          >
            {index <= current && <FiCheck style={{ display: 'inline', marginRight: 4 }} />}
            {t(`missionWorkflow.states.${state}`)}
          </Badge>
          {index < STATES.length - 1 && <Text color="gray.400">→</Text>}
        </React.Fragment>
      ))}
    </Flex>
  );
};

const MissionWorkflow = ({ mission, onRefresh }) => {
  const { t, i18n } = useTranslation();
  const toast = useToast();
  const { axiosInstance } = useAuth();
  const missionService = useMissionService();
  const cardBg = useColorModeValue('white', 'gray.800');
  const borderColor = useColorModeValue('gray.200', 'gray.600');
  const locale = i18n.language === 'fr' ? 'fr-FR' : 'en-US';

  const [errors, setErrors] = useState([]);
  const [busy, setBusy] = useState(null);
  const [history, setHistory] = useState([]);
  const [allowedActions, setAllowedActions] = useState({});
  const [showExpenseForm, setShowExpenseForm] = useState(false);
  const [receiptFile, setReceiptFile] = useState(null);
  const [expenseForm, setExpenseForm] = useState({
    type: 'transport', amount: '', date: new Date().toISOString().slice(0, 10),
  });
  const [advanceForm, setAdvanceForm] = useState({
    amount: '', date: new Date().toISOString().slice(0, 10), method: 'bank_transfer',
  });
  const [resubmitCosts, setResubmitCosts] = useState({});

  const status = mission.status;
  const expenses = mission.expenses || [];
  const settlement = mission.settlement;
  const currency = mission.currency || 'xof';

  const formatMoney = (value, code = currency) => {
    const amount = Number(value || 0);
    try {
      return new Intl.NumberFormat(locale, {
        style: 'currency', currency: code.toUpperCase(),
      }).format(amount);
    } catch (e) {
      return `${amount} ${code.toUpperCase()}`;
    }
  };

  const fetchAuxData = async () => {
    if (!mission?.id) return;
    const [historyData, actionsData] = await Promise.allSettled([
      missionService.getMissionHistory(mission.id),
      missionService.getAvailableActions(mission.id),
    ]);
    setHistory(
      historyData.status === 'fulfilled'
        ? (Array.isArray(historyData.value) ? historyData.value : historyData.value.results || [])
        : []
    );
    setAllowedActions(actionsData.status === 'fulfilled' ? actionsData.value || {} : {});
  };

  useEffect(() => {
    fetchAuxData();
  }, [mission?.id, status]); // eslint-disable-line

  useEffect(() => {
    const costs = {};
    COST_FIELDS.forEach(([field]) => {
      costs[field] = mission[field] ?? 0;
    });
    setResubmitCosts(costs);
  }, [mission?.id]);

  const handleError = (error, fallbackKey) => {
    const data = error.response?.data;
    const ruleErrors = extractRuleErrors(data);
    setErrors(ruleErrors);
    let description = ruleErrorText(t, ruleErrors[0]);
    if (!description && data && typeof data.detail === 'string') description = data.detail;
    if (error.response?.status === 413) {
      description = data?.error || t('missionWorkflow.rules.quota_exceeded');
      setErrors([{ field: 'receipt', detail: description, code: 'quota_exceeded' }]);
    }
    toast({
      title: t(fallbackKey),
      description: description || t('common.unknownError'),
      status: 'error', duration: 5000,
    });
  };

  const refresh = async () => {
    await onRefresh();
    await fetchAuxData();
  };

  const runAction = async (action) => {
    let data = {};
    if (action.comment) {
      const comment = window.prompt(t('missionWorkflow.commentPrompt'));
      if (!comment) return;
      data.comment = comment;
    }
    if (action.justification) {
      const justification = window.prompt(t('missionWorkflow.justificationPrompt'));
      if (!justification) return;
      data.justification = justification;
    }
    if (action.costs) data = { ...data, ...resubmitCosts };
    setBusy(action.name);
    setErrors([]);
    try {
      await missionService[action.method](mission.id, data);
      toast({ title: t('missions.updatedSuccess'), status: 'success', duration: 2000 });
      await refresh();
    } catch (error) {
      handleError(error, 'missions.updateError');
    } finally {
      setBusy(null);
    }
  };

  const actionButtons = ACTIONS.filter((action) => allowedActions[action.name]).map((action) => (
    <Button
      key={action.name}
      size="sm"
      colorScheme={action.color}
      variant="outline"
      isLoading={busy === action.name}
      onClick={() => runAction(action)}
    >
      {t(`missionWorkflow.actions.${action.labelKey}`)}
    </Button>
  ));

  const addExpense = async () => {
    setBusy('createExpense');
    setErrors([]);
    try {
      let receiptId = null;
      if (receiptFile) {
        const formData = new FormData();
        formData.append('file', receiptFile);
        formData.append('mission', mission.id);
        formData.append('category', 'receipt');
        const uploaded = await axiosInstance.post('/files/', formData, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        receiptId = uploaded.data.id;
      }
      await missionService.createExpense({
        mission: mission.id,
        type: expenseForm.type,
        amount: expenseForm.amount,
        date: expenseForm.date,
        currency: mission.currency,
        receipt: receiptId,
      });
      setExpenseForm({ type: 'transport', amount: '', date: new Date().toISOString().slice(0, 10) });
      setReceiptFile(null);
      setShowExpenseForm(false);
      await refresh();
    } catch (error) {
      handleError(error, 'missions.updateError');
    } finally {
      setBusy(null);
    }
  };

  const recordAdvance = async () => {
    setBusy('record_advance');
    setErrors([]);
    try {
      await missionService.recordAdvance(mission.id, advanceForm);
      toast({ title: t('missions.updatedSuccess'), status: 'success', duration: 2000 });
      await refresh();
    } catch (error) {
      handleError(error, 'missions.updateError');
    } finally {
      setBusy(null);
    }
  };

  const justifyExpense = async (expense) => {
    const justification = window.prompt(t('missionWorkflow.justificationPrompt'), expense.justification || '');
    if (!justification) return;
    setBusy(`justify-${expense.id}`);
    setErrors([]);
    try {
      await missionService.justifyExpense(mission.id, {
        expense_id: expense.id,
        justification,
      });
      await refresh();
    } catch (error) {
      handleError(error, 'missions.updateError');
    } finally {
      setBusy(null);
    }
  };

  const showExpenseTable = ['in_progress', 'report_submitted'].includes(status)
    || (expenses.length > 0 && ['approved', 'in_progress', 'report_submitted'].includes(status));
  const canEditExpenses = ['in_progress', 'report_submitted'].includes(status);

  return (
    <Box bg={cardBg} borderRadius="xl" shadow="sm" borderWidth="1px" borderColor={borderColor} p={6} mb={6}>
      <Heading size="md" mb={4}>{t('missionWorkflow.title')}</Heading>
      <WorkflowStepper status={status} />

      <RuleErrorList errors={errors} />

      {actionButtons.length > 0 ? (
        <HStack spacing={2} flexWrap="wrap" mb={5}>
          {actionButtons}
        </HStack>
      ) : (
        <Text fontSize="sm" color="gray.500" mb={5}>{t('missionWorkflow.noActions')}</Text>
      )}

      {allowedActions.resubmit && (
        <Box borderWidth="1px" borderColor={borderColor} borderRadius="lg" p={4} mb={5}>
          <Heading size="sm" mb={3}>{t('missionWorkflow.resubmitCosts')}</Heading>
          <SimpleGrid columns={{ base: 1, md: 4 }} spacing={3}>
            {COST_FIELDS.map(([field, labelKey]) => (
              <FormControl key={field}>
                <FormLabel>{t(labelKey)}</FormLabel>
                <NumberInput
                  min={0}
                  precision={2}
                  value={resubmitCosts[field] ?? 0}
                  onChange={(value) => setResubmitCosts({ ...resubmitCosts, [field]: value })}
                >
                  <NumberInputField />
                </NumberInput>
              </FormControl>
            ))}
          </SimpleGrid>
        </Box>
      )}

      <SimpleGrid columns={{ base: 1, md: 3 }} spacing={4} mb={5}>
        <Stat>
          <StatLabel>{t('missionWorkflow.estimatedCost')}</StatLabel>
          <StatNumber fontSize="lg">{formatMoney(mission.frais_de_mission)}</StatNumber>
        </Stat>
        <Stat>
          <StatLabel>{t('missionWorkflow.advance')}</StatLabel>
          <StatNumber fontSize="lg">{formatMoney(mission.advance?.amount)}</StatNumber>
          {mission.advance?.recorded_by_name && (
            <Text fontSize="xs" color="gray.500">
              {mission.advance.date} · {t(`missionWorkflow.methods.${mission.advance.method}`)} · {mission.advance.recorded_by_name}
            </Text>
          )}
        </Stat>
        <Stat>
          <StatLabel>{t('missionWorkflow.settlement')}</StatLabel>
          <StatNumber fontSize="lg">
            {settlement
              ? `${formatMoney(settlement.amount)} · ${t(`missionWorkflow.directions.${settlement.direction}`)}`
              : '—'}
          </StatNumber>
          {settlement?.snapshot?.total_approved_expenses && (
            <Text fontSize="xs" color="gray.500">
              {t('missionWorkflow.totalApproved')}: {formatMoney(settlement.snapshot.total_approved_expenses)}
            </Text>
          )}
        </Stat>
      </SimpleGrid>

      {allowedActions.record_advance && !mission.advance && (
        <Box borderWidth="1px" borderColor={borderColor} borderRadius="lg" p={4} mb={5}>
          <Heading size="sm" mb={3}>{t('missionWorkflow.recordAdvance')}</Heading>
          <SimpleGrid columns={{ base: 1, md: 3 }} spacing={3}>
            <FormControl>
              <FormLabel>{t('missionWorkflow.amount')}</FormLabel>
              <NumberInput min={0} precision={2} value={advanceForm.amount} onChange={(v) => setAdvanceForm({ ...advanceForm, amount: v })}>
                <NumberInputField />
              </NumberInput>
            </FormControl>
            <FormControl>
              <FormLabel>{t('missionWorkflow.date')}</FormLabel>
              <Input type="date" value={advanceForm.date} onChange={(e) => setAdvanceForm({ ...advanceForm, date: e.target.value })} />
            </FormControl>
            <FormControl>
              <FormLabel>{t('missionWorkflow.method')}</FormLabel>
              <Select value={advanceForm.method} onChange={(e) => setAdvanceForm({ ...advanceForm, method: e.target.value })}>
                <option value="bank_transfer">{t('missionWorkflow.methods.bank_transfer')}</option>
                <option value="cash">{t('missionWorkflow.methods.cash')}</option>
                <option value="mobile_money">{t('missionWorkflow.methods.mobile_money')}</option>
                <option value="other">{t('missionWorkflow.methods.other')}</option>
              </Select>
            </FormControl>
          </SimpleGrid>
          <Button mt={3} size="sm" colorScheme="blue" isLoading={busy === 'record_advance'} onClick={recordAdvance}>
            {t('missionWorkflow.actions.record_advance')}
          </Button>
        </Box>
      )}

      {showExpenseTable && (
        <Box borderWidth="1px" borderColor={borderColor} borderRadius="lg" p={4} mb={5}>
          <Flex justify="space-between" align="center" mb={3}>
            <Heading size="sm">{t('missionWorkflow.expenses')}</Heading>
            {canEditExpenses && (
              <IconButton
                size="sm"
                icon={<FiChevronDown />}
                aria-label={t('missionWorkflow.addExpense')}
                onClick={() => setShowExpenseForm(!showExpenseForm)}
              />
            )}
          </Flex>
          {canEditExpenses && (
            <Collapse in={showExpenseForm}>
              <SimpleGrid columns={{ base: 1, md: 4 }} spacing={3} mb={3}>
                <FormControl>
                  <FormLabel>{t('missionWorkflow.expenseType')}</FormLabel>
                  <Select value={expenseForm.type} onChange={(e) => setExpenseForm({ ...expenseForm, type: e.target.value })}>
                    <option value="per_diem">{t('missionWorkflow.expenseTypes.per_diem')}</option>
                    <option value="accommodation">{t('missionWorkflow.expenseTypes.accommodation')}</option>
                    <option value="transport">{t('missionWorkflow.expenseTypes.transport')}</option>
                    <option value="other">{t('missionWorkflow.expenseTypes.other')}</option>
                  </Select>
                </FormControl>
                <FormControl>
                  <FormLabel>{t('missionWorkflow.amount')}</FormLabel>
                  <NumberInput min={0} precision={2} value={expenseForm.amount} onChange={(v) => setExpenseForm({ ...expenseForm, amount: v })}>
                    <NumberInputField />
                  </NumberInput>
                </FormControl>
                <FormControl>
                  <FormLabel>{t('missionWorkflow.date')}</FormLabel>
                  <Input type="date" value={expenseForm.date} onChange={(e) => setExpenseForm({ ...expenseForm, date: e.target.value })} />
                </FormControl>
                <FormControl>
                  <FormLabel>{t('missionWorkflow.receipt')}</FormLabel>
                  <Input type="file" onChange={(e) => setReceiptFile(e.target.files?.[0] || null)} />
                </FormControl>
              </SimpleGrid>
              <Button size="sm" colorScheme="teal" leftIcon={<FiUpload />} isLoading={busy === 'createExpense'} onClick={addExpense}>
                {t('missionWorkflow.addExpense')}
              </Button>
            </Collapse>
          )}

          {expenses.length === 0 ? (
            <Text fontSize="sm" color="gray.500" mt={3}>{t('missionWorkflow.noExpenses')}</Text>
          ) : (
            <Box overflowX="auto" mt={3}>
              <Table size="sm">
                <Thead>
                  <Tr>
                    <Th>{t('missionWorkflow.expenseType')}</Th>
                    <Th>{t('missionWorkflow.amount')}</Th>
                    <Th>{t('missionWorkflow.date')}</Th>
                    <Th>{t('missionWorkflow.receipt')}</Th>
                    <Th>{t('missionWorkflow.justified')}</Th>
                    <Th />
                  </Tr>
                </Thead>
                <Tbody>
                  {expenses.map((expense) => (
                    <Tr key={expense.id}>
                      <Td>{t(`missionWorkflow.expenseTypes.${expense.type}`)}</Td>
                      <Td>{formatMoney(expense.amount, expense.currency)}</Td>
                      <Td>{expense.date}</Td>
                      <Td>{expense.receipt_name || (expense.receipt ? <FiCheck /> : '—')}</Td>
                      <Td>
                        {expense.justified
                          ? <Badge colorScheme="green">{t('common.yes')}</Badge>
                          : <Badge colorScheme="gray">{t('common.no')}</Badge>}
                      </Td>
                      <Td>
                        {allowedActions.justify_expense && !expense.justified && (
                          <Button size="xs" variant="ghost" isLoading={busy === `justify-${expense.id}`} onClick={() => justifyExpense(expense)}>
                            {t('missionWorkflow.justify')}
                          </Button>
                        )}
                      </Td>
                    </Tr>
                  ))}
                </Tbody>
              </Table>
            </Box>
          )}
        </Box>
      )}

      <Box borderWidth="1px" borderColor={borderColor} borderRadius="lg" p={4}>
        <Heading size="sm" mb={3}>{t('missionWorkflow.history')}</Heading>
        {history.length === 0 ? (
          <Text fontSize="sm" color="gray.500">{t('missionWorkflow.noHistory')}</Text>
        ) : (
          <VStack align="stretch" spacing={2}>
            {history.map((entry) => (
              <HStack key={entry.id} spacing={2} fontSize="sm">
                <FiClock color="gray.400" />
                <Text color="gray.500">{new Date(entry.created_at).toLocaleString(locale)}</Text>
                <Text fontWeight="medium">{t(`missionWorkflow.actions.${entry.action}`)}</Text>
                <Text color="gray.500">
                  {t(`missionWorkflow.states.${entry.from_state}`)} → {t(`missionWorkflow.states.${entry.to_state}`)}
                </Text>
                {entry.actor_name && <Text color="gray.400">· {entry.actor_name}</Text>}
                {entry.comment && <Text fontStyle="italic">“{entry.comment}”</Text>}
              </HStack>
            ))}
          </VStack>
        )}
      </Box>
    </Box>
  );
};

export default MissionWorkflow;
