import type { components } from './api.generated';

export type Schemas = components['schemas'];
export type AssessmentSubmission = Schemas['AssessmentSubmission'];
export type AssessmentResult = Schemas['AssessmentResponse'];
export type AssessmentPage = Schemas['AssessmentListResponse'];
export type AssessmentSummary = Schemas['AssessmentSummary'];
export type Questionnaire = Schemas['AssessmentQuestionnaireSnapshot'];
export type TransferContext = Schemas['TransferContext'];
export type RiskContext = Schemas['RiskContext'];
export type LegalFacts = Schemas['LegalFacts'];
export type SafeguardFacts = Schemas['SafeguardFacts'];
export type GDPRRole = Schemas['GDPRRole'];
export type KnowledgeStatus = Schemas['KnowledgeStatus'];
export type TransferFrequency = Schemas['TransferFrequency'];
export type TransferMechanism = Schemas['TransferMechanism'];
export type DocumentStatus = Schemas['DocumentStatus'];

export type ValidationIssue = { loc: Array<string | number>; msg: string; type: string };
export type ApiError = { message: string; status?: number; fieldErrors?: Record<string, string>; details?: unknown };
