export interface AbuseReportCreate {
  inbox_id: string;
  report_type: string;
  description?: string;
}

export interface AbuseReportResponse {
  id: string;
  reported_inbox_id: string | null;
  report_type: string;
  status: string;
  created_at: string;
}
