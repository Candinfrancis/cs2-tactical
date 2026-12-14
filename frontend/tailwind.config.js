/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        hud: {
          bg: '#090b10',
          panel: '#111621',
          card: '#171e2c',
          border: '#253047',
          ct: '#38bdf8',
          tr: '#f59e0b',
          accent: '#22c55e',
        },
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Cascadia Code', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
};
