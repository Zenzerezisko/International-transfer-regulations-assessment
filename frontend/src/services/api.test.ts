import { describe, expect, it } from 'vitest';
import { mapValidationIssues, RequestError } from './api';
import { requiredAssessmentFields } from '../utils/assessmentSchema';
import { statusTone } from '../utils/status';

describe('API validation mapping', () => {
  it('maps FastAPI nested 422 locations to dotted field paths', () => {
    expect(mapValidationIssues([{ loc: ['body', 'vendor_questionnaire', 'legal_entity'], msg: 'String should have at least 1 character' }])).toEqual({ 'vendor_questionnaire.legal_entity': 'String should have at least 1 character' });
  });
  it('ignores malformed error details safely', () => { expect(mapValidationIssues('invalid')).toEqual({}); });
  it('normalizes request errors without requiring the response payload in the UI', () => { expect(new RequestError({ message: 'Unavailable', status: 503 }).status).toBe(503); });
});

describe('questionnaire field validation', () => {
  it('accepts minimum required fields with backend string limits', () => {
    expect(requiredAssessmentFields.safeParse({ title: 'Transfer assessment', organisation_name: 'Example GmbH', exporter_country: 'DE', destination_country: 'US', vendor_name: 'Vendor', processing_purpose: 'Hosting' }).success).toBe(true);
  });
  it('requires the required fields and rejects oversized title', () => {
    expect(requiredAssessmentFields.safeParse({}).success).toBe(false);
    expect(requiredAssessmentFields.safeParse({ title: 't'.repeat(201), organisation_name: 'Org', exporter_country: 'DE', destination_country: 'US', vendor_name: 'Vendor', processing_purpose: 'Hosting' }).success).toBe(false);
  });
});

describe('status presentation mapping', () => {
  it('uses labels that distinguish uncertainty, transfer indication, and risk', () => {
    expect(statusTone('transfer_indicated')).toBe('cyan');
    expect(statusTone('indeterminate')).toBe('muted');
    expect(statusTone('critical')).toBe('coral');
    expect(statusTone('available')).toBe('teal');
  });
});
