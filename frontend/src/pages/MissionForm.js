import React, { useState, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  Box, Heading, Button, VStack, HStack,
  FormControl, FormLabel, Input, Textarea, Select,
  useToast, useColorModeValue, Text,
  Skeleton, Tag, TagLabel, TagCloseButton, Wrap, WrapItem,
  Divider, Flex, Spinner, Avatar, Icon, IconButton, Badge,
  NumberInput, NumberInputField, NumberInputStepper, NumberIncrementStepper, NumberDecrementStepper,
  Alert, AlertIcon,
} from '@chakra-ui/react';
import {
  FiArrowLeft, FiSave, FiPlus, FiMapPin, FiDollarSign,
  FiUsers, FiTrash2, FiExternalLink, FiLink, FiCalendar,
} from 'react-icons/fi';
import { useMissionService } from '../services/missionService';
import { useCrudService } from '../utils/createCrudService';
import { useAuth } from '../context/AuthContext';
import LocationSearch from '../components/LocationSearch';
import SearchableSelect from '../components/SearchableSelect';
import { extractRuleErrors, ruleErrorText } from '../components/missions/RuleErrorList';

const TRANSPORT_MODES = [
  { value: 'avion', key: 'avion', public: true },
  { value: 'vehicule_personnel', key: 'vehiculePersonnel', public: false },
  { value: 'vehicule_parc', key: 'vehiculeParc', public: false },
  { value: 'taxi', key: 'taxi', public: false },
  { value: 'bus', key: 'bus', public: true },
  { value: 'train', key: 'train', public: true },
  { value: 'bateau', key: 'bateau', public: true },
  { value: 'autre', key: 'autre', public: true },
];

const modeLabel = (m, t) => t(`missions.transportModes.${m.key}`);

const roundDistance = (value) => {
  if (value === null || value === undefined || value === '') return null;
  const number = Number(value);
  if (!Number.isFinite(number)) return null;
  return Math.round((number + Number.EPSILON) * 100) / 100;
};

const emptyTransport = () => ({
  mode: 'avion',
  description: '',
  vehicule: '',
  cout: 0,
});


