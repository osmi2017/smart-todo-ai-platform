import React, { useState } from 'react';
import {
  Box,
  Button,
  Container,
  FormControl,
  FormLabel,
  Input,
  Stack,
  Heading,
  Text,
  Link,
  Card,
  InputGroup,
  InputRightElement,
  IconButton,
  useToast,
  FormErrorMessage,
  Flex,
  Icon,
  HStack,
  VStack,
  Radio,
  RadioGroup,
  Select,
  useBreakpointValue,
} from '@chakra-ui/react';
import { FiEye, FiEyeOff, FiCpu, FiZap, FiShield, FiCheckCircle } from 'react-icons/fi';
import { Link as RouterLink, useNavigate } from 'react-router-dom';
import { useQuery } from 'react-query';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import { getPublicCompanies } from '../services/companyService';

const Register = () => {
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [companyMode, setCompanyMode] = useState('create');
  const [formData, setFormData] = useState({
    username: '',
    email: '',
    password: '',
    password2: '',
    first_name: '',
    last_name: '',
    company_name: '',
    company_description: '',
    company_id: '',
  });
  const [errors, setErrors] = useState({});

  const navigate = useNavigate();
  const toast = useToast();
  const { register } = useAuth();
  const { t } = useTranslation();

  const { data: companies = [], isLoading: companiesLoading } = useQuery(
    'public-companies',
    getPublicCompanies,
    { staleTime: 5 * 60 * 1000, enabled: companyMode === 'select' }
  );

  const handleChange = (e) => {
    const { name, value } = e.target;
    setFormData(prev => ({ ...prev, [name]: value }));
    if (errors[name]) {
      setErrors(prev => ({ ...prev, [name]: '' }));
    }
  };

  const validateForm = () => {
    const newErrors = {};
    if (!formData.username) newErrors.username = t('auth.usernameRequired');
    else if (formData.username.length < 3) newErrors.username = t('auth.usernameMinLength');
    if (!formData.email) newErrors.email = t('auth.emailRequired');
    else if (!/\S+@\S+\.\S+/.test(formData.email)) newErrors.email = t('auth.emailInvalid');
    if (!formData.password) newErrors.password = t('auth.passwordRequired');
    else if (formData.password.length < 6) newErrors.password = t('auth.passwordMinLength');
    if (!formData.password2) newErrors.password2 = t('auth.confirmationRequired');
    else if (formData.password !== formData.password2) {
      newErrors.password2 = t('auth.passwordsNoMatch');
    }
    if (companyMode === 'create') {
      if (!formData.company_name.trim()) newErrors.company_name = t('auth.companyNameRequired');
    } else if (!formData.company_id) {
      newErrors.company_id = t('auth.companySelectRequired');
    }
    return newErrors;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    const newErrors = validateForm();
    if (Object.keys(newErrors).length > 0) {
      setErrors(newErrors);
      return;
    }
    setIsLoading(true);
    const { username, email, password, password2, first_name, last_name } = formData;
    const payload = { username, email, password, password2, first_name, last_name };
    if (companyMode === 'create') {
      payload.company_name = formData.company_name.trim();
      payload.company_description = formData.company_description.trim();
    } else {
      payload.company_id = Number(formData.company_id);
    }
    const result = await register(payload);
    if (result.success) {
      toast({
        title: t('auth.registerSuccess'),
        description: t('auth.registerSuccessDesc'),
        status: 'success',
        duration: 3000,
        isClosable: true,
      });
      navigate('/login');
    }
    setIsLoading(false);
  };

  const features = [
    { icon: FiZap, text: t('auth.features.taskManagement') },
    { icon: FiShield, text: t('auth.features.multiTenant') },
    { icon: FiCheckCircle, text: t('auth.features.ai') },
  ];

  const inputProps = {
    size: 'lg',
    bg: 'gray.50',
    border: '1px solid',
    borderColor: 'gray.200',
    _hover: { borderColor: 'gray.300' },
    _focus: { bg: 'white', borderColor: 'brand.500', boxShadow: '0 0 0 3px rgba(59,91,219,0.1)' },
  };

  return (
    <Flex minH="100vh">
      {/* Left panel - Branding */}
      <Box
        display={{ base: 'none', md: 'flex' }}
        flex={1}
        bgGradient="linear(135deg, #1e3288 0%, #3b5bdb 40%, #d946ef 100%)"
        direction="column"
        justify="center"
        align="center"
        p={12}
        position="relative"
        overflow="hidden"
      >
        <Box
          position="absolute"
          top="10%"
          left="10%"
          w="300px"
          h="300px"
          borderRadius="full"
          bg="rgba(255,255,255,0.05)"
        />
        <Box
          position="absolute"
          bottom="15%"
          right="15%"
          w="200px"
          h="200px"
          borderRadius="full"
          bg="rgba(255,255,255,0.05)"
        />

        <VStack spacing={10} zIndex={1}>
          <Box
            w={20}
            h={20}
            borderRadius="2xl"
            bg="rgba(255,255,255,0.15)"
            backdropFilter="blur(10px)"
            display="flex"
            alignItems="center"
            justifyContent="center"
          >
            <Icon as={FiCpu} color="white" boxSize={10} />
          </Box>

          <VStack spacing={3} textAlign="center">
            <Heading color="white" fontSize="3xl" fontWeight="700">
              Promis AI
            </Heading>
            <Text color="whiteAlpha.800" fontSize="lg" maxW="sm">
              {t('auth.registerSubtitle')}
            </Text>
          </VStack>

          <VStack spacing={4} align="flex-start">
            {features.map((feature, i) => (
              <HStack key={i} spacing={3} color="white">
                <Box
                  w={8}
                  h={8}
                  borderRadius="lg"
                  bg="rgba(255,255,255,0.15)"
                  display="flex"
                  alignItems="center"
                  justifyContent="center"
                >
                  <Icon as={feature.icon} boxSize={4} />
                </Box>
                <Text fontSize="sm" fontWeight="500">
                  {feature.text}
                </Text>
              </HStack>
            ))}
          </VStack>
        </VStack>
      </Box>

      {/* Right panel - Form */}
      <Box flex={1} display="flex" align="center" justify="center" p={{ base: 6, md: 12 }} bg="gray.50">
        <Box w="100%" maxW="480px">
          {/* Mobile logo */}
          <HStack
            spacing={3}
            mb={8}
            display={{ base: 'flex', md: 'none' }}
            justify="center"
          >
            <Box
              w={12}
              h={12}
              borderRadius="xl"
              bgGradient="linear(135deg, brand.500, accent.500)"
              display="flex"
              alignItems="center"
              justifyContent="center"
            >
              <Icon as={FiCpu} color="white" boxSize={6} />
            </Box>
            <Heading size="xl" fontWeight="700">
              Promis AI
            </Heading>
          </HStack>

          <VStack spacing={2} mb={8} textAlign="center">
            <Heading size="xl" fontWeight="700" color="gray.800">
              {t('auth.createAccount')}
            </Heading>
            <Text color="gray.500" fontSize="md">
              {t('auth.registerSubtitleDesc')}
            </Text>
          </VStack>

          <Card p={8} shadow={{ base: 'sm', md: 'lg' }}>
            <form onSubmit={handleSubmit}>
              <Stack spacing={5}>
                <HStack spacing={4}>
                  <FormControl isRequired isInvalid={!!errors.first_name}>
                    <FormLabel fontSize="sm" fontWeight="500" color="gray.700">{t('auth.firstName')}</FormLabel>
                    <Input
                      name="first_name"
                      value={formData.first_name}
                      onChange={handleChange}
                      placeholder="Jean"
                      {...inputProps}
                    />
                    <FormErrorMessage>{errors.first_name}</FormErrorMessage>
                  </FormControl>
                  <FormControl isRequired isInvalid={!!errors.last_name}>
                    <FormLabel fontSize="sm" fontWeight="500" color="gray.700">{t('auth.lastName')}</FormLabel>
                    <Input
                      name="last_name"
                      value={formData.last_name}
                      onChange={handleChange}
                      placeholder="Dupont"
                      {...inputProps}
                    />
                    <FormErrorMessage>{errors.last_name}</FormErrorMessage>
                  </FormControl>
                </HStack>

                <FormControl>
                  <FormLabel fontSize="sm" fontWeight="500" color="gray.700">
                    {t('auth.companySetup')}
                  </FormLabel>
                  <RadioGroup value={companyMode} onChange={setCompanyMode}>
                    <Stack direction={{ base: 'column', sm: 'row' }} spacing={4}>
                      <Radio value="create" colorScheme="brand">
                        {t('auth.createCompany')}
                      </Radio>
                      <Radio value="select" colorScheme="brand">
                        {t('auth.selectCompany')}
                      </Radio>
                    </Stack>
                  </RadioGroup>
                </FormControl>

                {companyMode === 'create' ? (
                  <>
                    <FormControl isRequired isInvalid={!!errors.company_name}>
                      <FormLabel fontSize="sm" fontWeight="500" color="gray.700">
                        {t('auth.companyName')}
                      </FormLabel>
                      <Input
                        name="company_name"
                        value={formData.company_name}
                        onChange={handleChange}
                        placeholder={t('auth.companyNamePlaceholder')}
                        {...inputProps}
                      />
                      <FormErrorMessage>{errors.company_name}</FormErrorMessage>
                    </FormControl>
                    <FormControl>
                      <FormLabel fontSize="sm" fontWeight="500" color="gray.700">
                        {t('auth.companyDescription')}
                      </FormLabel>
                      <Input
                        name="company_description"
                        value={formData.company_description}
                        onChange={handleChange}
                        placeholder={t('auth.companyDescriptionPlaceholder')}
                        {...inputProps}
                      />
                    </FormControl>
                  </>
                ) : (
                  <FormControl isRequired isInvalid={!!errors.company_id}>
                    <FormLabel fontSize="sm" fontWeight="500" color="gray.700">
                      {t('auth.company')}
                    </FormLabel>
                    <Select
                      name="company_id"
                      placeholder={companiesLoading ? t('auth.loadingCompanies') : t('auth.selectCompanyPlaceholder')}
                      value={formData.company_id}
                      onChange={handleChange}
                      isDisabled={companiesLoading}
                      size="lg"
                      bg="gray.50"
                      borderColor="gray.200"
                    >
                      {companies.map((company) => (
                        <option key={company.id} value={company.id}>
                          {company.name}
                        </option>
                      ))}
                    </Select>
                    <FormErrorMessage>{errors.company_id}</FormErrorMessage>
                  </FormControl>
                )}

                <FormControl isRequired isInvalid={!!errors.username}>
                  <FormLabel fontSize="sm" fontWeight="500" color="gray.700">{t('auth.username')}</FormLabel>
                  <Input
                    name="username"
                    value={formData.username}
                    onChange={handleChange}
                    placeholder="jdupont"
                    {...inputProps}
                  />
                  <FormErrorMessage>{errors.username}</FormErrorMessage>
                </FormControl>

                <FormControl isRequired isInvalid={!!errors.email}>
                  <FormLabel fontSize="sm" fontWeight="500" color="gray.700">{t('auth.email')}</FormLabel>
                  <Input
                    name="email"
                    type="email"
                    value={formData.email}
                    onChange={handleChange}
                    placeholder="jean.dupont@email.com"
                    {...inputProps}
                  />
                  <FormErrorMessage>{errors.email}</FormErrorMessage>
                </FormControl>

                <FormControl isRequired isInvalid={!!errors.password}>
                  <FormLabel fontSize="sm" fontWeight="500" color="gray.700">{t('auth.password')}</FormLabel>
                  <InputGroup size="lg">
                    <Input
                      name="password"
                      type={showPassword ? 'text' : 'password'}
                      value={formData.password}
                      onChange={handleChange}
                      placeholder="••••••••"
                      {...inputProps}
                    />
                    <InputRightElement>
                      <IconButton
                        icon={showPassword ? <FiEyeOff /> : <FiEye />}
                        variant="ghost"
                        size="sm"
                        onClick={() => setShowPassword(!showPassword)}
                        color="gray.400"
                      />
                    </InputRightElement>
                  </InputGroup>
                  <FormErrorMessage>{errors.password}</FormErrorMessage>
                </FormControl>

                <FormControl isRequired isInvalid={!!errors.password2}>
                  <FormLabel fontSize="sm" fontWeight="500" color="gray.700">{t('auth.confirmPassword')}</FormLabel>
                  <InputGroup size="lg">
                    <Input
                      name="password2"
                      type={showConfirmPassword ? 'text' : 'password'}
                      value={formData.password2}
                      onChange={handleChange}
                      placeholder="••••••••"
                      {...inputProps}
                    />
                    <InputRightElement>
                      <IconButton
                        icon={showConfirmPassword ? <FiEyeOff /> : <FiEye />}
                        variant="ghost"
                        size="sm"
                        onClick={() => setShowConfirmPassword(!showConfirmPassword)}
                        color="gray.400"
                      />
                    </InputRightElement>
                  </InputGroup>
                  <FormErrorMessage>{errors.password2}</FormErrorMessage>
                </FormControl>

                <Button
                  type="submit"
                  size="lg"
                  fontSize="md"
                  fontWeight="600"
                  isLoading={isLoading}
                  loadingText={t('auth.registerLoading')}
                  bgGradient="linear(135deg, brand.500, brand.600)"
                  color="white"
                  _hover={{
                    bgGradient: "linear(135deg, brand.600, brand.700)",
                    transform: 'translateY(-1px)',
                    boxShadow: '0 4px 12px rgba(59,91,219,0.3)',
                  }}
                  _active={{ transform: 'translateY(0)' }}
                  w="full"
                >
                  {t('auth.registerButton')}
                </Button>
              </Stack>
            </form>

            <VStack spacing={3} mt={6}>
              <Text fontSize="sm" color="gray.500">
                {t('auth.hasAccount')}{' '}
                <Link
                  as={RouterLink}
                  to="/login"
                  color="brand.500"
                  fontWeight="600"
                  _hover={{ color: 'brand.600', textDecoration: 'underline' }}
                >
                  {t('auth.loginRedirect')}
                </Link>
              </Text>
            </VStack>
          </Card>
        </Box>
      </Box>
    </Flex>
  );
};

export default Register;
