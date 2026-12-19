import { useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
export const assessmentKeys = { all: ['assessments'] as const, lists: () => [...assessmentKeys.all, 'list'] as const, list: (page: number) => [...assessmentKeys.lists(), page] as const, detail: (id: string) => [...assessmentKeys.all, 'detail', id] as const };
export function useAssessmentList(skip = 0, limit = 20) { return useQuery({ queryKey: assessmentKeys.list(skip), queryFn: ({ signal }) => api.list(skip, limit, signal) }); }
export function useAssessment(id: string) { return useQuery({ queryKey: assessmentKeys.detail(id), queryFn: ({ signal }) => api.get(id, signal), enabled: !!id }); }
