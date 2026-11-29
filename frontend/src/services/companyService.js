import axios from 'axios';
import { API_URL } from '../utils/apiConfig';

export const getPublicCompanies = async () => {
  const { data } = await axios.get(`${API_URL}/auth/companies/`);
  return Array.isArray(data) ? data : data.results || [];
};
