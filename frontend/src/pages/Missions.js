import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link as RouterLink } from 'react-router-dom';
import {
  Box, Heading, Button, HStack, VStack, Text, Badge, Icon,
  SimpleGrid, IconButton, useToast, useColorModeValue, Spinner,
  Input, Select, InputGroup, InputLeftElement, Flex,
  Menu, MenuButton, MenuList, MenuItem,
  AlertDialog, AlertDialogOverlay, AlertDialogContent,
  AlertDialogHeader, AlertDialogBody, AlertDialogFooter,
  useDisclosure, Avatar, AvatarGroup, Tooltip,
} from '@chakra-ui/react';
import {
  FiPlus, FiSearch, FiCalendar, FiMapPin, FiUsers, FiDollarSign,
  FiEye, FiEdit2, FiTrash2, FiMoreVertical, FiClock, FiCheck,
  FiXCircle, FiPlay,
} from 'react-icons/fi';
import { useMissionService } from '../services/missionService';
import LoadingState from '../components/LoadingState';
import EmptyState from '../components/EmptyState';
import PageGuide from '../components/PageGuide';
import { FiFileText } from 'react-icons/fi';
import i18n from '../i18n';

const MISSIONS_STEPS = [
  { key: 'overview', icon: FiMapPin },
  { key: 'create', icon: FiPlus },
  { key: 'report', icon: FiFileText },
];

