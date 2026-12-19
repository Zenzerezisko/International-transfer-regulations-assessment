import { useState } from 'react';
import { useForm, type FieldPath, type FieldValues } from 'react-hook-form';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Check, Save, Send } from 'lucide-react';
import { api, RequestError } from '../services/api';
import { assessmentKeys } from '../hooks/useAssessments';
import type { AssessmentSubmission } from '../types/models';
import { PageHeading } from '../components/ui/Status';
import { requiredAssessmentFields } from '../utils/assessmentSchema';

const steps = ['Organisation', 'Vendor', 'Processing', 'Transfer', 'Mechanism', 'Safeguards', 'Evidence', 'Review'];
const requiredByStep = [
  requiredAssessmentFields.pick({ title: true, organisation_name: true, exporter_country: true }),
  requiredAssessmentFields.pick({ vendor_name: true }),
  requiredAssessmentFields.pick({ processing_purpose: true }),
  requiredAssessmentFields.pick({ destination_country: true }),
];
const emptyValues: FieldValues = {
  organisation_role: 'unknown', vendor_role: 'unknown', transfer_frequency: 'unknown', transfer_mechanism: 'unknown', scc_status: 'unknown', transfer_impact_assessment_status: 'unknown',
  special_category_data: 'unknown', lawful_basis: '', model_training: 'unknown', other_secondary_purposes: 'unknown', encryption_in_transit: 'unknown', encryption_at_rest: 'unknown', vendor_can_access_plaintext: 'unknown', pseudonymisation: 'unknown', third_country_access: 'unknown',
  transfer_context: { exporter_subject_to_gdpr: 'unknown', personal_data_made_available: 'unknown', recipient_subject_to_gdpr_article_3: 'unknown' },
  vendor_questionnaire: { gdpr_role: 'unknown', uses_subprocessors: 'unknown', subprocessors: [] },
  evidence: { dpa: 'unknown', scc_documentation: 'unknown', vendor_privacy_policy: 'unknown', subprocessor_list: 'unknown', security_documentation: 'unknown' },
};
const draftKey = 'northstar-assessment-draft';

