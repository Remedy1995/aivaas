/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: '#0c0e0f',
        secondary: '#131618',
        surface: '#1a1d1f',
        brgreen: '#00e5a0',
        brpurple: '#7c6cfc',
        textprimary: '#e8e6e0',
        textmuted: '#7a786f',
        bordercol: 'rgba(255,255,255,0.07)'
      }
    },
  },
  plugins: [],
}
