import axios from 'axios';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  timeout: 10000,
  headers: {
    'Content-Type': 'application/json',
  },
});

// Interceptor: attaches Bearer token from localStorage (user JWT) or sessionStorage (inbox access token)
api.interceptors.request.use((config) => {
  if (!config.headers.Authorization) {
    const userToken = localStorage.getItem('auth_access_token');
    const inboxToken = sessionStorage.getItem('inbox_access_token');
    const preferGuest = sessionStorage.getItem('prefer_guest_inbox_token') === '1';
    const isGuestEndpoint =
      typeof config.url === 'string' &&
      (config.url.startsWith('/inboxes/') || config.url.startsWith('/messages/'));
    const token = preferGuest && isGuestEndpoint && inboxToken ? inboxToken : userToken || inboxToken;
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
  }
  return config;
});

export default api;
