/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        dark: {
          bg: '#0F172A',      // Slate 900
          card: '#1E293B',    // Slate 800
          border: '#334155',  // Slate 700
          hover: '#475569',   // Slate 600
        },
        safety: {
          green: '#10B981',   // Emerald 500 (Safe)
          amber: '#F59E0B',   // Amber 500 (Medium/Warning)
          red: '#EF4444',     // Red 500 (High Risk/Violation)
          critical: '#F43F5E',// Rose 500 (Critical)
          cyan: '#06B6D4',    // Cyan 500 (Accent)
        }
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
