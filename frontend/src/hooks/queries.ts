import { keepPreviousData, useQuery } from '@tanstack/react-query'
import * as api from '../services/api'

export const keys = {
  inspections: ['inspections'] as const,
  inspection: (id: string) => ['inspections', 'one', id] as const,
  rules: ['rules'] as const,
  calibration: ['calibration'] as const,
}

export const useInspection = (id: string) =>
  useQuery({
    queryKey: keys.inspection(id),
    queryFn: ({ signal }) => api.getInspection(id, signal),
    staleTime: Infinity, // a result never changes
  })

export const useHistory = (filters: api.HistoryFilters) =>
  useQuery({
    queryKey: [...keys.inspections, 'list', filters],
    queryFn: ({ signal }) => api.listInspections(filters, signal),
    placeholderData: keepPreviousData,
  })

export const useLatest = (enabled: boolean) =>
  useQuery({
    queryKey: [...keys.inspections, 'latest'],
    queryFn: ({ signal }) =>
      api.listInspections({ statuses: [], search: '', from: '', to: '', page: 1 }, signal, 6),
    enabled,
  })

export const useStatistics = (days: number, enabled: boolean) =>
  useQuery({
    queryKey: [...keys.inspections, 'statistics', days],
    queryFn: ({ signal }) => api.getStatistics(days, signal),
    placeholderData: keepPreviousData,
    enabled,
  })

export const useImage = (path: string | undefined, enabled = true) =>
  useQuery({
    queryKey: ['image', path],
    queryFn: ({ signal }) => api.getImage(path as string, signal),
    enabled: enabled && path !== undefined,
    staleTime: Infinity,
  })

export const useRules = () => useQuery({ queryKey: keys.rules, queryFn: ({ signal }) => api.getRules(signal) })

export const useCalibration = () =>
  useQuery({ queryKey: keys.calibration, queryFn: ({ signal }) => api.getCalibration(signal) })

export const useModel = () =>
  useQuery({ queryKey: ['model'], queryFn: ({ signal }) => api.getModel(signal), staleTime: Infinity })
