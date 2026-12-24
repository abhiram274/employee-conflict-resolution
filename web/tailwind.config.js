/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        'deep-aubergine': '#3A0F34',
        'aubergine-light': '#4D1546',
        'aubergine-dark': '#280A24',
        'marigold': '#EAAA00',
        'marigold-hover': '#D49A00',
        'marigold-light': '#FDF3D9',
        'ice-silver': '#DDE3E8',
        'ice-silver-light': '#EEF2F5',
        'ice-silver-dark': '#C6CFD6',
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
