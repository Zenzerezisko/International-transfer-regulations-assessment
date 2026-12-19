import forms from '@tailwindcss/forms';

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: { extend: { colors: { ink: '#07111F', panel: '#101F33', elevated: '#15263B', cyan: '#42D9F5', ice: '#8BCBFF', teal: '#39D6B0', amber: '#F2B84B', coral: '#F16C72' }, fontFamily: { sans: ['Geist Variable', 'sans-serif'] } } },
  plugins: [forms],
};