export default function NewAssessmentPage() {
  const saved = (() => { try { return JSON.parse(localStorage.getItem(draftKey) ?? '{}') as FieldValues; } catch { return {}; } })();
  const { register, getValues, setError, clearErrors, formState: { errors } } = useForm({ defaultValues: { ...emptyValues, ...saved } });
  const [step, setStep] = useState(0);
  const [errorText, setErrorText] = useState('');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const mutation = useMutation({ mutationFn: (payload: AssessmentSubmission) => api.create(payload), onSuccess: async (result) => { localStorage.removeItem(draftKey); await queryClient.invalidateQueries({ queryKey: assessmentKeys.lists() }); navigate(`/assessments/${result.assessment_id}`); }, onError: (error) => { if (error instanceof RequestError) { Object.entries(error.fieldErrors ?? {}).forEach(([name, message]) => setError(name as FieldPath<FieldValues>, { message })); } } });

  const saveDraft = () => { localStorage.setItem(draftKey, JSON.stringify(getValues())); setErrorText('Draft saved in this browser only. It has not been sent to the server.'); };
  const next = () => {
    clearErrors();
    if (step < requiredByStep.length) {
      const parsed = requiredByStep[step].safeParse(getValues());
      if (!parsed.success) { parsed.error.issues.forEach((issue) => setError(issue.path.join('.'), { message: issue.message })); setErrorText('Complete the highlighted required fields before continuing.'); return; }
    }
    setStep((current) => Math.min(current + 1, steps.length - 1)); setErrorText('');
  };
  const submit = () => {
    const data = getValues();
    const parsed = requiredAssessmentFields.safeParse(data);
    if (!parsed.success) { setStep(0); setErrorText('Complete the required fields in the Organisation and Vendor steps.'); return; }
    const normalized = {
      ...data,
      organisation_country: data.organisation_country || null,
      data_exporter_country: data.data_exporter_country || null,
      importer_country: data.importer_country || null,
      retention_period: data.retention_period || null,
      lawful_basis: data.lawful_basis || null,
      adequacy_framework_coverage: data.adequacy_framework_coverage || null,
      encryption_key_ownership: data.encryption_key_ownership || null,
      access_controls: data.access_controls || null,
      data_deletion_capabilities: data.data_deletion_capabilities || null,
      encryption_key_control: data.encryption_key_control || null,
      transfer_mechanism_details: data.transfer_mechanism_details || null,
      notes: data.notes || null,
      vendor_questionnaire: { ...data.vendor_questionnaire, name: data.vendor_questionnaire?.name || data.vendor_name, legal_entity: data.vendor_questionnaire?.legal_entity || null, country_of_establishment: data.vendor_questionnaire?.country_of_establishment || data.destination_country, service_description: data.vendor_questionnaire?.service_description || null, subprocessors: typeof data.vendor_questionnaire?.subprocessors === 'string' ? data.vendor_questionnaire.subprocessors.split(',').map((x: string) => x.trim()).filter(Boolean) : [] },
      data_subject_categories: typeof data.data_subject_categories === 'string' ? data.data_subject_categories.split(',').map((x: string) => x.trim()).filter(Boolean) : [],
      personal_data_categories: typeof data.personal_data_categories === 'string' ? data.personal_data_categories.split(',').map((x: string) => x.trim()).filter(Boolean) : [],
      storage_locations: typeof data.storage_locations === 'string' ? data.storage_locations.split(',').map((x: string) => x.trim()).filter(Boolean) : [],
      remote_access_locations: typeof data.remote_access_locations === 'string' ? data.remote_access_locations.split(',').map((x: string) => x.trim()).filter(Boolean) : [],
      security_certifications: typeof data.security_certifications === 'string' ? data.security_certifications.split(',').map((x: string) => x.trim()).filter(Boolean) : [],
      subprocessors: typeof data.subprocessors === 'string' ? data.subprocessors.split(',').map((x: string) => x.trim()).filter(Boolean) : [],
      transfer_context: data.transfer_context ?? emptyValues.transfer_context,
    } as AssessmentSubmission;
    setErrorText(''); mutation.mutate(normalized);
  };

  const input = (label: string, name: string, placeholder = '', type = 'text', hint?: string) => <label className="field"><span>{label}</span><input type={type} placeholder={placeholder} {...register(name)} aria-invalid={Boolean(errors[name])} />{hint && <small>{hint}</small>}{errors[name] && <em>{String(errors[name]?.message)}</em>}</label>;
  const select = (label: string, name: string, values: string[], hint?: string) => <label className="field"><span>{label}</span><select {...register(name)}><option value="">Choose…</option>{values.map((value) => <option value={value} key={value}>{value.replaceAll('_', ' ')}</option>)}</select>{hint && <small>{hint}</small>}{errors[name] && <em>{String(errors[name]?.message)}</em>}</label>;
  const area = (label: string, name: string, placeholder = '', hint?: string) => <label className="field field-wide"><span>{label}</span><textarea rows={3} placeholder={placeholder} {...register(name)} />{hint && <small>{hint}</small>}</label>;

  return <>
    <PageHeading eyebrow="New assessment · Questionnaire" title="Assess a data relationship" description="Record the arrangement as you understand it. Unknown answers are valid; the analysis will identify where evidence is needed." />
    <div className="wizard-layout"><aside className="wizard-steps"><div className="wizard-caption">ASSESSMENT FLOW</div>{steps.map((label, index) => <button key={label} className={`wizard-step ${index === step ? 'wizard-current' : index < step ? 'wizard-done' : ''}`} onClick={() => index < step && setStep(index)} disabled={index > step}><span className="step-number">{index < step ? <Check size={14} /> : `0${index + 1}`}</span><span>{label}</span></button>)}<div className="draft-note"><Save size={15} /><span>Save progress stores a browser-only draft on this device.</span></div></aside>
      <section className="panel wizard-panel"><div className="wizard-header"><div><span className="section-kicker">STEP {String(step + 1).padStart(2, '0')} / 08</span><h2>{steps[step]}</h2></div><div className="progress-track"><i style={{ width: `${((step + 1) / steps.length) * 100}%` }} /></div></div>
        {step === 0 && <div className="form-grid">{input('Assessment title *', 'title', 'e.g. EU customer support data')}{input('Organisation name *', 'organisation_name', 'Legal or operating name')}{input('Country of establishment', 'organisation_country', 'Country')}{select('Organisation GDPR role', 'organisation_role', ['controller', 'processor', 'joint_controller', 'unknown'])}{input('Data exporter country *', 'exporter_country', 'Country')}</div>}
        {step === 1 && <div className="form-grid">{input('Vendor name *', 'vendor_name', 'Vendor or service provider')}{input('Legal entity', 'vendor_questionnaire.legal_entity', 'Registered legal entity')}{input('Vendor country', 'vendor_questionnaire.country_of_establishment', 'Country')}{select('Vendor GDPR role', 'vendor_questionnaire.gdpr_role', ['controller', 'processor', 'joint_controller', 'unknown'])}{select('Uses subprocessors?', 'vendor_questionnaire.uses_subprocessors', ['yes', 'no', 'unknown'])}{input('Subprocessor names', 'vendor_questionnaire.subprocessors', 'Comma separated names')}{area('Service description', 'vendor_questionnaire.service_description', 'What service does the vendor provide?')}</div>}
        {step === 2 && <div className="form-grid">{area('Processing purpose *', 'processing_purpose', 'Describe the service purpose')}{input('Data subject categories', 'data_subject_categories', 'e.g. customers, employees · comma separated')}{input('Personal data categories', 'personal_data_categories', 'e.g. contact details, account data · comma separated')}{select('Special-category data', 'special_category_data', ['yes', 'no', 'unknown'])}{select('Lawful basis (if known)', 'lawful_basis', ['consent', 'contract', 'legal_obligation', 'vital_interests', 'public_task', 'legitimate_interests', 'unknown'])}{input('Retention period', 'retention_period', 'e.g. 24 months')}{select('Used for model training?', 'model_training', ['yes', 'no', 'unknown'])}{select('Other secondary purposes?', 'other_secondary_purposes', ['yes', 'no', 'unknown'])}</div>}
        {step === 3 && <div className="form-grid">{input('Importer / destination country *', 'destination_country', 'Country receiving or accessing data')}{input('Data importer country', 'importer_country', 'If different from destination')}{input('Storage locations', 'storage_locations', 'Countries or regions · comma separated')}{input('Remote access locations', 'remote_access_locations', 'Countries or regions · comma separated')}{select('Transfer frequency', 'transfer_frequency', ['continuous', 'daily', 'weekly', 'monthly', 'occasional', 'one_off', 'unknown'])}{select('Exporter subject to GDPR?', 'transfer_context.exporter_subject_to_gdpr', ['yes', 'no', 'unknown'])}{select('Personal data made available to importer?', 'transfer_context.personal_data_made_available', ['yes', 'no', 'unknown'])}{select('Recipient subject to GDPR Article 3?', 'transfer_context.recipient_subject_to_gdpr_article_3', ['yes', 'no', 'unknown'])}<p className="field-note field-wide">These answers are factual inputs to the backend transfer analysis; the interface does not classify transfers.</p></div>}
        {step === 4 && <div className="form-grid">{select('Transfer mechanism reported', 'transfer_mechanism', ['adequacy_decision', 'standard_contractual_clauses', 'binding_corporate_rules', 'derogation', 'none_identified', 'unknown'])}{select('Adequacy framework coverage (if known)', 'adequacy_framework_coverage', ['yes', 'no', 'unknown'])}{select('SCC documentation status', 'scc_status', ['available', 'not_available', 'requested', 'unknown'])}{select('Transfer Impact Assessment status', 'transfer_impact_assessment_status', ['available', 'not_available', 'requested', 'unknown'])}{area('Mechanism notes', 'transfer_mechanism_details', 'Optional context or document references', 'The backend evaluates the supplied facts. This form does not decide if a mechanism is valid.')}</div>}
        {step === 5 && <div className="form-grid">{select('Encryption in transit', 'encryption_in_transit', ['yes', 'no', 'unknown'])}{select('Encryption at rest', 'encryption_at_rest', ['yes', 'no', 'unknown'])}{input('Encryption key ownership', 'encryption_key_ownership', 'Who controls the keys?')}{select('Can vendor access plaintext?', 'vendor_can_access_plaintext', ['yes', 'no', 'unknown'])}{select('Pseudonymisation', 'pseudonymisation', ['yes', 'no', 'unknown'])}{input('Access controls', 'access_controls', 'Describe access control measures')}{input('Security certifications', 'security_certifications', 'Comma separated names')}{input('Deletion capabilities', 'data_deletion_capabilities', 'Describe deletion and verification')}{select('Third-country government access assessed?', 'third_country_access', ['yes', 'no', 'unknown'])}</div>}
        {step === 6 && <div className="form-grid">{select('Data Processing Agreement (DPA)', 'evidence.dpa', ['available', 'not_available', 'requested', 'unknown'])}{select('SCC documentation', 'evidence.scc_documentation', ['available', 'not_available', 'requested', 'unknown'])}{select('Vendor privacy policy', 'evidence.vendor_privacy_policy', ['available', 'not_available', 'requested', 'unknown'])}{select('Subprocessor list', 'evidence.subprocessor_list', ['available', 'not_available', 'requested', 'unknown'])}{select('Security documentation', 'evidence.security_documentation', ['available', 'not_available', 'requested', 'unknown'])}<p className="field-note field-wide">Document status records availability only. It does not evaluate whether documents are current or sufficient.</p></div>}
        {step === 7 && <div className="review-grid">{flattenValues(getValues()).map(([key, value]) => <div className="review-row" key={key}><span>{key.replaceAll('_', ' ')}</span><strong>{value}</strong></div>)}<p className="field-note field-wide">Submitting sends questionnaire answers to the assessment API for analysis and persistence. Results are indicative and require professional review.</p></div>}
        {errorText && <p className={errorText.startsWith('Draft') ? 'inline-success' : 'inline-error'} role="status">{errorText}</p>}
        {mutation.isError && <p className="inline-error" role="alert">{mutation.error instanceof RequestError ? mutation.error.message : 'Assessment could not be submitted.'}</p>}
        <div className="wizard-actions">{step > 0 && <button className="button button-quiet" onClick={() => setStep(step - 1)}><ArrowLeft size={15} /> Back</button>}<span className="action-spacer" />{step < steps.length - 1 ? <><button className="button button-quiet" onClick={saveDraft}><Save size={15} /> Save draft</button><button className="button button-primary" onClick={next}>Continue <ArrowRight size={15} /></button></> : <button className="button button-primary" onClick={submit} disabled={mutation.isPending}>{mutation.isPending ? 'Evaluating…' : <>Submit assessment <Send size={15} /></>}</button>}</div>
      </section></div>
  </>;
}

function flattenValues(values: FieldValues, parent = ''): Array<[string, string]> {
  return Object.entries(values).flatMap(([key, value]) => {
    const path = parent ? `${parent}.${key}` : key;
    if (value === '' || value === null || value === undefined) return [];
    if (Array.isArray(value)) return value.length ? [[path, value.join(', ')]] : [];
    if (typeof value === 'object') return flattenValues(value as FieldValues, path);
    return [[path, String(value)]];
  });
}
