/**
 * Unified API barrel export.
 * Re-exports all domain feature APIs and types for full backward compatibility
 * while organizing code into modular, scalable domain features.
 */
import api from './client';

export * from '../features/auth';
export * from '../features/inboxes';
export * from '../features/messages';
export * from '../features/billing';
export * from '../features/developer';
export * from '../features/abuse';
export * from '../features/admin';

export default api;