const MissionForm = () => {
  const { t } = useTranslation();
  const { id } = useParams();
  const isEditing = Boolean(id);
  const navigate = useNavigate();
  const { createMission, getMission, updateMission } = useMissionService();
  const { axiosInstance, user } = useAuth();
  const toast = useToast();
  const bgColor = useColorModeValue('white', 'gray.800');
  const borderColor = useColorModeValue('gray.200', 'gray.600');

  const [submitting, setSubmitting] = useState(false);
  const [loadingMission, setLoadingMission] = useState(isEditing);
  const [companyUsers, setCompanyUsers] = useState([]);
  const [loadingUsers, setLoadingUsers] = useState(false);
  const [currencies, setCurrencies] = useState([]);
  const [defaultCurrency, setDefaultCurrency] = useState('xof');
  const [loadingCurrencies, setLoadingCurrencies] = useState(true);

  const [projects, setProjects] = useState([]);
  const [loadingProjects, setLoadingProjects] = useState(false);
  const [projectTasks, setProjectTasks] = useState([]);
  const [projectMilestones, setProjectMilestones] = useState([]);
  const [loadingLinked, setLoadingLinked] = useState(false);

  const [parkVehicles, setParkVehicles] = useState([]);
  const [loadingVehicles, setLoadingVehicles] = useState(false);
  const [transports, setTransports] = useState([emptyTransport()]);

  const [formData, setFormData] = useState({
    title: '',
    description: '',
    status: 'draft',
    destination_name: '',
    destination_lat: null,
    destination_lng: null,
    distance_km: null,
    start_date: '',
    end_date: '',
    cost_per_diem: 0,
    cost_accommodation: 0,
    cost_transport: 0,
    cost_other: 0,
    currency: 'xof',
    mission_report: '',
    project: '',
  });

  const [selectedMemberIds, setSelectedMemberIds] = useState([]);
  const [selectedLeaderId, setSelectedLeaderId] = useState('');
  const [selectedMemberId, setSelectedMemberId] = useState('');
  const [destinationDistance, setDestinationDistance] = useState(null);
  const [selectedTaskIds, setSelectedTaskIds] = useState([]);
  const [selectedMilestoneIds, setSelectedMilestoneIds] = useState([]);

  useEffect(() => {
    loadCompanyUsers();
    loadCurrencies();
    loadProjects();
    loadParkVehicles();
    if (isEditing) loadMissionData();
  }, [id]);

  useEffect(() => {
    if (formData.project) {
      loadProjectLinked(formData.project);
    } else {
      setProjectTasks([]);
      setProjectMilestones([]);
      setSelectedTaskIds([]);
      setSelectedMilestoneIds([]);
    }
  }, [formData.project]);

  const loadCurrencies = async () => {
    setLoadingCurrencies(true);
    try {
      const response = await axiosInstance.get('/mission-settings/currency-choices/');
      const data = response.data || {};
      const options = Array.isArray(data.currencies) && data.currencies.length
        ? data.currencies
        : (data.supported_currencies || []).map((code) => ({
            value: code,
            label: `${String(code).toUpperCase()} — ${String(code).toUpperCase()}`,
          }));
      setCurrencies(options);
      const defaultCode = data.default_currency || 'xof';
      setDefaultCurrency(defaultCode);
      if (!isEditing) {
        setFormData(prev => ({ ...prev, currency: defaultCode }));
      }
    } catch (error) {
      console.error('Error loading currencies:', error);
      try {
        const fallback = await axiosInstance.get('/currencies/');
        setCurrencies(Object.entries(fallback.data || {}).map(([code, name]) => ({
          value: code,
          label: `${code.toUpperCase()} — ${Array.isArray(name) ? name[0] : name}`,
        })));
      } catch (_) {
        // Keep the selector empty rather than blocking the whole form.
      }
    } finally {
      setLoadingCurrencies(false);
    }
  };

  const loadParkVehicles = async () => {
    setLoadingVehicles(true);
    try {
      const response = await axiosInstance.get('/vehicles/', { params: { page_size: 200 } });
      const data = response.data;
      setParkVehicles(Array.isArray(data) ? data : data.results || []);
    } catch (error) {
      // non-critical
    } finally {
      setLoadingVehicles(false);
    }
  };

  const loadCompanyUsers = async () => {
    setLoadingUsers(true);
    try {
      const response = await axiosInstance.get('/users/');
      const data = response.data;
      setCompanyUsers(Array.isArray(data) ? data : data.results || []);
    } catch (error) {
      // non-critical
    } finally {
      setLoadingUsers(false);
    }
  };

  const loadProjects = async () => {
    setLoadingProjects(true);
    try {
      const response = await axiosInstance.get('/projects/');
      const data = response.data;
      setProjects(Array.isArray(data) ? data : data.results || []);
    } catch (error) {
      // non-critical
    } finally {
      setLoadingProjects(false);
    }
  };

  const loadProjectLinked = async (projectId) => {
    setLoadingLinked(true);
    try {
      const [tasksRes, milestonesRes] = await Promise.all([
        axiosInstance.get('/tasks/', { params: { project: projectId } }),
        axiosInstance.get('/milestones/', { params: { project: projectId } }),
      ]);
      setProjectTasks(Array.isArray(tasksRes.data) ? tasksRes.data : tasksRes.data.results || []);
      setProjectMilestones(Array.isArray(milestonesRes.data) ? milestonesRes.data : milestonesRes.data.results || []);
    } catch (error) {
      // non-critical
    } finally {
      setLoadingLinked(false);
    }
  };

  const loadMissionData = async () => {
    setLoadingMission(true);
    try {
      const data = await getMission(id);
      setFormData({
        title: data.title || '',
        description: data.description || '',
        status: data.status || 'draft',
        destination_name: data.destination_name || '',
        destination_lat: data.destination_lat ? parseFloat(data.destination_lat) : null,
        destination_lng: data.destination_lng ? parseFloat(data.destination_lng) : null,
        distance_km: data.distance_km ? parseFloat(data.distance_km) : null,
        start_date: data.start_date || '',
        end_date: data.end_date || '',
        cost_per_diem: data.cost_per_diem || 0,
        cost_accommodation: data.cost_accommodation || 0,
        cost_transport: data.cost_transport || 0,
        cost_other: data.cost_other || 0,
        currency: data.currency || 'xof',
        mission_report: data.mission_report || '',
        project: data.project || '',
      });
      if (data.members && data.members.length > 0) {
        const memberIds = data.members.map(m => m.user);
        setSelectedMemberIds(memberIds);
        const leader = data.members.find(m => m.is_leader);
        if (leader) setSelectedLeaderId(String(leader.user));
      }
      if (data.tasks && data.tasks.length > 0) {
        setSelectedTaskIds(data.tasks);
      }
      if (data.milestones && data.milestones.length > 0) {
        setSelectedMilestoneIds(data.milestones);
      }
      if (data.transports && data.transports.length > 0) {
        setTransports(data.transports.map(t => ({
          id: t.id,
          mode: t.mode,
          description: t.description || '',
          vehicule: t.vehicule || '',
          cout: parseFloat(t.cout) || 0,
        })));
      } else {
        setTransports([emptyTransport()]);
      }
    } catch (error) {
      toast({ title: t('missions.loadErrorTitle'), status: 'error', duration: 3000 });
      navigate('/missions');
    } finally {
      setLoadingMission(false);
    }
  };

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({ ...prev, [name]: value }));
  };

  const addMember = () => {
    if (!selectedMemberId) return;
    const uid = parseInt(selectedMemberId);
    if (!selectedMemberIds.includes(uid)) {
      setSelectedMemberIds(prev => [...prev, uid]);
    }
    setSelectedMemberId('');
  };

  const removeMember = (uid) => {
    setSelectedMemberIds(prev => prev.filter(id => id !== uid));
    if (selectedLeaderId === String(uid)) {
      setSelectedLeaderId('');
    }
  };

  const toggleTask = (taskId) => {
    setSelectedTaskIds(prev =>
      prev.includes(taskId) ? prev.filter(id => id !== taskId) : [...prev, taskId]
    );
  };

  const toggleMilestone = (milestoneId) => {
    setSelectedMilestoneIds(prev =>
      prev.includes(milestoneId) ? prev.filter(id => id !== milestoneId) : [...prev, milestoneId]
    );
  };

  const updateTransport = (index, field, value) => {
    setTransports(prev => prev.map((t, i) => (i === index ? { ...t, [field]: value } : t)));
  };

  const addTransport = () => {
    setTransports(prev => [...prev, emptyTransport()]);
  };

  const removeTransport = (index) => {
    setTransports(prev => prev.length > 1
      ? prev.filter((_, i) => i !== index)
      : prev
    );
  };

  const transportTotal = transports.reduce((sum, t) => sum + (parseFloat(t.cout) || 0), 0);

  const missionDays = (() => {
    if (formData.start_date && formData.end_date) {
      const start = new Date(formData.start_date);
      const end = new Date(formData.end_date);
      if (!isNaN(start) && !isNaN(end) && end >= start) {
        return Math.round((end - start) / 86400000) + 1;
      }
    }
    return 1;
  })();
  const accomDays = Math.max(missionDays - 1, 0);
  const perDiemTotal = (parseFloat(formData.cost_per_diem) || 0) * missionDays;
  const accomTotal = (parseFloat(formData.cost_accommodation) || 0) * accomDays;
  const otherTotal = parseFloat(formData.cost_other) || 0;
  const estimatedTotal = perDiemTotal + accomTotal + transportTotal + otherTotal;
  const currencyCode = formData.currency.toUpperCase();
  const orderedCurrencies = [...currencies].sort((a, b) => {
    if (a.value === defaultCurrency) return -1;
    if (b.value === defaultCurrency) return 1;
    return 0;
  });

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.title.trim()) {
      toast({ title: t('missions.form.titleRequired'), status: 'warning', duration: 2000 });
      return;
    }
    if (!formData.destination_name.trim()) {
      toast({ title: t('missions.form.destinationRequired'), status: 'warning', duration: 2000 });
      return;
    }
    if (!formData.start_date) {
      toast({ title: t('missions.form.startDateRequired'), status: 'warning', duration: 2000 });
      return;
    }
    if (formData.end_date && new Date(formData.end_date) < new Date(formData.start_date)) {
      toast({ title: t('missions.form.dateRangeInvalid'), status: 'warning', duration: 3000 });
      return;
    }
    if (selectedMemberIds.length === 0) {
      toast({ title: t('missions.form.atLeastOneMember'), status: 'warning', duration: 2000 });
      return;
    }
    if (!selectedLeaderId) {
      toast({ title: t('missions.form.chiefRequired'), status: 'warning', duration: 2000 });
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        ...formData,
        destination_lat: formData.destination_lat != null ? parseFloat(formData.destination_lat) : null,
        destination_lng: formData.destination_lng != null ? parseFloat(formData.destination_lng) : null,
        distance_km: roundDistance(destinationDistance ?? formData.distance_km),
        member_ids: selectedMemberIds,
        leader_id: parseInt(selectedLeaderId),
        tasks: selectedTaskIds,
        milestones: selectedMilestoneIds,
        project: formData.project || null,
        cost_transport: transportTotal,
        transports_data: transports
          .filter(t => t.mode)
          .map(t => ({
            mode: t.mode,
            description: t.description || '',
            vehicule: t.mode === 'vehicule_parc' && t.vehicule ? parseInt(t.vehicule) : null,
            cout: parseFloat(t.cout) || 0,
          })),
      };

      if (isEditing) {
        await updateMission(id, payload);
        toast({ title: t('missions.updatedSuccess'), status: 'success', duration: 2000 });
        navigate(`/missions/${id}`);
      } else {
        const result = await createMission(payload);
        toast({ title: t('missions.createdSuccess'), status: 'success', duration: 2000 });
        navigate(`/missions/${result.id}`);
      }
    } catch (error) {
      const data = error.response?.data;
      const ruleErrors = extractRuleErrors(data);
      const description = ruleErrorText(t, ruleErrors[0])
        || (typeof data?.detail === 'string' ? data.detail : '')
        || t('common.unknownError');
      toast({
        title: isEditing ? t('missions.updateError') : t('missions.createError'),
        description,
        status: 'error',
        duration: 5000,
      });
    } finally {
      setSubmitting(false);
    }
  };

  if (loadingMission) {
    return (
      <Box>
        <Skeleton height="40px" mb={4} />
        <Skeleton height="30px" mb={6} />
        <Box bg={bgColor} borderRadius="lg" shadow="sm" p={6} maxW="800px">
          <VStack spacing={5}>
            {[1, 2, 3, 4, 5].map(i => (
              <Skeleton key={i} height="60px" w="full" />
            ))}
          </VStack>
        </Box>
      </Box>
    );
  }

  return (
    <Box>
      <Button
        leftIcon={<FiArrowLeft />}
        variant="ghost"
        mb={4}
        onClick={() => navigate(isEditing ? `/missions/${id}` : '/missions')}
      >
        {isEditing ? t('missions.form.backToMission') : t('missions.form.backToMissions')}
      </Button>

      <Heading size="lg" mb={6}>
        {isEditing ? t('missions.editMission') : t('missions.newMission')}
      </Heading>

      <Flex gap={6} align="start" direction={{ base: 'column', lg: 'row' }}>
        {/* Left: Form */}
        <Box flex={1} bg={bgColor} borderRadius="lg" shadow="sm" p={6} borderWidth="1px" borderColor={borderColor} minW={0}>
          <form onSubmit={handleSubmit}>
            <VStack spacing={5} align="stretch">
              {/* Informations générales */}
              <Heading size="sm" color="gray.600" textTransform="uppercase" letterSpacing="wider">
                {t('missions.form.generalInfo')}
              </Heading>

              <FormControl isRequired>
                <FormLabel>{t('missions.form.title')}</FormLabel>
                <Input
                  name="title"
                  value={formData.title}
                  onChange={handleChange}
                  placeholder={t('missions.form.titlePlaceholder')}
                />
              </FormControl>

              <FormControl>
                <FormLabel>{t('missions.form.description')}</FormLabel>
                <Textarea
                  name="description"
                  value={formData.description}
                  onChange={handleChange}
                  placeholder={t('missions.form.descriptionPlaceholder')}
                  rows={3}
                />
              </FormControl>

              {isEditing && (
                <FormControl>
                  <FormLabel>{t('missions.form.status')}</FormLabel>
                  <Input value={t(`missionWorkflow.states.${formData.status}`)} isReadOnly />
                </FormControl>
              )}

              {/* Projet & Liens */}
              <Divider />
              <Heading size="sm" color="gray.600" textTransform="uppercase" letterSpacing="wider">
                <HStack><Icon as={FiLink} /> {t('missions.form.projectAndLinks')}</HStack>
              </Heading>

              <FormControl>
                <FormLabel>{t('missions.form.associatedProject')}</FormLabel>
                {loadingProjects ? (
                  <HStack><Spinner size="sm" /><Text fontSize="sm" color="gray.500">{t('common.loading')}</Text></HStack>
                ) : (
                  <Select
                    name="project"
                    value={formData.project}
                    onChange={handleChange}
                    placeholder={t('missions.form.noProject')}
                  >
                    {projects.map(p => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </Select>
                )}
              </FormControl>

              {formData.project && (
                <>
                  <FormControl>
                    <FormLabel>
                      {t('missions.form.associatedTasks')}
                      {selectedTaskIds.length > 0 && <Badge ml={2} colorScheme="blue">{selectedTaskIds.length}</Badge>}
                    </FormLabel>
                    {loadingLinked ? (
                      <HStack><Spinner size="sm" /><Text fontSize="sm" color="gray.500">{t('common.loading')}</Text></HStack>
                    ) : projectTasks.length > 0 ? (
                      <Wrap spacing={2}>
                        {projectTasks.map(task => {
                          const isSelected = selectedTaskIds.includes(task.id);
                          return (
                            <WrapItem key={task.id}>
                              <Tag
                                size="md"
                                colorScheme={isSelected ? 'blue' : 'gray'}
                                cursor="pointer"
                                onClick={() => toggleTask(task.id)}
                                variant={isSelected ? 'solid' : 'outline'}
                              >
                                <TagLabel>{task.title}</TagLabel>
                              </Tag>
                            </WrapItem>
                          );
                        })}
                      </Wrap>
                    ) : (
                      <Text fontSize="sm" color="gray.400">{t('missions.form.noTasksInProject')}</Text>
                    )}
                  </FormControl>

                  <FormControl>
                    <FormLabel>
                      {t('missions.form.associatedMilestones')}
                      {selectedMilestoneIds.length > 0 && <Badge ml={2} colorScheme="purple">{selectedMilestoneIds.length}</Badge>}
                    </FormLabel>
                    {loadingLinked ? (
                      <HStack><Spinner size="sm" /><Text fontSize="sm" color="gray.500">{t('common.loading')}</Text></HStack>
                    ) : projectMilestones.length > 0 ? (
                      <Wrap spacing={2}>
                        {projectMilestones.map(ms => {
                          const isSelected = selectedMilestoneIds.includes(ms.id);
                          return (
                            <WrapItem key={ms.id}>
                              <Tag
                                size="md"
                                colorScheme={isSelected ? 'purple' : 'gray'}
                                cursor="pointer"
                                onClick={() => toggleMilestone(ms.id)}
                                variant={isSelected ? 'solid' : 'outline'}
                              >
                                <TagLabel>{ms.name}</TagLabel>
                              </Tag>
                            </WrapItem>
                          );
                        })}
                      </Wrap>
                    ) : (
                      <Text fontSize="sm" color="gray.400">{t('missions.form.noMilestonesInProject')}</Text>
                    )}
                  </FormControl>
                </>
              )}

              {/* Destination */}
              <Divider />
              <Heading size="sm" color="gray.600" textTransform="uppercase" letterSpacing="wider">
                <HStack><Icon as={FiMapPin} /> {t('missions.form.destination')}</HStack>
              </Heading>

              <FormControl isRequired>
                <FormLabel>{t('missions.form.destinationName')}</FormLabel>
                <LocationSearch
                  value={formData.destination_name}
                  placeholder={t('missions.form.destinationPlaceholder')}
                  onSelect={(loc) => {
                    setFormData(prev => ({
                      ...prev,
                      destination_name: loc.name,
                      destination_lat: loc.lat,
                      destination_lng: loc.lng,
                    }));
                    setDestinationDistance(loc.distance);
                  }}
                  onChange={(val) => {
                    setFormData(prev => ({ ...prev, destination_name: val }));
                  }}
                  onDistanceChange={(dist) => setDestinationDistance(dist)}
                />
              </FormControl>

              <HStack spacing={4}>
                <FormControl>
                  <FormLabel>{t('missions.form.latitude')}</FormLabel>
                  <Input
                    name="destination_lat"
                    type="number"
                    step="any"
                    value={formData.destination_lat ?? ''}
                    onChange={(e) => {
                      const val = e.target.value;
                      setFormData(prev => ({ ...prev, destination_lat: val === '' ? null : parseFloat(val) }));
                    }}
                    placeholder="5.3600"
                  />
                </FormControl>
                <FormControl>
                  <FormLabel>{t('missions.form.longitude')}</FormLabel>
                  <Input
                    name="destination_lng"
                    type="number"
                    step="any"
                    value={formData.destination_lng ?? ''}
                    onChange={(e) => {
                      const val = e.target.value;
                      setFormData(prev => ({ ...prev, destination_lng: val === '' ? null : parseFloat(val) }));
                    }}
                    placeholder="-4.0083"
                  />
                </FormControl>
              </HStack>

              {/* Dates */}
              <Divider />
              <Heading size="sm" color="gray.600" textTransform="uppercase" letterSpacing="wider">
                <HStack>
                  <Icon as={FiCalendar} /> {t('missions.form.dates')}
                  {formData.start_date && (
                    <Badge colorScheme="teal" borderRadius="full">
                      {missionDays} {t('missions.days')}{missionDays > 1 ? t('missions.daysPlural') : ''}
                    </Badge>
                  )}
                </HStack>
              </Heading>

              <HStack spacing={4}>
                <FormControl isRequired>
                  <FormLabel>{t('missions.form.startDate')}</FormLabel>
                  <Input
                    name="start_date"
                    type="date"
                    value={formData.start_date}
                    onChange={handleChange}
                  />
                </FormControl>
                <FormControl>
                  <FormLabel>{t('missions.form.endDate')}</FormLabel>
                  <Input
                    name="end_date"
                    type="date"
                    value={formData.end_date}
                    onChange={handleChange}
                  />
                </FormControl>
              </HStack>

              {/* Membres */}
              <Divider />
              <Heading size="sm" color="gray.600" textTransform="uppercase" letterSpacing="wider">
                <HStack>
                  <Icon as={FiUsers} /> {t('missions.form.team')}
                  {selectedMemberIds.length > 0 && <Badge colorScheme="blue" borderRadius="full">{selectedMemberIds.length}</Badge>}
                </HStack>
              </Heading>

              <FormControl>
                <FormLabel>{t('missions.form.chiefLabel')}</FormLabel>
                <Select
                  value={selectedLeaderId}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSelectedLeaderId(val);
                    if (val && !selectedMemberIds.includes(parseInt(val))) {
                      setSelectedMemberIds(prev => [...prev, parseInt(val)]);
                    }
                  }}
                  placeholder={t('missions.form.selectChief')}
                >
                  {companyUsers.map(u => (
                    <option key={u.id} value={u.id}>{u.username} ({u.email})</option>
                  ))}
                </Select>
              </FormControl>

              <FormControl>
                <FormLabel>{t('missions.form.addMembers')}</FormLabel>
                <HStack mb={2}>
                  <Select
                    value={selectedMemberId}
                    onChange={(e) => setSelectedMemberId(e.target.value)}
                    placeholder={t('missions.form.selectMember')}
                    flex={1}
                  >
                    {companyUsers
                      .filter(u => !selectedMemberIds.includes(u.id))
                      .map(u => (
                        <option key={u.id} value={u.id}>{u.username} ({u.email})</option>
                      ))}
                  </Select>
                  <Button size="sm" colorScheme="blue" leftIcon={<FiPlus />} onClick={addMember}>
                    {t('missions.form.addButton')}
                  </Button>
                </HStack>
                {selectedMemberIds.length > 0 && (
                  <Wrap spacing={2}>
                    {selectedMemberIds.map(uid => {
                      const u = companyUsers.find(usr => usr.id === uid);
                      const isLeader = String(uid) === selectedLeaderId;
                      return (
                        <WrapItem key={uid}>
                          <Tag
                            size="md"
                            colorScheme={isLeader ? 'orange' : 'blue'}
                            borderRadius="full"
                          >
                            <Avatar size="xs" name={u?.username} ml={-1} mr={1} />
                            <TagLabel>{u?.username || `#${uid}`}</TagLabel>
                            {isLeader && (
                              <Badge ml={1} fontSize="2xs" variant="outline" colorScheme="orange">
                                {t('missions.chief')}
                              </Badge>
                            )}
                            <TagCloseButton onClick={() => removeMember(uid)} />
                          </Tag>
                        </WrapItem>
                      );
                    })}
                  </Wrap>
                )}
              </FormControl>

              {/* Coûts */}
              <Divider />
              <Heading size="sm" color="gray.600" textTransform="uppercase" letterSpacing="wider">
                <HStack><Icon as={FiDollarSign} /> {t('missions.form.detailedCosts')}</HStack>
              </Heading>

              <FormControl>
                <FormLabel>{t('missions.form.currency')}</FormLabel>
                {loadingCurrencies ? (
                  <HStack><Spinner size="sm" /><Text fontSize="sm" color="gray.500">{t('missions.form.loadingCurrencies')}</Text></HStack>
                ) : (
                  <SearchableSelect
                    value={formData.currency}
                    onChange={(val) => setFormData(prev => ({ ...prev, currency: val }))}
                    options={orderedCurrencies}
                    placeholder={t('missions.form.currency')}
                    searchPlaceholder={t('missions.form.selectCurrency')}
                    emptyMessage={t('missions.form.noResults')}
                  />
                )}
                {orderedCurrencies.length > 0 && (
                  <Text fontSize="xs" color="gray.500" mt={1}>
                    {t('missions.form.defaultCurrencyHint', { code: defaultCurrency.toUpperCase() })}
                  </Text>
                )}
              </FormControl>

              <HStack spacing={4} flexWrap="wrap">
                <FormControl>
                  <FormLabel>{t('missions.form.allowance')} ({formData.currency.toUpperCase()} / {t('missions.form.perDay')})</FormLabel>
                  <NumberInput
                    value={formData.cost_per_diem}
                    onChange={(val) => setFormData(prev => ({ ...prev, cost_per_diem: parseFloat(val) || 0 }))}
                    min={0}
                  >
                    <NumberInputField />
                    <NumberInputStepper>
                      <NumberIncrementStepper />
                      <NumberDecrementStepper />
                    </NumberInputStepper>
                  </NumberInput>
                </FormControl>
                <FormControl>
                  <FormLabel>{t('missions.form.housing')} ({formData.currency.toUpperCase()})</FormLabel>
                  <NumberInput
                    value={formData.cost_accommodation}
                    onChange={(val) => setFormData(prev => ({ ...prev, cost_accommodation: parseFloat(val) || 0 }))}
                    min={0}
                  >
                    <NumberInputField />
                    <NumberInputStepper>
                      <NumberIncrementStepper />
                      <NumberDecrementStepper />
                    </NumberInputStepper>
                  </NumberInput>
                </FormControl>
              </HStack>
              {/* Moyens de transport */}
              <Box p={3} borderWidth="1px" borderRadius="md" borderColor={borderColor}>
                <HStack justify="space-between" mb={3}>
                  <HStack>
                    <Icon as={FiDollarSign} />
                    <Text fontWeight="600">{t('missions.form.transportModes')}</Text>
                  </HStack>
                  <Button size="sm" leftIcon={<FiPlus />} colorScheme="blue" variant="outline" onClick={addTransport}>
                    {t('missions.form.addTransport')}
                  </Button>
                </HStack>

                {transports.map((tr, idx) => {
                  const modeInfo = TRANSPORT_MODES.find(m => m.value === tr.mode) || TRANSPORT_MODES[0];
                  const costLabel = modeInfo.public
                    ? t('missions.form.ticketPrice')
                    : t('missions.form.fuelAmount');
                  return (
                    <VStack key={idx} align="stretch" spacing={3} mb={4} p={3} borderWidth="1px" borderRadius="md">
                      <HStack justify="space-between">
                        <Text fontSize="xs" fontWeight="600" color="gray.500">
                          {t('missions.form.transportN', { n: idx + 1 })}
                        </Text>
                        <IconButton
                          aria-label={t('common.remove')}
                          icon={<FiTrash2 />}
                          size="xs"
                          variant="ghost"
                          onClick={() => removeTransport(idx)}
                        />
                      </HStack>
                      <HStack spacing={3} align="flex-end" flexWrap="wrap">
                        <FormControl w={{ base: '100%', sm: '240px' }}>
                          <FormLabel>{t('missions.form.transportMode')}</FormLabel>
                          <Select
                            value={tr.mode}
                            onChange={(e) => {
                              const next = { ...tr, mode: e.target.value };
                              if (e.target.value !== 'vehicule_parc') next.vehicule = '';
                              updateTransport(idx, 'mode', e.target.value);
                              if (e.target.value !== 'vehicule_parc') updateTransport(idx, 'vehicule', '');
                            }}
                          >
                            {TRANSPORT_MODES.map(m => (
                              <option key={m.value} value={m.value}>{modeLabel(m, t)}</option>
                            ))}
                          </Select>
                        </FormControl>
                        <FormControl w={{ base: '100%', sm: '220px' }}>
                          <FormLabel>{t('missions.form.transportDescription')}</FormLabel>
                          <Input
                            value={tr.description}
                            onChange={(e) => updateTransport(idx, 'description', e.target.value)}
                            placeholder={t('missions.form.transportDescriptionPh')}
                          />
                        </FormControl>
                        <FormControl w={{ base: '100%', sm: '180px' }}>
                          <FormLabel>{costLabel} ({currencyCode})</FormLabel>
                          <NumberInput
                            value={tr.cout}
                            onChange={(val) => updateTransport(idx, 'cout', parseFloat(val) || 0)}
                            min={0}
                          >
                            <NumberInputField />
                            <NumberInputStepper>
                              <NumberIncrementStepper />
                              <NumberDecrementStepper />
                            </NumberInputStepper>
                          </NumberInput>
                        </FormControl>
                      </HStack>
                      {tr.mode === 'vehicule_parc' && (
                        <FormControl>
                          <FormLabel>{t('missions.form.parcVehicle')}</FormLabel>
                          <Select
                            value={tr.vehicule || ''}
                            onChange={(e) => updateTransport(idx, 'vehicule', e.target.value)}
                            placeholder={loadingVehicles ? t('missions.form.loadingVehicles') : t('missions.form.selectParcVehicle')}
                          >
                            {parkVehicles.map(v => (
                              <option key={v.id} value={v.id}>
                                {v.immatriculation} — {v.marque} {v.modele}
                              </option>
                            ))}
                          </Select>
                        </FormControl>
                      )}
                    </VStack>
                  );
                })}
              </Box>

              <FormControl>
                <FormLabel>{t('missions.form.otherExpenses')} ({formData.currency.toUpperCase()})</FormLabel>
                <NumberInput
                  value={formData.cost_other}
                  onChange={(val) => setFormData(prev => ({ ...prev, cost_other: parseFloat(val) || 0 }))}
                  min={0}
                >
                  <NumberInputField />
                  <NumberInputStepper>
                    <NumberIncrementStepper />
                    <NumberDecrementStepper />
                  </NumberInputStepper>
                </NumberInput>
              </FormControl>

              <Alert status="info" borderRadius="md" fontSize="sm" flexDirection="column" alignItems="stretch" py={3}>
                <AlertIcon alignSelf="flex-start" />
                <VStack spacing={1.5} align="stretch" w="full" mt={1}>
                  <Flex justify="space-between">
                    <Text>{t('missions.form.allowance')} × {missionDays} {t('missions.days')}{missionDays > 1 ? t('missions.daysPlural') : ''}</Text>
                    <Text fontWeight="600">{perDiemTotal.toLocaleString()} {currencyCode}</Text>
                  </Flex>
                  <Flex justify="space-between">
                    <Text>{t('missions.form.housing')} × {accomDays} {t('missions.days')}{accomDays > 1 ? t('missions.daysPlural') : ''}</Text>
                    <Text fontWeight="600">{accomTotal.toLocaleString()} {currencyCode}</Text>
                  </Flex>
                  <Flex justify="space-between">
                    <Text>{t('missions.form.transport')}</Text>
                    <Text fontWeight="600">{transportTotal.toLocaleString()} {currencyCode}</Text>
                  </Flex>
                  <Flex justify="space-between">
                    <Text>{t('missions.form.otherExpenses')}</Text>
                    <Text fontWeight="600">{otherTotal.toLocaleString()} {currencyCode}</Text>
                  </Flex>
                  <Divider />
                  <Flex justify="space-between">
                    <Text fontWeight="700">{t('missions.form.total')}</Text>
                    <Text fontWeight="700" color="blue.600">
                      {estimatedTotal.toLocaleString()} {currencyCode}
                    </Text>
                  </Flex>
                </VStack>
              </Alert>

              {/* Rapports */}
              <Divider />
              <Heading size="sm" color="gray.600" textTransform="uppercase" letterSpacing="wider">
                {t('missions.form.reports')}
              </Heading>

              <FormControl>
                <FormLabel>{t('missions.form.missionReport')}</FormLabel>
                <Textarea
                  name="mission_report"
                  value={formData.mission_report}
                  onChange={handleChange}
                  placeholder={t('missions.form.reportPlaceholder')}
                  rows={4}
                />
              </FormControl>
            </VStack>

            <HStack w="full" justify="flex-end" pt={6}>
              <Button
                variant="ghost"
                onClick={() => navigate(isEditing ? `/missions/${id}` : '/missions')}
              >
                {t('common.cancel')}
              </Button>
              <Button
                type="submit"
                colorScheme="blue"
                leftIcon={<FiSave />}
                isLoading={submitting}
                loadingText={isEditing ? t('missions.form.saving') : t('missions.form.creating')}
              >
                {isEditing ? t('missions.form.save') : t('missions.form.createMission')}
              </Button>
            </HStack>
          </form>
        </Box>

        {/* Right: Map */}
        <Box
          w={{ base: '100%', lg: '480px' }}
          flexShrink={0}
          position={{ lg: 'sticky' }}
          top={{ lg: '24px' }}
          bg={bgColor}
          borderRadius="lg"
          shadow="sm"
          borderWidth="1px"
          borderColor={borderColor}
          overflow="hidden"
        >
          {formData.destination_lat && formData.destination_lng ? (
            <Box>
              <iframe
                title="Destination Preview"
                width="100%"
                height="520"
                frameBorder="0"
                style={{ border: 0, display: 'block' }}
                src={`https://www.openstreetmap.org/export/embed.html?bbox=${formData.destination_lng - 0.08},${formData.destination_lat - 0.05},${formData.destination_lng + 0.08},${formData.destination_lat + 0.05}&layer=mapnik&marker=${formData.destination_lat},${formData.destination_lng}`}
                allowFullScreen
              />
              <VStack align="stretch" p={4} spacing={1}>
                <HStack justify="space-between">
                  <HStack spacing={1}>
                    <Icon as={FiMapPin} color="blue.500" boxSize={4} />
                    <Text fontWeight="600" fontSize="sm">{formData.destination_name}</Text>
                  </HStack>
                  <Text fontSize="xs" color="gray.500">
                    {Number(formData.destination_lat).toFixed(4)}, {Number(formData.destination_lng).toFixed(4)}
                  </Text>
                </HStack>
                {destinationDistance != null && (
                  <Badge colorScheme="purple" fontSize="xs" alignSelf="start">
                    {t('missions.form.distanceLabel')} {destinationDistance < 1
                      ? `${Math.round(destinationDistance * 1000)} m`
                      : destinationDistance < 100
                        ? `${destinationDistance.toFixed(1)} km`
                        : `${Math.round(destinationDistance).toLocaleString()} km`
                    } {t('missions.form.distanceFromPosition')}
                  </Badge>
                )}
              </VStack>
            </Box>
          ) : (
            <Box h="580px" display="flex" alignItems="center" justifyContent="center" bg="gray.50">
              <VStack spacing={3}>
                <Icon as={FiMapPin} boxSize={12} color="gray.300" />
                <Text color="gray.400" fontSize="sm" textAlign="center">
                  {t('missions.form.searchForMap')}
                </Text>
              </VStack>
            </Box>
          )}
        </Box>
      </Flex>
    </Box>
  );
};

export default MissionForm;
