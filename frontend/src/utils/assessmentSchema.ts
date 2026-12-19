import { z } from 'zod';

export const requiredAssessmentFields = z.object({
  title: z.string().trim().min(1, 'Assessment title is required').max(200),
  organisation_name: z.string().trim().min(1, 'Organisation name is required').max(200),
  exporter_country: z.string().trim().min(2, 'Enter a country name'),
  destination_country: z.string().trim().min(2, 'Enter a destination country'),
  vendor_name: z.string().trim().min(1, 'Vendor name is required').max(200),
  processing_purpose: z.string().trim().min(1, 'Processing purpose is required').max(2000),
});

export type RequiredAssessment = z.infer<typeof requiredAssessmentFields>;
