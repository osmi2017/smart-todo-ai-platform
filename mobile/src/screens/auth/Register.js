import React, { useEffect, useState } from 'react';
import {
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  ScrollView,
} from 'react-native';
import { useAuth } from '../../context/AuthContext';
import { authService } from '../../api/services';
import { Button, Input, ErrorBanner } from '../../components/ui';
import { THEME } from '../../theme';

const EMPTY = {
  first_name: '',
  last_name: '',
  username: '',
  email: '',
  password: '',
  password2: '',
  company_name: '',
  company_description: '',
};

export default function Register({ navigation }) {
  const { register } = useAuth();
  const [form, setForm] = useState(EMPTY);
  const [companyMode, setCompanyMode] = useState('create');
  const [companies, setCompanies] = useState([]);
  const [companyId, setCompanyId] = useState(null);
  const [companiesLoading, setCompaniesLoading] = useState(false);
  const [fieldErrors, setFieldErrors] = useState({});
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  const set = (key) => (value) => setForm((f) => ({ ...f, [key]: value }));

  useEffect(() => {
    if (companyMode !== 'select') return undefined;
    let active = true;
    setCompaniesLoading(true);
    authService
      .companies()
      .then((data) => {
        if (active) setCompanies(Array.isArray(data) ? data : data.results || []);
      })
      .catch(() => {
        if (active) setError("Impossible de charger les entreprises.");
      })
      .finally(() => {
        if (active) setCompaniesLoading(false);
      });
    return () => {
      active = false;
    };
  }, [companyMode]);

  const handleSubmit = async () => {
    setError(null);
    setFieldErrors({});
    if (form.password !== form.password2) {
      setError('Les mots de passe ne correspondent pas.');
      return;
    }
    if (companyMode === 'create' && !form.company_name.trim()) {
      setError('Le nom de l’entreprise est requis.');
      return;
    }
    if (companyMode === 'select' && !companyId) {
      setError('Veuillez sélectionner une entreprise.');
      return;
    }

    setLoading(true);
    try {
      const payload = {
        first_name: form.first_name,
        last_name: form.last_name,
        username: form.username,
        email: form.email,
        password: form.password,
        password2: form.password2,
      };
      if (companyMode === 'create') {
        payload.company_name = form.company_name.trim();
        payload.company_description = form.company_description.trim();
      } else {
        payload.company_id = companyId;
      }
      const result = await register(payload);
      const isPending = result?.approval_status === 'pending';
      Alert.alert(
        isPending ? 'Compte en attente d’approbation' : 'Inscription réussie',
        result?.message || (isPending
          ? "Votre compte est en attente d'approbation par l'administrateur de l'entreprise."
          : 'Vous pouvez maintenant vous connecter.')
      );
      navigation.navigate('Login');
    } catch (e) {
      const data = e?.response?.data;
      const companyError = data?.company_name?.[0] || data?.company_id?.[0];
      if (companyError) {
        setError(companyError);
      } else if (data && typeof data === 'object' && !data.non_field_errors) {
        setFieldErrors(data);
      } else {
        setError(data?.non_field_errors?.[0] || e?.message || "Échec de l'inscription.");
      }
    } finally {
      setLoading(false);
    }
  };

  const fe = (key) => (fieldErrors[key] || []).join(' ');

  return (
    <KeyboardAvoidingView
      style={styles.wrap}
      behavior={Platform.OS === 'ios' ? 'padding' : undefined}
    >
      <ScrollView contentContainerStyle={styles.content} keyboardShouldPersistTaps="handled">
        <View style={styles.brandBox}>
          <Text style={styles.logo}>🧠</Text>
          <Text style={styles.brand}>Promis AI</Text>
          <Text style={styles.formTitle}>Créer un compte</Text>
        </View>

        <View style={styles.formCard}>
          {error ? <ErrorBanner message={error} /> : null}
          <Input label="Prénom" value={form.first_name} onChangeText={set('first_name')} error={fe('first_name')} />
          <Input label="Nom" value={form.last_name} onChangeText={set('last_name')} error={fe('last_name')} />
          <Input
            label="Nom d'utilisateur"
            autoCapitalize="none"
            autoCorrect={false}
            value={form.username}
            onChangeText={set('username')}
            error={fe('username')}
          />
          <Input
            label="Email"
            autoCapitalize="none"
            keyboardType="email-address"
            value={form.email}
            onChangeText={set('email')}
            error={fe('email')}
          />

          <Text style={styles.fieldLabel}>Entreprise</Text>
          <View style={styles.modeRow}>
            <Pressable
              onPress={() => setCompanyMode('create')}
              style={[styles.modeButton, companyMode === 'create' && styles.modeButtonActive]}
            >
              <Text style={[styles.modeButtonText, companyMode === 'create' && styles.modeButtonTextActive]}>
                Créer une entreprise
              </Text>
            </Pressable>
            <Pressable
              onPress={() => setCompanyMode('select')}
              style={[styles.modeButton, companyMode === 'select' && styles.modeButtonActive]}
            >
              <Text style={[styles.modeButtonText, companyMode === 'select' && styles.modeButtonTextActive]}>
                Rejoindre une entreprise
              </Text>
            </Pressable>
          </View>

          {companyMode === 'create' ? (
            <>
              <Input
                label="Nom de l'entreprise"
                value={form.company_name}
                onChangeText={set('company_name')}
                error={fe('company_name')}
              />
              <Input
                label="Description (facultatif)"
                value={form.company_description}
                onChangeText={set('company_description')}
              />
            </>
          ) : (
            <View style={styles.companyList}>
              {companiesLoading ? (
                <Text style={styles.helper}>Chargement des entreprises...</Text>
              ) : companies.length === 0 ? (
                <Text style={styles.helper}>Aucune entreprise disponible.</Text>
              ) : (
                companies.map((company) => (
                  <Pressable
                    key={company.id}
                    onPress={() => setCompanyId(company.id)}
                    style={[styles.companyRow, companyId === company.id && styles.companyRowActive]}
                  >
                    <Text style={[styles.companyRowText, companyId === company.id && styles.companyRowTextActive]}>
                      {company.name}
                    </Text>
                  </Pressable>
                ))
              )}
            </View>
          )}

          <Input
            label="Mot de passe"
            secureTextEntry
            value={form.password}
            onChangeText={set('password')}
            error={fe('password')}
          />
          <Input
            label="Confirmer le mot de passe"
            secureTextEntry
            value={form.password2}
            onChangeText={set('password2')}
            error={fe('password2')}
          />
          <Button title="S'inscrire" onPress={handleSubmit} loading={loading} size="lg" />
        </View>

        <View style={styles.footerRow}>
          <Text style={styles.footerText}>Déjà un compte ? </Text>
          <Text style={styles.link} onPress={() => navigation.goBack()}>
            Se connecter
          </Text>
        </View>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: THEME.colors.background },
  content: { padding: 24, flexGrow: 1 },
  brandBox: { alignItems: 'center', marginTop: 24, marginBottom: 20 },
  logo: { fontSize: 48 },
  brand: { fontSize: THEME.text.xxl, fontWeight: '800', color: THEME.colors.brand[700] },
  formTitle: { fontSize: THEME.text.lg, fontWeight: '600', marginTop: 8, color: THEME.colors.text.secondary },
  formCard: {
    backgroundColor: THEME.colors.surface,
    borderRadius: THEME.radii.xl,
    padding: 20,
    borderWidth: 1,
    borderColor: THEME.colors.border,
  },
  fieldLabel: { fontSize: 13, fontWeight: '600', color: THEME.colors.text.secondary, marginBottom: 8 },
  modeRow: { flexDirection: 'row', gap: 8, marginBottom: 12 },
  modeButton: {
    flex: 1,
    paddingVertical: 10,
    paddingHorizontal: 8,
    borderRadius: THEME.radii.md,
    borderWidth: 1,
    borderColor: THEME.colors.border,
    alignItems: 'center',
  },
  modeButtonActive: { backgroundColor: THEME.colors.brand[500], borderColor: THEME.colors.brand[500] },
  modeButtonText: { fontSize: 12, fontWeight: '600', color: THEME.colors.text.secondary },
  modeButtonTextActive: { color: '#fff' },
  companyList: { gap: 6, marginBottom: 12 },
  companyRow: {
    paddingVertical: 10,
    paddingHorizontal: 12,
    borderRadius: THEME.radii.md,
    borderWidth: 1,
    borderColor: THEME.colors.border,
  },
  companyRowActive: { borderColor: THEME.colors.brand[500], backgroundColor: THEME.colors.brand[50] },
  companyRowText: { fontSize: 14, color: THEME.colors.text.primary },
  companyRowTextActive: { color: THEME.colors.brand[700], fontWeight: '600' },
  helper: { fontSize: 13, color: THEME.colors.text.muted, paddingVertical: 8 },
  footerRow: { flexDirection: 'row', justifyContent: 'center', marginTop: 20 },
  footerText: { color: THEME.colors.text.secondary },
  link: { color: THEME.colors.brand[600], fontWeight: '600' },
});
