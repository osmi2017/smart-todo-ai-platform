import React, { useState } from 'react';
import {
  Box, Heading, Button, Table, Thead, Tbody, Tr, Th, Td, Badge,
  useDisclosure, Modal, ModalOverlay, ModalContent, ModalHeader,
  ModalBody, ModalFooter, ModalCloseButton, FormControl, FormLabel,
  Input, Select, useToast, IconButton, HStack, Spinner, Alert, AlertIcon,
  Text, Tag, TagLabel, TagCloseButton, Wrap, WrapItem,
} from '@chakra-ui/react';
import { FiPlus, FiEdit2, FiTrash2, FiShield } from 'react-icons/fi';
import { useQuery, useMutation, useQueryClient } from 'react-query';
import { useTranslation } from 'react-i18next';
import { useCrudService } from '../../utils/createCrudService';
import { useAuth } from '../../context/AuthContext';

const UserManagement = () => {
  const toast = useToast();
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const { user: currentUser, isSuperAdmin, axiosInstance } = useAuth();
  const { isOpen, onOpen, onClose } = useDisclosure();
  const [editingUser, setEditingUser] = useState(null);
  const [form, setForm] = useState({
    username: '', email: '', first_name: '', last_name: '', role: 'user', password: '', company: '', group_ids: [],
  });
  const [selectedGroupId, setSelectedGroupId] = useState('');
  const userService = useCrudService('/users', { resourceName: 'utilisateurs' });
  const companyService = useCrudService('/companies', { resourceName: 'entreprises' });
  const groupService = useCrudService('/groups', { resourceName: 'groupes' });

  const { data: companies = [] } = useQuery(
    'companies',
    () => companyService.getAll(),
    { enabled: isSuperAdmin }
  );
  const companyList = Array.isArray(companies) ? companies : companies.results || [];

  const { data: groups = [] } = useQuery('groups', () => groupService.getAll());
  const groupList = Array.isArray(groups) ? groups : groups.results || [];

  const { data: users = [], isLoading, error } = useQuery(
    'managed-users',
    () => userService.getAll(),
  );

  const createMutation = useMutation(
    (data) => userService.create(data),
    {
      onSuccess: () => {
        queryClient.invalidateQueries('managed-users');
        toast({ title: t('admin.userCreated'), status: 'success', duration: 3000 });
        handleClose();
      },
      onError: (err) => {
        toast({ title: t('common.error'), description: JSON.stringify(err.response?.data || t('common.error')), status: 'error', duration: 3000 });
      },
    }
  );

  const updateMutation = useMutation(
    ({ id, data }) => userService.patch(id, data),
    {
      onSuccess: () => {
        queryClient.invalidateQueries('managed-users');
        toast({ title: t('admin.userUpdated'), status: 'success', duration: 3000 });
        handleClose();
      },
      onError: (err) => {
        toast({ title: t('common.error'), description: JSON.stringify(err.response?.data || t('common.error')), status: 'error', duration: 3000 });
      },
    }
  );

  const deleteMutation = useMutation(
    (id) => userService.remove(id),
    {
      onSuccess: () => {
        queryClient.invalidateQueries('managed-users');
        toast({ title: t('admin.userDeleted'), status: 'info', duration: 3000 });
      },
    }
  );

  const handleOpen = (user = null) => {
    if (user) {
      setEditingUser(user);
      setForm({
        username: user.username,
        email: user.email,
        first_name: user.first_name || '',
        last_name: user.last_name || '',
        role: user.role,
        password: '',
        company: user.company || '',
        phone: user.phone || '',
        group_ids: user.groups || [],
      });
    } else {
      setEditingUser(null);
      setForm({ username: '', email: '', first_name: '', last_name: '', role: 'user', password: '', company: isSuperAdmin ? '' : (currentUser?.company || ''), phone: '', group_ids: [] });
    }
    onOpen();
  };

  const handleClose = () => {
    setEditingUser(null);
    setForm({ username: '', email: '', first_name: '', last_name: '', role: 'user', password: '', company: isSuperAdmin ? '' : (currentUser?.company || ''), phone: '', group_ids: [] });
    setSelectedGroupId('');
    onClose();
  };

  const addGroupToForm = () => {
    if (!selectedGroupId) return;
    const id = parseInt(selectedGroupId);
    if (!form.group_ids.includes(id)) {
      setForm({ ...form, group_ids: [...form.group_ids, id] });
    }
    setSelectedGroupId('');
  };

  const removeGroupFromForm = (groupId) => {
    setForm({ ...form, group_ids: form.group_ids.filter((id) => id !== groupId) });
  };

  const handleSubmit = async () => {
    const data = { ...form };
    const groupIds = data.group_ids;
    delete data.group_ids;
    if (!data.password) delete data.password;

    const onDone = async (userData) => {
      const userId = editingUser ? editingUser.id : userData?.id;
      if (userId && groupIds.length > 0) {
        const currentGroups = editingUser?.groups || [];
        const toAdd = groupIds.filter((id) => !currentGroups.includes(id));
        const toRemove = currentGroups.filter((id) => !groupIds.includes(id));
        for (const gid of toAdd) {
          await axiosInstance.post(`/groups/${gid}/add_member/`, { user_id: userId });
        }
        for (const gid of toRemove) {
          await axiosInstance.post(`/groups/${gid}/remove_member/`, { user_id: userId });
        }
      }
    };

    if (editingUser) {
      updateMutation.mutate({ id: editingUser.id, data }, {
        onSuccess: () => onDone(),
      });
    } else {
      createMutation.mutate(data, {
        onSuccess: (result) => onDone(result),
      });
    }
  };

  const getRoleBadge = (role) => {
    const colors = { superadmin: 'purple', admin: 'orange', user: 'green' };
    const labels = {
      superadmin: t('admin.roles.superAdmin'),
      admin: t('admin.roles.admin'),
      user: t('admin.roles.user'),
    };
    return <Badge colorScheme={colors[role] || 'gray'}>{labels[role] || role}</Badge>;
  };

  if (isLoading) return <Box p={8}><Spinner size="xl" /></Box>;
  if (error) return <Box p={8}><Alert status="error"><AlertIcon />{t('admin.loadError')}</Alert></Box>;

  const userList = Array.isArray(users) ? users : users.results || [];

  return (
    <Box p={8}>
      <HStack justify="space-between" mb={6}>
        <Heading size="lg">{t('admin.userManagement')}</Heading>
        <Button leftIcon={<FiPlus />} colorScheme="blue" onClick={() => handleOpen()}>
          {t('admin.newUser')}
        </Button>
      </HStack>

      <Table variant="simple">
        <Thead>
          <Tr>
            <Th>{t('admin.username')}</Th>
            <Th>{t('admin.column.email')}</Th>
            <Th>{t('admin.phone')}</Th>
            <Th>{t('admin.column.fullName')}</Th>
            <Th>{t('admin.column.role')}</Th>
            <Th>{t('admin.column.company')}</Th>
            <Th>{t('admin.column.groups')}</Th>
            <Th>{t('admin.column.actions')}</Th>
          </Tr>
        </Thead>
        <Tbody>
          {userList.map((u) => (
            <Tr key={u.id}>
              <Td fontWeight="600">{u.username}</Td>
              <Td>{u.email}</Td>
              <Td>{u.phone || '-'}</Td>
              <Td>{u.first_name} {u.last_name}</Td>
              <Td>{getRoleBadge(u.role)}</Td>
              <Td>{u.company_detail?.name || '-'}</Td>
              <Td>
                {u.groups && u.groups.length > 0 ? (
                  <Wrap>
                    {u.groups.map((gid) => {
                      const g = groupList.find((gr) => gr.id === gid);
                      return (
                        <WrapItem key={gid}>
                          <Badge colorScheme="purple" fontSize="xs">{g ? g.name : `#${gid}`}</Badge>
                        </WrapItem>
                      );
                    })}
                  </Wrap>
                ) : '-'}
              </Td>
              <Td>
                <HStack spacing={2}>
                  <IconButton size="sm" icon={<FiEdit2 />} onClick={() => handleOpen(u)} aria-label={t('common.edit')} />
                  {u.id !== currentUser?.id && (
                    <IconButton size="sm" icon={<FiTrash2 />} colorScheme="red" onClick={() => deleteMutation.mutate(u.id)} aria-label={t('common.delete')} />
                  )}
                </HStack>
              </Td>
            </Tr>
          ))}
        </Tbody>
      </Table>

      <Modal isOpen={isOpen} onClose={handleClose} size="lg">
        <ModalOverlay />
        <ModalContent>
          <ModalHeader>{editingUser ? t('admin.editUser') : t('admin.createUser')}</ModalHeader>
          <ModalCloseButton />
          <ModalBody>
            <FormControl mb={4} isRequired>
              <FormLabel>{t('admin.username')}</FormLabel>
              <Input
                value={form.username}
                onChange={(e) => setForm({ ...form, username: e.target.value })}
                isDisabled={!!editingUser}
              />
            </FormControl>
            <FormControl mb={4} isRequired>
              <FormLabel>{t('admin.column.email')}</FormLabel>
              <Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </FormControl>
            <FormControl mb={4}>
              <FormLabel>{t('admin.phone')}</FormLabel>
              <Input value={form.phone || ''} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            </FormControl>
            <HStack mb={4} spacing={4}>
              <FormControl>
                <FormLabel>{t('admin.firstName')}</FormLabel>
                <Input value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />
              </FormControl>
              <FormControl>
                <FormLabel>{t('admin.lastName')}</FormLabel>
                <Input value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />
              </FormControl>
            </HStack>
            <FormControl mb={4}>
              <FormLabel>{t('admin.column.role')}</FormLabel>
              <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
                <option value="user">{t('admin.roles.user')}</option>
                <option value="admin">{t('admin.roles.admin')}</option>
                {isSuperAdmin && <option value="superadmin">{t('admin.roles.superAdmin')}</option>}
              </Select>
            </FormControl>
            <FormControl mb={4}>
              <FormLabel>{t('admin.column.company')}{!isSuperAdmin ? '' : ' *'}</FormLabel>
              {isSuperAdmin ? (
                <Select
                  value={form.company}
                  onChange={(e) => setForm({ ...form, company: e.target.value })}
                  placeholder={t('admin.selectCompany')}
                >
                  {companyList.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </Select>
              ) : (
                <Input
                  value={currentUser?.company_detail?.name || ''}
                  isReadOnly
                  bg="gray.100"
                />
              )}
            </FormControl>
            <FormControl mb={4}>
              <FormLabel>{t('admin.column.groups')}</FormLabel>
              <HStack mb={2}>
                <Select
                  value={selectedGroupId}
                  onChange={(e) => setSelectedGroupId(e.target.value)}
                  placeholder={t('admin.selectGroup')}
                  flex={1}
                >
                  {groupList
                    .filter((g) => !form.group_ids.includes(g.id))
                    .map((g) => (
                      <option key={g.id} value={g.id}>{g.name} ({g.company_name})</option>
                    ))}
                </Select>
                <Button size="sm" onClick={addGroupToForm} colorScheme="purple">{t('common.add')}</Button>
              </HStack>
              {form.group_ids.length > 0 && (
                <Wrap>
                  {form.group_ids.map((id) => {
                    const g = groupList.find((gr) => gr.id === id);
                    return (
                      <WrapItem key={id}>
                        <Tag size="md" colorScheme="purple" borderRadius="full">
                          <TagLabel>{g ? g.name : `#${id}`}</TagLabel>
                          <TagCloseButton onClick={() => removeGroupFromForm(id)} />
                        </Tag>
                      </WrapItem>
                    );
                  })}
                </Wrap>
              )}
            </FormControl>
            <FormControl mb={4} isRequired={!editingUser}>
              <FormLabel>{t('admin.password')}{editingUser ? ` (${t('admin.passwordHint')})` : ''}</FormLabel>
              <Input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </FormControl>
          </ModalBody>
          <ModalFooter>
            <Button variant="ghost" mr={3} onClick={handleClose}>{t('common.cancel')}</Button>
            <Button colorScheme="blue" onClick={handleSubmit} isLoading={createMutation.isLoading || updateMutation.isLoading}>
              {editingUser ? t('common.update') : t('common.create')}
            </Button>
          </ModalFooter>
        </ModalContent>
      </Modal>
    </Box>
  );
};

export default UserManagement;
