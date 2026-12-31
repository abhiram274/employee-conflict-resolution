/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // Primary warm pastel palette (reference image)
        'warm-cream': '#F7F0E8',
        'cream-light': '#FDF9F4',
        'cream-dark': '#ECE1D4',
        'soft-peach': '#F5DCCF',
        'peach-light': '#FBECE4',
        'peach-accent': '#E4A88B',
        'pastel-lavender': '#EADFF5',
        'lavender-light': '#F5EFFB',
        'lavender-accent': '#B69CE0',
        'muted-sage': '#B9CBB9',
        'sage-light': '#E6EFE6',
        'sage-deep': '#4A6E50',
        'soft-plum': '#55456D',
        'plum-light': '#6E5C8A',
        'plum-dark': '#33253F',
        'espresso': '#2A1F2D',
        'espresso-soft': '#5B4E62',

        // Backward-compatible semantic aliases remapped to warm pastel system
        'deep-aubergine': '#33253F',
        'aubergine-light': '#55456D',
        'aubergine-dark': '#2A1F2D',
        'marigold': '#E4A88B',
        'marigold-hover': '#D89677',
        'marigold-light': '#FBECE4',
        'ice-silver': '#F7F0E8',
        'ice-silver-light': '#FDF9F4',
        'ice-silver-dark': '#E6D8CB',
      },
      fontFamily: {
        sans: ['"Plus Jakarta Sans"', 'Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', '"Segoe UI"', 'Roboto', 'sans-serif'],
      },
      boxShadow: {
        'soft': '0 10px 30px -12px rgba(85, 69, 109, 0.12)',
        'soft-lg': '0 20px 45px -16px rgba(85, 69, 109, 0.16)',
        'soft-card': '0 4px 18px -4px rgba(85, 69, 109, 0.08)',
      },
      borderRadius: {
        '2xl': '1.25rem',
        '3xl': '1.75rem',
      },
    },
  },
  plugins: [],
}