const Missions = () => {
  const { t } = useTranslation();
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [deleteId, setDeleteId] = useState(null);
  const { getMissions, deleteMission } = useMissionService();
  const [missions, setMissions] = useState([]);
  const [loading, setLoading] = useState(true);
  const toast = useToast();
  const bgColor = useColorModeValue('white', 'gray.800');
  const borderColor = useColorModeValue('gray.200', 'gray.600');
  const { isOpen, onOpen, onClose } = useDisclosure();
  const cancelRef = React.useRef();

  const statusConfig = {
    draft: { color: 'gray', label: t('missionWorkflow.states.draft'), icon: FiClock },
    submitted: { color: 'blue', label: t('missionWorkflow.states.submitted'), icon: FiClock },
    approved: { color: 'teal', label: t('missionWorkflow.states.approved'), icon: FiCheck },
    rejected: { color: 'red', label: t('missionWorkflow.states.rejected'), icon: FiXCircle },
    in_progress: { color: 'orange', label: t('missionWorkflow.states.in_progress'), icon: FiPlay },
    report_submitted: { color: 'purple', label: t('missionWorkflow.states.report_submitted'), icon: FiClock },
    settled: { color: 'green', label: t('missionWorkflow.states.settled'), icon: FiCheck },
    cancelled: { color: 'red', label: t('missionWorkflow.states.cancelled'), icon: FiXCircle },
    planned: { color: 'blue', label: t('missionWorkflow.states.draft'), icon: FiClock },
    completed: { color: 'green', label: t('missionWorkflow.states.settled'), icon: FiCheck },
  };

  const locale = i18n.language === 'fr' ? 'fr-FR' : 'en-US';

  React.useEffect(() => {
    loadMissions();
  }, []);

  const loadMissions = async () => {
    setLoading(true);
    try {
      const params = {};
      if (statusFilter) params.status = statusFilter;
      const data = await getMissions(params);
      setMissions(Array.isArray(data) ? data : data.results || []);
    } catch (error) {
      toast({ title: t('missions.loadError'), status: 'error', duration: 3000 });
    } finally {
      setLoading(false);
    }
  };

  const confirmDelete = (id) => {
    setDeleteId(id);
    onOpen();
  };

  const handleDelete = async () => {
    if (!deleteId) return;
    try {
      await deleteMission(deleteId);
      setMissions(missions.filter(m => m.id !== deleteId));
      toast({ title: t('missions.deletedSuccess'), status: 'success', duration: 2000 });
    } catch (error) {
      toast({ title: t('missions.deleteError'), status: 'error', duration: 3000 });
    } finally {
      onClose();
      setDeleteId(null);
    }
  };

  const filtered = missions.filter(m =>
    m.title.toLowerCase().includes(search.toLowerCase())
  );

  const formatDate = (dateStr) => {
    if (!dateStr) return null;
    return new Date(dateStr + 'T00:00:00').toLocaleDateString(locale, {
      day: 'numeric', month: 'short', year: 'numeric',
    });
  };

  const formatCost = (amount, currency) => {
    return new Intl.NumberFormat(locale, {
      style: 'currency', currency: (currency || 'XOF').toUpperCase(), minimumFractionDigits: 0,
    }).format(amount || 0);
  };

  if (loading) {
    return <LoadingState message={t('missions.loading')} />;
  }

  return (
    <Box>
      <Flex justify="space-between" align="center" mb={6} wrap="wrap" gap={3}>
        <Heading size="lg">{t('missions.title')}</Heading>
        <Button
          as={RouterLink}
          to="/missions/create"
          leftIcon={<FiPlus />}
          colorScheme="blue"
        >
          {t('missions.newMission')}
        </Button>
      </Flex>

      <HStack mb={6} spacing={4} flexWrap="wrap">
        <InputGroup maxW="300px">
          <InputLeftElement><Icon as={FiSearch} color="gray.400" /></InputLeftElement>
          <Input
            placeholder={t('missions.searchPlaceholder')}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            bg={bgColor}
          />
        </InputGroup>
        <Select
          maxW="200px"
          placeholder={t('missions.allStatuses')}
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            loadMissions();
          }}
          bg={bgColor}
        >
          {Object.entries(statusConfig).filter(([key]) => !['planned', 'completed'].includes(key)).map(([key, config]) => (
            <option key={key} value={key}>{config.label}</option>
          ))}
        </Select>
      </HStack>

      {filtered.length === 0 ? (
        <EmptyState
          icon={FiMapPin}
          iconBg="brand.50"
          iconColor="brand.300"
          message={t('missions.notFound')}
          description={t('missions.emptyDescription')}
          actionLabel={t('missions.createMission')}
          actionTo="/missions/create"
        />
      ) : (
        <SimpleGrid columns={{ base: 1, md: 2, lg: 3 }} spacing={4}>
          {filtered.map(mission => {
            const status = statusConfig[mission.status] || statusConfig.draft;
            return (
              <Box
                key={mission.id}
                bg={bgColor}
                borderRadius="xl"
                borderWidth="1px"
                borderColor={borderColor}
                overflow="hidden"
                transition="all 0.2s"
                _hover={{ shadow: 'md', borderColor: 'blue.300', transform: 'translateY(-2px)' }}
              >
                <Box h="4px" bg={`${status.color}.400`} />
                <Box p={5}>
                  <Flex justify="space-between" align="flex-start" mb={3}>
                    <VStack align="start" spacing={1} flex={1} mr={2}>
                      <Heading size="sm" noOfLines={1}>{mission.title}</Heading>
                      {mission.description && (
                        <Text fontSize="xs" color="gray.500" noOfLines={2}>
                          {mission.description}
                        </Text>
                      )}
                    </VStack>
                    <Menu>
                      <MenuButton
                        as={IconButton}
                        icon={<FiMoreVertical />}
                        variant="ghost"
                        size="sm"
                        aria-label={t('missions.table.actions')}
                      />
                      <MenuList>
                        <MenuItem as={RouterLink} to={`/missions/${mission.id}`} icon={<FiEye />}>
                          {t('missions.actions.viewDetails')}
                        </MenuItem>
                        <MenuItem as={RouterLink} to={`/missions/${mission.id}/edit`} icon={<FiEdit2 />}>
                          {t('missions.actions.edit')}
                        </MenuItem>
                        <MenuItem icon={<FiTrash2 />} color="red.500" onClick={() => confirmDelete(mission.id)}>
                          {t('missions.actions.delete')}
                        </MenuItem>
                      </MenuList>
                    </Menu>
                  </Flex>

                  <HStack spacing={2} mb={4} flexWrap="wrap">
                    <Badge colorScheme={status.color} display="flex" alignItems="center" gap={1}>
                      <Icon as={status.icon} boxSize={3} />
                      {status.label}
                    </Badge>
                    {mission.duration_days != null && (
                      <Badge variant="outline" display="flex" alignItems="center" gap={1}>
                        <Icon as={FiClock} boxSize={3} />
                        {mission.duration_days} {t('missions.days')}{mission.duration_days > 1 ? t('missions.daysPlural') : ''}
                      </Badge>
                    )}
                  </HStack>

                  <VStack spacing={2} align="stretch">
                    <HStack fontSize="sm" color="gray.500">
                      <Icon as={FiMapPin} boxSize={4} />
                      <Text noOfLines={1}>{mission.destination_name}</Text>
                    </HStack>
                    <HStack fontSize="sm" color="gray.500">
                      <Icon as={FiCalendar} boxSize={4} />
                      <Text>{formatDate(mission.start_date)}{mission.end_date ? ` — ${formatDate(mission.end_date)}` : ''}</Text>
                    </HStack>
                    <HStack fontSize="sm" color="gray.500">
                      <Icon as={FiDollarSign} boxSize={4} />
                      <Text fontWeight="600">{formatCost(mission.frais_de_mission || mission.total_cost, mission.currency)}</Text>
                    </HStack>
                    {mission.members && mission.members.length > 0 && (
                      <HStack fontSize="sm" color="gray.500">
                        <Icon as={FiUsers} boxSize={4} />
                        <Text>{mission.members.length} {t('missions.members')}{mission.members.length > 1 ? t('missions.membersPlural') : ''}</Text>
                        <AvatarGroup size="xs" max={4} ml={1}>
                          {mission.members.map(m => (
                            <Tooltip key={m.id} label={`${m.user_name}${m.is_leader ? ` (${t('missions.chief')})` : ''}`}>
                              <Avatar name={m.user_name} size="xs" />
                            </Tooltip>
                          ))}
                        </AvatarGroup>
                      </HStack>
                    )}
                  </VStack>

                  <Flex mt={4} pt={3} borderTopWidth="1px" borderColor={borderColor} justify="space-between" align="center">
                    <Button
                      as={RouterLink}
                      to={`/missions/${mission.id}`}
                      size="sm"
                      variant="ghost"
                      colorScheme="blue"
                    >
                      {t('missions.actions.viewDetails')}
                    </Button>
                    {mission.created_by_name && (
                      <Text fontSize="xs" color="gray.400">
                        {t('missions.by')} {mission.created_by_name}
                      </Text>
                    )}
                  </Flex>
                </Box>
              </Box>
            );
          })}
        </SimpleGrid>
      )}

      <AlertDialog isOpen={isOpen} leastDestructiveRef={cancelRef} onClose={onClose}>
        <AlertDialogOverlay>
          <AlertDialogContent>
            <AlertDialogHeader fontSize="lg" fontWeight="bold">
              {t('missions.confirmDelete')}
            </AlertDialogHeader>
            <AlertDialogBody>
              {t('missions.confirmDeleteDesc')}
            </AlertDialogBody>
            <AlertDialogFooter>
              <Button ref={cancelRef} onClick={onClose}>{t('common.cancel')}</Button>
              <Button colorScheme="red" onClick={handleDelete} ml={3}>{t('common.delete')}</Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialogOverlay>
      </AlertDialog>
      <PageGuide
        guideId="missions"
        i18nPrefix="pageGuides.missions"
        steps={MISSIONS_STEPS}
      />
    </Box>
  );
};

export default Missions;
