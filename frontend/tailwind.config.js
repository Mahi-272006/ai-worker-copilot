/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: { canvas: '#F8F9FB', ink: '#141A2E', muted: '#5C6478', line: '#E6E8EF', brand: { 50: '#EEF0FF', 100: '#E0E3FF', 500: '#5B5BD6', 600: '#4A47C9', 700: '#3D3AAE' } },
      fontFamily: { sans: ['Inter', '"Noto Sans Devanagari"', 'system-ui', 'sans-serif'] },
      boxShadow: { card: '0 1px 2px rgba(20,26,46,.05), 0 1px 1px rgba(20,26,46,.03)', pop: '0 16px 40px -12px rgba(20,26,46,.25)' },
    },
  },
  plugins: [],
};
