/** Geography-only lookup for common country labels; contains no legal status data. */
export const COUNTRY_COORDINATES: Record<string, [number, number]> = {
  'United States': [-98, 39], 'United States of America': [-98, 39], 'Canada': [-106, 57], 'Mexico': [-102, 23],
  'United Kingdom': [-3, 55], 'Ireland': [-8, 53], 'Germany': [10, 51], 'France': [2, 46], 'Spain': [-4, 40], 'Portugal': [-8, 39], 'Italy': [12, 42], 'Netherlands': [5, 52], 'Belgium': [4.5, 50.5], 'Sweden': [15, 62], 'Norway': [9, 62], 'Denmark': [9.5, 56], 'Finland': [26, 64], 'Poland': [19, 52], 'Austria': [14, 47.5], 'Switzerland': [8, 47],
  'India': [79, 22], 'Japan': [138, 37], 'China': [103, 35], 'Singapore': [104, 1.3], 'Australia': [134, -25], 'New Zealand': [174, -41], 'Brazil': [-52, -10], 'South Africa': [24, -29], 'Israel': [35, 31], 'Turkey': [35, 39], 'Ukraine': [32, 49], 'Iceland': [-19, 65], 'Luxembourg': [6.1, 49.8], 'Greece': [22, 39], 'Czechia': [15, 49.8], 'Czech Republic': [15, 49.8], 'Estonia': [25.5, 58.7], 'Latvia': [24.6, 56.9], 'Lithuania': [24, 55.2], 'Romania': [25, 46], 'Bulgaria': [25, 42.7], 'Croatia': [16, 45], 'Slovakia': [19.5, 48.7], 'Slovenia': [14.9, 46.1], 'Hungary': [19, 47], 'Cyprus': [33, 35], 'Malta': [14.4, 35.9],
};
export function countryPosition(value?: string | null): [number, number] | undefined { return value ? COUNTRY_COORDINATES[value.trim()] : undefined; }
