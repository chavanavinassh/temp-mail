import api from '../../api/client';
import type { AbuseReportCreate, AbuseReportResponse } from './types';

export const abuseApi = {
  report: (data: AbuseReportCreate) =>
    api.post<AbuseReportResponse>('/abuse/report', data).then((r) => r.data),
};
